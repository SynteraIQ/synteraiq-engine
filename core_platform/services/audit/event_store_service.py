"""
EventStore Service - Business logic for audit event management.

Provides high-level operations for storing and querying audit events with:
- Comprehensive error handling
- Structured logging
- Validation
- Business rules enforcement
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.repositories.audit.event_store_repository import EventStoreRepository
from core_platform.services.audit.event_publisher import EventPublisher
from core_platform.entities.audit.audit_event import AuditEvent
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class EventStoreService(BaseService):
    """
    Service for managing audit events in event-sourcing system.

    Handles business logic for:
    - Event creation and validation
    - Event querying and filtering
    - Entity history reconstruction
    - Time-travel queries
    - Event publishing to Redis Streams
    """

    def __init__(self, session: AsyncSession, event_publisher: Optional[EventPublisher] = None):
        super().__init__(session)
        self._event_repo = None
        self._event_publisher = event_publisher

    def get_service_name(self) -> str:
        return "EventStoreService"

    async def _get_event_repo(self) -> EventStoreRepository:
        """Lazy-load event repository."""
        if not self._event_repo:
            self._event_repo = EventStoreRepository(self.session)
        return self._event_repo

    async def _get_event_publisher(self) -> Optional[EventPublisher]:
        """Lazy-load event publisher."""
        if self._event_publisher is None:
            # Create and initialize publisher
            self._event_publisher = EventPublisher()
            await self._event_publisher.initialize()
        return self._event_publisher

    async def store_event(
        self,
        event_type: str,
        entity_type: str,
        entity_id: UUID,
        account_id: UUID,
        payload: Dict[str, Any],
        actor_id: Optional[UUID] = None,
        metadata: Optional[Dict[str, Any]] = None,
        entity_audit_id: Optional[UUID] = None
    ) -> ServiceResult:
        """
        Store a new audit event.

        Args:
            event_type: Event type (e.g., 'workspace.created')
            entity_type: Entity type (e.g., 'workspace')
            entity_id: ID of affected entity
            account_id: Account context
            payload: Event data
            actor_id: User who performed action
            metadata: Request context
            entity_audit_id: Link to entity-specific audit table (workspace_audit_logs, etc.)

        Returns:
            ServiceResult with created event or error
        """
        try:
            logger.info(
                f"Storing event | type={event_type} | entity={entity_type}:{entity_id}",
                extra={
                    "event_type": event_type,
                    "entity_type": entity_type,
                    "entity_id": str(entity_id),
                    "account_id": str(account_id)
                }
            )

            # Validate inputs
            if not event_type or not entity_type:
                logger.warning("Invalid event parameters | event_type and entity_type required")
                return ServiceResult.error_result(
                    message="event_type and entity_type are required",
                    errors=["INVALID_PARAMETERS"]
                )

            if not isinstance(payload, dict):
                logger.warning(f"Invalid payload type | expected dict, got {type(payload)}")
                return ServiceResult.error_result(
                    message="payload must be a dictionary",
                    errors=["INVALID_PAYLOAD"]
                )

            # Generate stream ID (Redis stream name)
            stream_id = f"audit:{account_id}:{entity_type}"

            # Create event in PostgreSQL (source of truth)
            event_repo = await self._get_event_repo()
            event = await event_repo.create_event(
                event_type=event_type,
                entity_type=entity_type,
                entity_id=entity_id,
                account_id=account_id,
                payload=payload,
                stream_id=stream_id,
                actor_id=actor_id,
                event_metadata=metadata,
                entity_audit_id=entity_audit_id
            )

            logger.info(
                f"✅ Event stored successfully | id={event.id} | type={event_type}",
                extra={
                    "event_id": str(event.id),
                    "event_type": event_type
                }
            )

            # Publish to Redis Streams (fire-and-forget, non-blocking)
            event_publisher = await self._get_event_publisher()
            if event_publisher:
                await event_publisher.publish_event(event)
            else:
                logger.debug("EventPublisher not available - skipping Redis publish")

            return ServiceResult.success_result(
                message="Event stored successfully",
                data=event.to_dict()
            )

        except Exception as e:
            logger.error(
                f"❌ Failed to store event | type={event_type} | error={type(e).__name__}: {str(e)}",
                extra={
                    "event_type": event_type,
                    "entity_type": entity_type,
                    "error_type": type(e).__name__,
                    "error_message": str(e)
                },
                exc_info=True
            )
            return ServiceResult.error_result(
                message=f"Failed to store event: {str(e)}",
                errors=["STORE_EVENT_ERROR"]
            )

    async def get_entity_history(
        self,
        entity_type: str,
        entity_id: UUID,
        limit: Optional[int] = None,
        offset: int = 0
    ) -> ServiceResult:
        """
        Get complete event history for an entity.

        Args:
            entity_type: Type of entity
            entity_id: Entity UUID
            limit: Maximum events to return
            offset: Number of events to skip

        Returns:
            ServiceResult with event list or error
        """
        try:
            logger.info(
                f"Fetching entity history | type={entity_type} | id={entity_id}",
                extra={
                    "entity_type": entity_type,
                    "entity_id": str(entity_id),
                    "limit": limit,
                    "offset": offset
                }
            )

            event_repo = await self._get_event_repo()
            events = await event_repo.get_entity_events(
                entity_type=entity_type,
                entity_id=entity_id,
                limit=limit,
                offset=offset
            )

            # Get total count
            total_count = await event_repo.count_entity_events(
                entity_type=entity_type,
                entity_id=entity_id
            )

            logger.info(
                f"✅ Retrieved entity history | type={entity_type} | id={entity_id} | count={len(events)}",
                extra={
                    "entity_type": entity_type,
                    "entity_id": str(entity_id),
                    "event_count": len(events),
                    "total_count": total_count
                }
            )

            return ServiceResult.success_result(
                message=f"Found {len(events)} events",
                data={
                    "events": [e.to_dict() for e in events],
                    "total": total_count,
                    "limit": limit,
                    "offset": offset
                }
            )

        except Exception as e:
            logger.error(
                f"❌ Failed to fetch entity history | type={entity_type} | id={entity_id} | error={type(e).__name__}",
                extra={
                    "entity_type": entity_type,
                    "entity_id": str(entity_id),
                    "error_type": type(e).__name__,
                    "error_message": str(e)
                },
                exc_info=True
            )
            return ServiceResult.error_result(
                message=f"Failed to fetch entity history: {str(e)}",
                errors=["FETCH_HISTORY_ERROR"]
            )

    async def query_events(
        self,
        account_id: UUID,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        event_types: Optional[List[str]] = None,
        limit: int = 100,
        offset: int = 0
    ) -> ServiceResult:
        """
        Query events for an account with filters.

        Args:
            account_id: Account UUID
            start_time: Filter events after this time
            end_time: Filter events before this time
            event_types: Filter by event types
            limit: Maximum events to return
            offset: Number of events to skip

        Returns:
            ServiceResult with event list or error
        """
        try:
            logger.info(
                f"Querying events | account={account_id} | filters={{start:{start_time}, end:{end_time}, types:{event_types}}}",
                extra={
                    "account_id": str(account_id),
                    "start_time": start_time.isoformat() if start_time else None,
                    "end_time": end_time.isoformat() if end_time else None,
                    "event_types": event_types
                }
            )

            event_repo = await self._get_event_repo()
            events = await event_repo.get_events_by_account(
                account_id=account_id,
                start_time=start_time,
                end_time=end_time,
                event_types=event_types,
                limit=limit,
                offset=offset
            )

            logger.info(
                f"✅ Query completed | account={account_id} | count={len(events)}",
                extra={
                    "account_id": str(account_id),
                    "event_count": len(events)
                }
            )

            return ServiceResult.success_result(
                message=f"Found {len(events)} events",
                data={
                    "events": [e.to_dict() for e in events],
                    "limit": limit,
                    "offset": offset,
                    "filters": {
                        "start_time": start_time.isoformat() if start_time else None,
                        "end_time": end_time.isoformat() if end_time else None,
                        "event_types": event_types
                    }
                }
            )

        except Exception as e:
            logger.error(
                f"❌ Failed to query events | account={account_id} | error={type(e).__name__}",
                extra={
                    "account_id": str(account_id),
                    "error_type": type(e).__name__,
                    "error_message": str(e)
                },
                exc_info=True
            )
            return ServiceResult.error_result(
                message=f"Failed to query events: {str(e)}",
                errors=["QUERY_EVENTS_ERROR"]
            )
