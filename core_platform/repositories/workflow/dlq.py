"""
Repository for workflow event DLQ entries.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.workflow.workflow_event import WorkflowEvent
from core_platform.entities.workflow.workflow_event_dlq import WorkflowEventDLQ
from core_platform.repositories.base_repository import BaseRepository

ErrorDict = Dict[str, Any]


def _truncate_error(message: str, max_length: int = 2000) -> str:
    return message if len(message) <= max_length else message[: max_length - 3] + "..."


class WorkflowEventDLQRepository(BaseRepository[WorkflowEventDLQ]):
    """Persistence helpers for DLQ entries."""

    def __init__(self, session: AsyncSession):
        super().__init__(WorkflowEventDLQ, session)

    async def record_failure(
        self,
        *,
        event: WorkflowEvent,
        handler_name: str,
        error_message: str,
        base_delay_seconds: float,
        backoff_multiplier: float,
        max_delay_seconds: float,
        max_retries: int,
    ) -> WorkflowEventDLQ:
        """
        Create or update a DLQ entry for a failed handler invocation.
        """
        now = datetime.now(timezone.utc)
        error_text = _truncate_error(error_message)

        existing = await self.find_one(
            event_id=event.id,
            handler_name=handler_name,
        )

        if existing:
            retry_count = min(existing.retry_count + 1, max_retries)
            existing.retry_count = retry_count
            existing.max_retries = max_retries
            existing.last_error = error_text
            existing.last_attempt_at = now
            existing.locked_at = None
            existing.locked_by = None
            next_attempt = self._compute_next_attempt(
                retry_count=retry_count,
                base_delay_seconds=base_delay_seconds,
                backoff_multiplier=backoff_multiplier,
                max_delay_seconds=max_delay_seconds,
                now=now,
            )
            existing.next_attempt_at = next_attempt
            await self.flush()
            return existing

        retry_count = 1
        next_attempt = self._compute_next_attempt(
            retry_count=retry_count,
            base_delay_seconds=base_delay_seconds,
            backoff_multiplier=backoff_multiplier,
            max_delay_seconds=max_delay_seconds,
            now=now,
        )

        entry = WorkflowEventDLQ(
            event_id=event.id,
            event_name=event.event_name,
            handler_name=handler_name,
            tenant_id=event.tenant_id,
            correlation_id=event.correlation_id,
            last_error=error_text,
            retry_count=retry_count,
            max_retries=max_retries,
            next_attempt_at=next_attempt,
            last_attempt_at=now,
            metadata_snapshot=event.metadata_snapshot,
        )
        await self.create_entity(entry)
        return entry

    async def claim_ready_for_replay(
        self,
        *,
        now: datetime,
        limit: int,
        worker_id: str,
    ) -> List[WorkflowEventDLQ]:
        """
        Fetch DLQ entries ready for replay and lock them for this dispatcher.
        """
        stmt = (
            select(WorkflowEventDLQ)
            .where(WorkflowEventDLQ.next_attempt_at.isnot(None))
            .where(WorkflowEventDLQ.next_attempt_at <= now)
            .where(WorkflowEventDLQ.retry_count < WorkflowEventDLQ.max_retries)
            .order_by(WorkflowEventDLQ.next_attempt_at)
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        entries = list(result.scalars().all())
        if not entries:
            return []

        lock_time = datetime.now(timezone.utc)
        for entry in entries:
            entry.locked_at = lock_time
            entry.locked_by = worker_id
            entry.next_attempt_at = None
        await self.flush()
        return entries

    async def mark_entry_rescheduled(
        self,
        entry_id: UUID,
        *,
        next_attempt_at: Optional[datetime],
        retry_count: Optional[int] = None,
        last_error: Optional[str] = None,
    ) -> Optional[WorkflowEventDLQ]:
        """
        Update a DLQ entry with the next attempt timestamp.
        """
        entry = await self.get_by_id(entry_id)
        if entry is None:
            return None

        entry.next_attempt_at = next_attempt_at
        entry.locked_at = None
        entry.locked_by = None
        entry.last_attempt_at = datetime.now(timezone.utc)
        if retry_count is not None:
            entry.retry_count = retry_count
        if last_error is not None:
            entry.last_error = _truncate_error(last_error)
        await self.flush()
        return entry

    async def delete_entry(self, entry_id: UUID) -> None:
        """Remove a DLQ entry."""
        entry = await self.get_by_id(entry_id)
        if entry:
            await self.session.delete(entry)
            await self.flush()

    async def delete_for_event(self, event_id: UUID) -> None:
        """Remove all DLQ entries for the given event."""
        stmt = select(WorkflowEventDLQ).where(WorkflowEventDLQ.event_id == event_id)
        result = await self.session.execute(stmt)
        entries = list(result.scalars().all())
        if not entries:
            return
        for entry in entries:
            await self.session.delete(entry)
        await self.flush()

    async def force_replay(self, entry_id: UUID) -> Optional[WorkflowEventDLQ]:
        """
        Force a DLQ entry to become immediately eligible for replay.
        """
        entry = await self.get_by_id(entry_id)
        if entry is None:
            return None
        entry.next_attempt_at = datetime.now(timezone.utc)
        entry.locked_at = None
        entry.locked_by = None
        await self.flush()
        return entry

    async def force_replay_for_event(self, event_id: UUID) -> int:
        """
        Force all DLQ entries for the given event to become eligible for replay.
        """
        stmt = select(WorkflowEventDLQ).where(WorkflowEventDLQ.event_id == event_id)
        result = await self.session.execute(stmt)
        entries = list(result.scalars().all())
        if not entries:
            return 0
        now = datetime.now(timezone.utc)
        for entry in entries:
            entry.next_attempt_at = now
            entry.locked_at = None
            entry.locked_by = None
        await self.flush()
        return len(entries)

    async def list_entries(
        self,
        *,
        limit: int = 100,
        tenant_id: Optional[str] = None,
        event_name: Optional[str] = None,
    ) -> List[WorkflowEventDLQ]:
        """
        List DLQ entries with basic filtering.
        """
        filters: Dict[str, Any] = {}
        if tenant_id:
            filters["tenant_id"] = tenant_id
        if event_name:
            filters["event_name"] = event_name

        return await self.find_many(
            filters=filters,
            limit=limit,
            order_by=["next_attempt_at", "retry_count"],
        )

    @staticmethod
    def _compute_next_attempt(
        *,
        retry_count: int,
        base_delay_seconds: float,
        backoff_multiplier: float,
        max_delay_seconds: float,
        now: Optional[datetime] = None,
    ) -> Optional[datetime]:
        if retry_count <= 0:
            return now
        delay = base_delay_seconds * (backoff_multiplier ** (retry_count - 1))
        delay = min(delay, max_delay_seconds)
        if delay <= 0:
            return now
        base_time = now or datetime.now(timezone.utc)
        return base_time + timedelta(seconds=delay)


__all__ = ["WorkflowEventDLQRepository"]


