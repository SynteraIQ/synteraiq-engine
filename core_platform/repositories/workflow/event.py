"""
WorkflowEvent repository - data access helpers for workflow_events.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, cast
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.workflow.workflow_event import (
    WorkflowEvent,
    WorkflowEventStatus,
)
from core_platform.repositories.workflow.dlq import WorkflowEventDLQRepository
from core_platform.repositories.base_repository import BaseRepository

logger = logging.getLogger(__name__)


class WorkflowEventRepository(BaseRepository[WorkflowEvent]):
    """Persistence helpers for workflow events."""

    def __init__(self, session: AsyncSession):
        super().__init__(WorkflowEvent, session)
        self._dlq_repository = WorkflowEventDLQRepository(session)

    async def create_event(self, **data: Any) -> WorkflowEvent:
        """Persist a workflow event and flush."""
        return await self.create(**data)

    async def mark_processing(
        self,
        event_id: UUID,
        worker_id: str,
    ) -> Optional[WorkflowEvent]:
        """
        Mark an event as processing if still pending.

        Returns the updated event or None if not found/pending.
        """
        id_condition = cast(Any, WorkflowEvent.id == event_id)
        status_condition = cast(Any, WorkflowEvent.status == WorkflowEventStatus.PENDING.value)
        stmt = (
            update(WorkflowEvent)
            .where(id_condition, status_condition)
            .values(
                status=WorkflowEventStatus.PROCESSING.value,
                locked_by=worker_id,
                locked_at=datetime.now(timezone.utc),
                processing_started_at=datetime.now(timezone.utc),
            )
            .returning(WorkflowEvent)
        )
        result = await self.session.execute(stmt)
        event = result.scalar_one_or_none()
        if event is None:
            logger.debug("WorkflowEvent %s not pending; cannot mark processing.", event_id)
        return event

    async def mark_completed(self, event_id: UUID) -> Optional[WorkflowEvent]:
        """Mark an event as completed and clear lock metadata."""
        id_condition = cast(Any, WorkflowEvent.id == event_id)
        stmt = (
            update(WorkflowEvent)
            .where(id_condition)
            .values(
                status=WorkflowEventStatus.COMPLETED.value,
                completed_at=datetime.now(timezone.utc),
                locked_at=None,
                locked_by=None,
            )
            .returning(WorkflowEvent)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def mark_failed(
        self,
        event_id: UUID,
        error_message: str,
        *,
        max_retries: Optional[int] = None,
    ) -> Optional[WorkflowEvent]:
        """
        Mark an event as failed and record error metadata.

        Optionally override the max_retries to cap future attempts.
        """
        values: Dict[str, Any] = {
            "status": WorkflowEventStatus.FAILED.value,
            "retry_count": WorkflowEvent.retry_count + 1,  # type: ignore[attr-defined]
            "last_error": error_message[-1000:],
            "locked_at": None,
            "locked_by": None,
        }
        if max_retries is not None:
            values["max_retries"] = max_retries

        id_condition = cast(Any, WorkflowEvent.id == event_id)
        stmt = (
            update(WorkflowEvent)
            .where(id_condition)
            .values(**values)
            .returning(WorkflowEvent)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def reset_to_pending(
        self,
        event_id: UUID,
        *,
        available_at: Optional[datetime] = None,
    ) -> Optional[WorkflowEvent]:
        """
        Reset an event back to pending so it can be replayed.
        """
        values: Dict[str, Any] = {
            "status": WorkflowEventStatus.PENDING.value,
            "locked_at": None,
            "locked_by": None,
            "processing_started_at": None,
        }
        if available_at is not None:
            values["available_at"] = available_at

        id_condition = cast(Any, WorkflowEvent.id == event_id)
        stmt = (
            update(WorkflowEvent)
            .where(id_condition)
            .values(**values)
            .returning(WorkflowEvent)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def fetch_pending(
        self,
        *,
        limit: int = 100,
        tenant_id: Optional[str] = None,
    ) -> List[WorkflowEvent]:
        """
        Retrieve pending events ready for dispatch ordered by availability.
        """
        status_condition = cast(Any, WorkflowEvent.status == WorkflowEventStatus.PENDING.value)
        stmt = (
            select(WorkflowEvent)
            .where(status_condition)
            .order_by(WorkflowEvent.available_at, WorkflowEvent.priority)
            .limit(limit)
        )
        if tenant_id:
            tenant_condition = cast(Any, WorkflowEvent.tenant_id == tenant_id)
            stmt = stmt.where(tenant_condition)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_by_ids(self, ids: Iterable[UUID]) -> List[WorkflowEvent]:
        """Fetch events by identifier list."""
        return await self.get_many_by_ids(ids)

    async def recover_stuck_events(self, cutoff: datetime) -> List[WorkflowEvent]:
        """
        Reset events stuck in PROCESSING beyond the cutoff back to pending.
        """
        locked_at_column = cast(Any, WorkflowEvent.locked_at)
        status_condition = cast(Any, WorkflowEvent.status == WorkflowEventStatus.PROCESSING.value)
        locked_present = cast(Any, locked_at_column.isnot(None))
        stale_condition = cast(Any, locked_at_column < cutoff)
        stmt = (
            update(WorkflowEvent)
            .where(status_condition, locked_present, stale_condition)
            .values(
                status=WorkflowEventStatus.PENDING.value,
                locked_at=None,
                locked_by=None,
                processing_started_at=None,
            )
            .returning(WorkflowEvent)
        )
        result = await self.session.execute(stmt)
        recovered = list(result.scalars().all())
        if recovered:
            logger.warning(
                "Recovered %s stuck workflow events older than %s",
                len(recovered),
                cutoff.isoformat(),
            )
        return recovered

    async def heartbeat(self, event_id: UUID, worker_id: str) -> None:
        """
        Refresh the processing lock timestamp for an in-flight event.
        """
        id_condition = cast(Any, WorkflowEvent.id == event_id)
        status_condition = cast(Any, WorkflowEvent.status == WorkflowEventStatus.PROCESSING.value)
        worker_condition = cast(Any, WorkflowEvent.locked_by == worker_id)
        stmt = (
            update(WorkflowEvent)
            .where(id_condition, status_condition, worker_condition)
            .values(locked_at=datetime.now(timezone.utc))
        )
        await self.session.execute(stmt)

    # ---------------------------------------------------------------------
    # DLQ helpers (delegated to WorkflowEventDLQRepository)
    # ---------------------------------------------------------------------

    async def record_dlq_failure(
        self,
        *,
        event: WorkflowEvent,
        handler_name: str,
        error_message: str,
        base_delay_seconds: float,
        backoff_multiplier: float,
        max_delay_seconds: float,
        max_retries: int,
    ):
        """Persist handler failure information in the DLQ."""
        return await self._dlq_repository.record_failure(
            event=event,
            handler_name=handler_name,
            error_message=error_message,
            base_delay_seconds=base_delay_seconds,
            backoff_multiplier=backoff_multiplier,
            max_delay_seconds=max_delay_seconds,
            max_retries=max_retries,
        )

    async def claim_dlq_entries(
        self,
        *,
        now: datetime,
        limit: int,
        worker_id: str,
    ):
        """Claim DLQ entries ready for replay."""
        return await self._dlq_repository.claim_ready_for_replay(
            now=now,
            limit=limit,
            worker_id=worker_id,
        )

    async def mark_dlq_entry_rescheduled(
        self,
        entry_id: UUID,
        *,
        next_attempt_at: Optional[datetime],
        retry_count: Optional[int] = None,
        last_error: Optional[str] = None,
    ):
        """Update a DLQ entry with new scheduling details."""
        return await self._dlq_repository.mark_entry_rescheduled(
            entry_id,
            next_attempt_at=next_attempt_at,
            retry_count=retry_count,
            last_error=last_error,
        )

    async def delete_dlq_entry(self, entry_id: UUID) -> None:
        await self._dlq_repository.delete_entry(entry_id)

    async def delete_dlq_entries_for_event(self, event_id: UUID) -> None:
        await self._dlq_repository.delete_for_event(event_id)

    async def force_replay_dlq_entry(self, entry_id: UUID):
        return await self._dlq_repository.force_replay(entry_id)

    async def force_replay_dlq_event(self, event_id: UUID) -> int:
        return await self._dlq_repository.force_replay_for_event(event_id)

    async def list_dlq_entries(
        self,
        *,
        limit: int = 100,
        tenant_id: Optional[str] = None,
        event_name: Optional[str] = None,
    ):
        return await self._dlq_repository.list_entries(
            limit=limit,
            tenant_id=tenant_id,
            event_name=event_name,
        )


