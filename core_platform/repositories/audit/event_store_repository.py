"""
EventStore Repository - Data access layer for audit events.

Provides CRUD operations for the audit_events table with:
- Comprehensive logging
- Structured error handling
- Query optimization
- Time-range filtering
- Streaming for large exports
"""

from typing import List, Optional, Dict, Any, AsyncIterator
from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy import select, func, and_, desc
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories.base_repository import BaseRepository
# Direct import to avoid triggering broken old audit entities
from core_platform.entities.audit.audit_event import AuditEvent
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class EventStoreRepository(BaseRepository[AuditEvent]):
    """
    Repository for event-sourcing audit events.

    Handles all database operations for the audit_events table.
    Optimized for write-heavy workload with efficient queries.
    """

    def __init__(self, session: AsyncSession):
        super().__init__(AuditEvent, session)
        logger.info("EventStoreRepository initialized")

    async def create_event(
        self,
        event_type: str,
        entity_type: str,
        entity_id: UUID,
        account_id: UUID,
        payload: Dict[str, Any],
        stream_id: str,
        actor_id: Optional[UUID] = None,
        event_metadata: Optional[Dict[str, Any]] = None,
        entity_audit_id: Optional[UUID] = None
    ) -> AuditEvent:
        """
        Create and persist a new audit event.

        Args:
            event_type: Event type (e.g., 'workspace.created')
            entity_type: Entity type (e.g., 'workspace')
            entity_id: ID of the affected entity
            account_id: Account context
            payload: Event data (entity state, changes, etc.)
            stream_id: Logical stream identifier stored on the event row
            actor_id: User who performed the action
            event_metadata: Request context (request_id, ip, etc.)
            entity_audit_id: Link to entity-specific audit table (workspace_audit_logs, etc.)

        Returns:
            Created AuditEvent

        Raises:
            Exception: If database operation fails
        """
        try:
            logger.info(
                f"Creating audit event | type={event_type} | entity={entity_type}:{entity_id} | account={account_id}",
                extra={
                    "event_type": event_type,
                    "entity_type": entity_type,
                    "entity_id": str(entity_id),
                    "account_id": str(account_id),
                    "actor_id": str(actor_id) if actor_id else None
                }
            )

            event = AuditEvent(
                event_type=event_type,
                entity_type=entity_type,
                entity_id=entity_id,
                account_id=account_id,
                actor_id=actor_id,
                payload=payload,
                event_metadata=event_metadata,
                timestamp=datetime.now(timezone.utc),
                stream_id=stream_id,
                entity_audit_id=entity_audit_id
            )

            self.session.add(event)
            await self.session.flush()

            logger.info(
                f"✅ Event created | id={event.id} | type={event_type}",
                extra={
                    "event_id": str(event.id),
                    "event_type": event_type
                }
            )

            return event

        except Exception as e:
            logger.error(
                f"❌ Failed to create event | type={event_type} | error={type(e).__name__}",
                extra={
                    "event_type": event_type,
                    "entity_type": entity_type,
                    "error_type": type(e).__name__,
                    "error_message": str(e)
                },
                exc_info=True
            )
            raise

    async def get_event_by_id(self, event_id: UUID) -> Optional[AuditEvent]:
        """
        Get a single event by ID.

        Args:
            event_id: Event UUID

        Returns:
            AuditEvent or None if not found
        """
        try:
            logger.debug(f"Fetching event | id={event_id}")

            stmt = select(AuditEvent).where(AuditEvent.id == event_id)
            result = await self.session.execute(stmt)
            event = result.scalar_one_or_none()

            if event:
                logger.debug(f"✅ Event found | id={event_id} | type={event.event_type}")
            else:
                logger.debug(f"Event not found | id={event_id}")

            return event

        except Exception as e:
            logger.error(
                f"❌ Failed to fetch event | id={event_id} | error={type(e).__name__}",
                extra={
                    "event_id": str(event_id),
                    "error_type": type(e).__name__,
                    "error_message": str(e)
                },
                exc_info=True
            )
            raise

    async def get_entity_events(
        self,
        entity_type: str,
        entity_id: UUID,
        limit: Optional[int] = None,
        offset: int = 0
    ) -> List[AuditEvent]:
        """
        Get all events for a specific entity (ordered by timestamp DESC).

        Args:
            entity_type: Type of entity
            entity_id: Entity UUID
            limit: Maximum number of events to return
            offset: Number of events to skip

        Returns:
            List of AuditEvents
        """
        try:
            logger.info(
                f"Fetching entity events | type={entity_type} | id={entity_id} | limit={limit} | offset={offset}",
                extra={
                    "entity_type": entity_type,
                    "entity_id": str(entity_id),
                    "limit": limit,
                    "offset": offset
                }
            )

            stmt = (
                select(AuditEvent)
                .where(
                    and_(
                        AuditEvent.entity_type == entity_type,
                        AuditEvent.entity_id == entity_id
                    )
                )
                .order_by(desc(AuditEvent.timestamp))
                .offset(offset)
            )

            if limit:
                stmt = stmt.limit(limit)

            result = await self.session.execute(stmt)
            events = result.scalars().all()

            logger.info(
                f"✅ Found {len(events)} events | type={entity_type} | id={entity_id}",
                extra={
                    "entity_type": entity_type,
                    "entity_id": str(entity_id),
                    "event_count": len(events)
                }
            )

            return list(events)

        except Exception as e:
            logger.error(
                f"❌ Failed to fetch entity events | type={entity_type} | id={entity_id} | error={type(e).__name__}",
                extra={
                    "entity_type": entity_type,
                    "entity_id": str(entity_id),
                    "error_type": type(e).__name__,
                    "error_message": str(e)
                },
                exc_info=True
            )
            raise

    async def get_events_by_account(
        self,
        account_id: UUID,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        event_types: Optional[List[str]] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[AuditEvent]:
        """
        Get events for an account with optional filtering.

        Args:
            account_id: Account UUID
            start_time: Filter events after this time
            end_time: Filter events before this time
            event_types: Filter by event types
            limit: Maximum number of events
            offset: Number of events to skip

        Returns:
            List of AuditEvents
        """
        try:
            logger.info(
                f"Fetching account events | account={account_id} | start={start_time} | end={end_time} | types={event_types}",
                extra={
                    "account_id": str(account_id),
                    "start_time": start_time.isoformat() if start_time else None,
                    "end_time": end_time.isoformat() if end_time else None,
                    "event_types": event_types,
                    "limit": limit,
                    "offset": offset
                }
            )

            conditions = [AuditEvent.account_id == account_id]

            if start_time:
                conditions.append(AuditEvent.timestamp >= start_time)

            if end_time:
                conditions.append(AuditEvent.timestamp <= end_time)

            if event_types:
                conditions.append(AuditEvent.event_type.in_(event_types))

            stmt = (
                select(AuditEvent)
                .where(and_(*conditions))
                .order_by(desc(AuditEvent.timestamp))
                .limit(limit)
                .offset(offset)
            )

            result = await self.session.execute(stmt)
            events = result.scalars().all()

            logger.info(
                f"✅ Found {len(events)} events for account | account={account_id}",
                extra={
                    "account_id": str(account_id),
                    "event_count": len(events)
                }
            )

            return list(events)

        except Exception as e:
            logger.error(
                f"❌ Failed to fetch account events | account={account_id} | error={type(e).__name__}",
                extra={
                    "account_id": str(account_id),
                    "error_type": type(e).__name__,
                    "error_message": str(e)
                },
                exc_info=True
            )
            raise

    async def count_entity_events(
        self,
        entity_type: str,
        entity_id: UUID
    ) -> int:
        """
        Count total events for an entity.

        Args:
            entity_type: Type of entity
            entity_id: Entity UUID

        Returns:
            Event count
        """
        try:
            logger.debug(f"Counting events | type={entity_type} | id={entity_id}")

            stmt = (
                select(func.count(AuditEvent.id))
                .where(
                    and_(
                        AuditEvent.entity_type == entity_type,
                        AuditEvent.entity_id == entity_id
                    )
                )
            )

            result = await self.session.execute(stmt)
            count = result.scalar_one()

            logger.debug(f"✅ Event count: {count} | type={entity_type} | id={entity_id}")

            return count

        except Exception as e:
            logger.error(
                f"❌ Failed to count events | type={entity_type} | id={entity_id} | error={type(e).__name__}",
                extra={
                    "entity_type": entity_type,
                    "entity_id": str(entity_id),
                    "error_type": type(e).__name__,
                    "error_message": str(e)
                },
                exc_info=True
            )
            raise

    # ========================================================================
    # Streaming Methods for Large Exports
    # ========================================================================

    async def stream_entity_events(
        self,
        entity_type: str,
        entity_id: UUID,
        batch_size: int = 100,
        max_records: Optional[int] = None
    ) -> AsyncIterator[List[AuditEvent]]:
        """
        Stream events for an entity in batches to avoid loading all into memory.

        This is the recommended approach for exports that could return large datasets.
        Memory usage is constant regardless of total record count.

        Args:
            entity_type: Type of entity
            entity_id: Entity UUID
            batch_size: Number of records per batch (default 100)
            max_records: Maximum total records to stream (for limit support)

        Yields:
            Batches of AuditEvents

        Example:
            async for batch in repo.stream_entity_events('user', user_id):
                for event in batch:
                    process(event)
        """
        try:
            logger.info(
                f"Starting event stream | type={entity_type} | id={entity_id} | batch_size={batch_size}",
                extra={
                    "entity_type": entity_type,
                    "entity_id": str(entity_id),
                    "batch_size": batch_size,
                    "max_records": max_records
                }
            )

            offset = 0
            total_yielded = 0

            while True:
                # Calculate batch size considering max_records limit
                current_batch_size = batch_size
                if max_records is not None:
                    remaining = max_records - total_yielded
                    if remaining <= 0:
                        break
                    current_batch_size = min(batch_size, remaining)

                # Fetch batch
                batch = await self.get_entity_events(
                    entity_type=entity_type,
                    entity_id=entity_id,
                    limit=current_batch_size,
                    offset=offset
                )

                if not batch:
                    break

                yield batch
                total_yielded += len(batch)
                offset += len(batch)

                # If we got fewer records than requested, we've reached the end
                if len(batch) < current_batch_size:
                    break

            logger.info(
                f"✅ Stream completed | type={entity_type} | id={entity_id} | total={total_yielded}",
                extra={
                    "entity_type": entity_type,
                    "entity_id": str(entity_id),
                    "total_streamed": total_yielded
                }
            )

        except Exception as e:
            logger.error(
                f"❌ Failed to stream entity events | type={entity_type} | id={entity_id} | error={type(e).__name__}",
                extra={
                    "entity_type": entity_type,
                    "entity_id": str(entity_id),
                    "error_type": type(e).__name__,
                    "error_message": str(e)
                },
                exc_info=True
            )
            raise

    async def stream_account_events(
        self,
        account_id: UUID,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        event_types: Optional[List[str]] = None,
        batch_size: int = 100,
        max_records: Optional[int] = None
    ) -> AsyncIterator[List[AuditEvent]]:
        """
        Stream events for an account in batches with filtering support.

        Memory-efficient approach for large account activity exports.

        Args:
            account_id: Account UUID
            start_time: Filter events after this time
            end_time: Filter events before this time
            event_types: Filter by event types
            batch_size: Number of records per batch (default 100)
            max_records: Maximum total records to stream

        Yields:
            Batches of AuditEvents
        """
        try:
            logger.info(
                f"Starting account event stream | account={account_id} | batch_size={batch_size}",
                extra={
                    "account_id": str(account_id),
                    "batch_size": batch_size,
                    "max_records": max_records,
                    "start_time": start_time.isoformat() if start_time else None,
                    "end_time": end_time.isoformat() if end_time else None,
                    "event_types": event_types
                }
            )

            offset = 0
            total_yielded = 0

            while True:
                # Calculate batch size considering max_records limit
                current_batch_size = batch_size
                if max_records is not None:
                    remaining = max_records - total_yielded
                    if remaining <= 0:
                        break
                    current_batch_size = min(batch_size, remaining)

                # Fetch batch
                batch = await self.get_events_by_account(
                    account_id=account_id,
                    start_time=start_time,
                    end_time=end_time,
                    event_types=event_types,
                    limit=current_batch_size,
                    offset=offset
                )

                if not batch:
                    break

                yield batch
                total_yielded += len(batch)
                offset += len(batch)

                # If we got fewer records than requested, we've reached the end
                if len(batch) < current_batch_size:
                    break

            logger.info(
                f"✅ Account stream completed | account={account_id} | total={total_yielded}",
                extra={
                    "account_id": str(account_id),
                    "total_streamed": total_yielded
                }
            )

        except Exception as e:
            logger.error(
                f"❌ Failed to stream account events | account={account_id} | error={type(e).__name__}",
                extra={
                    "account_id": str(account_id),
                    "error_type": type(e).__name__,
                    "error_message": str(e)
                },
                exc_info=True
            )
            raise
