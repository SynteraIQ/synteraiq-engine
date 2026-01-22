"""
Audit Export Service

Orchestrates audit event exports by coordinating repository streaming
and user lookup. Does NOT handle serialization - that's the job of
dedicated serializers (CSVSerializer, JSONSerializer).

This service follows the separation of concerns principle:
- Service: Business logic and orchestration
- Serializers: Data formatting (CSV, JSON, etc.)
- Router: HTTP concerns (streaming response, headers, etc.)
"""

from typing import Dict, Optional, AsyncIterator, List
from uuid import UUID
from datetime import datetime, timedelta, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.repositories.audit.event_store_repository import EventStoreRepository
from core_platform.repositories.core.user import UserRepository
from core_platform.entities.audit.audit_event import AuditEvent
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class AuditExportService(BaseService):
    """
    Service for orchestrating audit event exports.

    Responsibilities:
    - Coordinate data streaming from repository
    - Build user lookup for actor display names
    - Generate file metadata (names, timestamps)
    - Return stream iterators for router to consume

    Does NOT:
    - Serialize to CSV/JSON (use dedicated serializers)
    - Handle HTTP streaming (router's job)
    - Format data (mapper's job)
    """

    def get_service_name(self) -> str:
        return "AuditExportService"

    async def _build_user_lookup_for_entity(
        self,
        entity_type: str,
        entity_id: UUID,
        sample_size: int = 100
    ) -> Dict[str, str]:
        """
        Build user lookup by sampling entity events.

        For large exports, we don't want to load all events just to build
        the user lookup. Instead, we sample the first N events to extract
        unique actor IDs.

        Args:
            entity_type: Entity type
            entity_id: Entity UUID
            sample_size: Number of events to sample for user extraction

        Returns:
            Dictionary mapping user_id (str) to display name
        """
        try:
            event_repo = EventStoreRepository(self.session)

            # Sample first batch of events to extract actor IDs
            sample_events = await event_repo.get_entity_events(
                entity_type=entity_type,
                entity_id=entity_id,
                limit=sample_size
            )

            # Extract unique actor IDs
            actor_ids = {event.actor_id for event in sample_events if event.actor_id}

            return await self._fetch_users_for_lookup(actor_ids)

        except Exception as e:
            logger.warning(
                f"Failed to build user lookup | error={str(e)} | Continuing without user lookup",
                exc_info=True
            )
            return {}

    async def _build_user_lookup_for_account(
        self,
        account_id: UUID,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        event_types: Optional[List[str]] = None,
        sample_size: int = 100
    ) -> Dict[str, str]:
        """
        Build user lookup by sampling account events.

        Args:
            account_id: Account UUID
            start_time: Filter start time
            end_time: Filter end time
            event_types: Event type filters
            sample_size: Number of events to sample

        Returns:
            Dictionary mapping user_id (str) to display name
        """
        try:
            event_repo = EventStoreRepository(self.session)

            # Sample first batch of events to extract actor IDs
            sample_events = await event_repo.get_events_by_account(
                account_id=account_id,
                start_time=start_time,
                end_time=end_time,
                event_types=event_types,
                limit=sample_size
            )

            # Extract unique actor IDs
            actor_ids = {event.actor_id for event in sample_events if event.actor_id}

            return await self._fetch_users_for_lookup(actor_ids)

        except Exception as e:
            logger.warning(
                f"Failed to build user lookup | error={str(e)} | Continuing without user lookup",
                exc_info=True
            )
            return {}

    async def _fetch_users_for_lookup(self, actor_ids: set) -> Dict[str, str]:
        """
        Fetch users and build lookup dictionary.

        Args:
            actor_ids: Set of user UUIDs

        Returns:
            Dictionary mapping user_id (str) to display name
        """
        if not actor_ids:
            return {}

        user_repo = UserRepository(self.session)
        user_lookup = {}

        for actor_id in actor_ids:
            try:
                user = await user_repo.get_by_id(actor_id)
                if user:
                    user_lookup[str(actor_id)] = user.full_name or user.email
            except Exception as e:
                logger.debug(f"Could not fetch user {actor_id}: {str(e)}")
                continue

        return user_lookup

    async def prepare_entity_history_export(
        self,
        entity_type: str,
        entity_id: UUID,
        limit: int = 10000
    ) -> ServiceResult[Dict]:
        """
        Prepare entity history export by setting up stream and metadata.

        Returns stream iterator and metadata for router to handle serialization.

        Args:
            entity_type: Type of entity
            entity_id: Entity UUID
            limit: Maximum records to export

        Returns:
            ServiceResult with:
            - event_stream: AsyncIterator of event batches
            - user_lookup: Dict mapping user IDs to names
            - filename_prefix: Base filename (without extension)
            - entity_type: Entity type
            - entity_id: Entity ID
        """
        try:
            logger.info(
                f"Preparing entity history export | type={entity_type} | id={entity_id}",
                extra={"entity_type": entity_type, "entity_id": str(entity_id)}
            )

            # Build user lookup from sample
            user_lookup = await self._build_user_lookup_for_entity(
                entity_type=entity_type,
                entity_id=entity_id
            )

            # Set up event stream
            event_repo = EventStoreRepository(self.session)
            event_stream = event_repo.stream_entity_events(
                entity_type=entity_type,
                entity_id=entity_id,
                batch_size=100,
                max_records=limit
            )

            # Generate filename prefix
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename_prefix = f"audit_history_{entity_type}_{entity_id}_{timestamp}"

            logger.info(
                f"✅ Export prepared | type={entity_type} | id={entity_id}",
                extra={"filename_prefix": filename_prefix}
            )

            return ServiceResult.success_result(
                message=f"Export stream ready for {entity_type}:{entity_id}",
                data={
                    "event_stream": event_stream,
                    "user_lookup": user_lookup,
                    "filename_prefix": filename_prefix,
                    "entity_type": entity_type,
                    "entity_id": str(entity_id)
                }
            )

        except Exception as e:
            logger.error(
                f"❌ Failed to prepare entity export | error={type(e).__name__}: {str(e)}",
                exc_info=True
            )
            return ServiceResult.error_result(
                message=f"Failed to prepare export: {str(e)}",
                errors=["EXPORT_PREPARATION_ERROR"]
            )

    async def prepare_account_activity_export(
        self,
        account_id: UUID,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        event_types: Optional[List[str]] = None,
        entity_types: Optional[List[str]] = None,
        limit: int = 10000
    ) -> ServiceResult[Dict]:
        """
        Prepare account activity export by setting up stream and metadata.

        Args:
            account_id: Account UUID
            start_time: Filter events after this time
            end_time: Filter events before this time
            event_types: Filter by event types
            entity_types: Filter by entity types (applied in-stream)
            limit: Maximum records to export

        Returns:
            ServiceResult with stream and metadata
        """
        try:
            logger.info(
                f"Preparing account activity export | account={account_id}",
                extra={"account_id": str(account_id)}
            )

            # Default to last 30 days if no time range specified
            if not start_time:
                start_time = datetime.now(timezone.utc) - timedelta(days=30)

            # Build user lookup from sample
            user_lookup = await self._build_user_lookup_for_account(
                account_id=account_id,
                start_time=start_time,
                end_time=end_time,
                event_types=event_types
            )

            # Set up event stream
            event_repo = EventStoreRepository(self.session)
            event_stream = event_repo.stream_account_events(
                account_id=account_id,
                start_time=start_time,
                end_time=end_time,
                event_types=event_types,
                batch_size=100,
                max_records=limit
            )

            # Generate filename prefix
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename_prefix = f"account_activity_{account_id}_{timestamp}"

            logger.info(
                f"✅ Export prepared | account={account_id}",
                extra={"filename_prefix": filename_prefix}
            )

            return ServiceResult.success_result(
                message=f"Export stream ready for account {account_id}",
                data={
                    "event_stream": event_stream,
                    "user_lookup": user_lookup,
                    "filename_prefix": filename_prefix,
                    "entity_types_filter": entity_types,  # Router will apply this filter
                    "filters": {
                        "start_time": start_time.isoformat() if start_time else None,
                        "end_time": end_time.isoformat() if end_time else None,
                        "event_types": event_types,
                        "entity_types": entity_types
                    }
                }
            )

        except Exception as e:
            logger.error(
                f"❌ Failed to prepare account export | error={type(e).__name__}: {str(e)}",
                exc_info=True
            )
            return ServiceResult.error_result(
                message=f"Failed to prepare export: {str(e)}",
                errors=["EXPORT_PREPARATION_ERROR"]
            )

    async def prepare_user_activity_export(
        self,
        account_id: UUID,
        user_id: UUID,
        days: int = 30,
        limit: int = 10000
    ) -> ServiceResult[Dict]:
        """
        Prepare user activity export by setting up stream and metadata.

        Args:
            account_id: Account UUID (for filtering)
            user_id: User UUID to filter by
            days: Number of days to look back
            limit: Maximum records to export

        Returns:
            ServiceResult with stream and metadata
        """
        try:
            logger.info(
                f"Preparing user activity export | user={user_id} | days={days}",
                extra={"user_id": str(user_id), "days": days}
            )

            start_time = datetime.now(timezone.utc) - timedelta(days=days)

            # Build user lookup (mainly for the target user)
            user_lookup = await self._fetch_users_for_lookup({user_id})

            # Set up event stream for account (will need filtering by actor_id)
            event_repo = EventStoreRepository(self.session)
            event_stream = event_repo.stream_account_events(
                account_id=account_id,
                start_time=start_time,
                batch_size=100,
                max_records=limit * 10  # Over-fetch since we'll filter by actor
            )

            # Generate filename prefix
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename_prefix = f"user_activity_{user_id}_{timestamp}"

            logger.info(
                f"✅ Export prepared | user={user_id}",
                extra={"filename_prefix": filename_prefix}
            )

            return ServiceResult.success_result(
                message=f"Export stream ready for user {user_id}",
                data={
                    "event_stream": event_stream,
                    "user_lookup": user_lookup,
                    "filename_prefix": filename_prefix,
                    "actor_filter": user_id,  # Router will apply this filter
                    "period_days": days
                }
            )

        except Exception as e:
            logger.error(
                f"❌ Failed to prepare user export | error={type(e).__name__}: {str(e)}",
                exc_info=True
            )
            return ServiceResult.error_result(
                message=f"Failed to prepare export: {str(e)}",
                errors=["EXPORT_PREPARATION_ERROR"]
            )
