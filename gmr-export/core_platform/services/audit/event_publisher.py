"""
EventPublisher - Publishes audit events to Redis Streams for real-time consumption.

Architecture:
    PostgreSQL (audit_events) → Redis Streams → Consumers

    - PostgreSQL: Source of truth (durable, queryable)
    - Redis Streams: Real-time event distribution

Stream Naming Convention:
    audit:{account_id}:{entity_type}

    Examples:
    - audit:abc123:workspace
    - audit:abc123:user
    - audit:abc123:proposal

Error Handling:
    - Redis failures NEVER block the operation
    - Fire-and-forget pattern with comprehensive logging
    - Automatic retry with exponential backoff
    - Graceful degradation if Redis is unavailable
"""

import asyncio
from typing import Dict, Any, Optional
from uuid import UUID
from datetime import datetime

from core_platform.services.redis import BaseRedisClient
from core_platform.entities.audit.audit_event import AuditEvent
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class EventPublisher:
    """
    Publishes audit events to Redis Streams for real-time consumption.

    Features:
    - Non-blocking async publishing
    - Automatic retry with exponential backoff
    - Comprehensive error handling
    - Performance monitoring
    - Stream management
    """

    def __init__(self, redis_client: Optional[BaseRedisClient] = None):
        """
        Initialize EventPublisher.

        Args:
            redis_client: Redis client instance (creates new one if None)
        """
        self.redis_client = redis_client
        self._initialized = False
        self._stats = {
            "published": 0,
            "failed": 0,
            "retries": 0
        }

    async def initialize(self) -> bool:
        """
        Initialize Redis connection.

        Returns:
            True if successful, False otherwise
        """
        if self._initialized:
            return True

        try:
            # Create Redis client if not provided
            if self.redis_client is None:
                self.redis_client = BaseRedisClient()

            # Initialize Redis connection
            if not await self.redis_client.initialize():
                logger.warning("Redis client initialization failed - EventPublisher will run in degraded mode")
                return False

            self._initialized = True
            logger.info("EventPublisher initialized successfully")
            return True

        except Exception as e:
            logger.error(f"Failed to initialize EventPublisher: {e}", exc_info=True)
            return False

    def _build_stream_name(self, account_id: UUID, entity_type: str) -> str:
        """
        Build Redis stream name.

        Args:
            account_id: Account UUID
            entity_type: Entity type (workspace, user, proposal, etc.)

        Returns:
            Stream name in format: audit:{account_id}:{entity_type}
        """
        return f"audit:{account_id}:{entity_type}"

    def _serialize_event(self, event: AuditEvent) -> Dict[str, str]:
        """
        Serialize event for Redis Streams.

        Redis Streams require string keys and values.

        Args:
            event: AuditEvent to serialize

        Returns:
            Dictionary with string keys and values
        """
        return {
            "event_id": str(event.id),
            "event_type": event.event_type,
            "entity_type": event.entity_type,
            "entity_id": str(event.entity_id),
            "account_id": str(event.account_id),
            "actor_id": str(event.actor_id) if event.actor_id else "",
            "payload": str(event.payload),  # JSON string
            "metadata": str(event.event_metadata) if event.event_metadata else "",
            "timestamp": event.timestamp.isoformat(),
            "stream_id": event.stream_id
        }

    async def publish_event(
        self,
        event: AuditEvent,
        max_retries: int = 3,
        retry_delay: float = 0.1
    ) -> bool:
        """
        Publish event to Redis Stream (non-blocking).

        This method uses fire-and-forget pattern:
        - Spawns background task for publishing
        - Never blocks the caller
        - Logs errors but doesn't raise exceptions

        Args:
            event: AuditEvent to publish
            max_retries: Maximum retry attempts
            retry_delay: Initial retry delay in seconds

        Returns:
            True (always - fire-and-forget)
        """
        # Fire-and-forget: spawn background task
        asyncio.create_task(
            self._publish_with_retry(event, max_retries, retry_delay)
        )
        return True

    async def _publish_with_retry(
        self,
        event: AuditEvent,
        max_retries: int,
        retry_delay: float
    ) -> None:
        """
        Internal method to publish event with retry logic.

        This runs in background and never raises exceptions.

        Args:
            event: AuditEvent to publish
            max_retries: Maximum retry attempts
            retry_delay: Initial retry delay in seconds
        """
        if not self._initialized or not self.redis_client:
            logger.debug(
                f"EventPublisher not initialized - skipping publish | event_id={event.id}",
                extra={"event_id": str(event.id), "event_type": event.event_type}
            )
            return

        stream_name = self._build_stream_name(event.account_id, event.entity_type)
        serialized_event = self._serialize_event(event)

        for attempt in range(max_retries):
            try:
                # Use Redis XADD to add event to stream
                message_id = await self.redis_client.redis.xadd(
                    stream_name,
                    serialized_event,
                    maxlen=10000  # Keep last 10k events per stream
                )

                self._stats["published"] += 1

                logger.info(
                    f"✅ Event published to Redis | stream={stream_name} | message_id={message_id.decode() if isinstance(message_id, bytes) else message_id}",
                    extra={
                        "event_id": str(event.id),
                        "event_type": event.event_type,
                        "entity_type": event.entity_type,
                        "stream_name": stream_name,
                        "message_id": message_id.decode() if isinstance(message_id, bytes) else message_id
                    }
                )
                return  # Success

            except Exception as e:
                self._stats["retries"] += 1

                if attempt < max_retries - 1:
                    # Exponential backoff
                    wait_time = retry_delay * (2 ** attempt)
                    logger.warning(
                        f"Failed to publish event, retrying in {wait_time}s | attempt={attempt + 1}/{max_retries} | error={type(e).__name__}",
                        extra={
                            "event_id": str(event.id),
                            "event_type": event.event_type,
                            "attempt": attempt + 1,
                            "max_retries": max_retries,
                            "error_type": type(e).__name__,
                            "error_message": str(e)
                        }
                    )
                    await asyncio.sleep(wait_time)
                else:
                    # Final failure
                    self._stats["failed"] += 1
                    logger.error(
                        f"❌ Failed to publish event after {max_retries} attempts | stream={stream_name}",
                        extra={
                            "event_id": str(event.id),
                            "event_type": event.event_type,
                            "entity_type": event.entity_type,
                            "stream_name": stream_name,
                            "error_type": type(e).__name__,
                            "error_message": str(e)
                        },
                        exc_info=True
                    )

    async def publish_event_sync(
        self,
        event: AuditEvent,
        max_retries: int = 3,
        retry_delay: float = 0.1
    ) -> bool:
        """
        Publish event synchronously (blocks until complete).

        Use this only when you need to ensure event is published
        before continuing (e.g., critical audit events).

        Args:
            event: AuditEvent to publish
            max_retries: Maximum retry attempts
            retry_delay: Initial retry delay in seconds

        Returns:
            True if published successfully, False otherwise
        """
        if not self._initialized or not self.redis_client:
            logger.debug(
                f"EventPublisher not initialized - skipping sync publish | event_id={event.id}"
            )
            return False

        stream_name = self._build_stream_name(event.account_id, event.entity_type)
        serialized_event = self._serialize_event(event)

        for attempt in range(max_retries):
            try:
                message_id = await self.redis_client.redis.xadd(
                    stream_name,
                    serialized_event,
                    maxlen=10000
                )

                self._stats["published"] += 1

                logger.info(
                    f"✅ Event published synchronously | stream={stream_name} | message_id={message_id.decode() if isinstance(message_id, bytes) else message_id}",
                    extra={
                        "event_id": str(event.id),
                        "event_type": event.event_type,
                        "stream_name": stream_name
                    }
                )
                return True

            except Exception as e:
                self._stats["retries"] += 1

                if attempt < max_retries - 1:
                    wait_time = retry_delay * (2 ** attempt)
                    logger.warning(
                        f"Failed to publish event synchronously, retrying in {wait_time}s | attempt={attempt + 1}",
                        extra={"event_id": str(event.id), "attempt": attempt + 1}
                    )
                    await asyncio.sleep(wait_time)
                else:
                    self._stats["failed"] += 1
                    logger.error(
                        f"❌ Failed to publish event synchronously after {max_retries} attempts",
                        extra={
                            "event_id": str(event.id),
                            "error_type": type(e).__name__
                        },
                        exc_info=True
                    )
                    return False

    async def get_stream_info(self, account_id: UUID, entity_type: str) -> Optional[Dict[str, Any]]:
        """
        Get information about a Redis Stream.

        Args:
            account_id: Account UUID
            entity_type: Entity type

        Returns:
            Stream info or None if stream doesn't exist
        """
        if not self._initialized or not self.redis_client:
            return None

        stream_name = self._build_stream_name(account_id, entity_type)

        try:
            info = await self.redis_client.redis.xinfo_stream(stream_name)

            return {
                "stream_name": stream_name,
                "length": info.get(b"length", 0),
                "first_entry": info.get(b"first-entry"),
                "last_entry": info.get(b"last-entry"),
                "groups": info.get(b"groups", 0)
            }

        except Exception as e:
            logger.error(
                f"Failed to get stream info | stream={stream_name} | error={type(e).__name__}",
                extra={"stream_name": stream_name, "error": str(e)}
            )
            return None

    async def close(self) -> None:
        """Close Redis connection."""
        if self.redis_client:
            await self.redis_client.close()
            self._initialized = False
            logger.info("EventPublisher closed")

    def get_stats(self) -> Dict[str, int]:
        """
        Get publishing statistics.

        Returns:
            Dictionary with stats: published, failed, retries
        """
        return self._stats.copy()

    def reset_stats(self) -> None:
        """Reset statistics counters."""
        self._stats = {
            "published": 0,
            "failed": 0,
            "retries": 0
        }
        logger.debug("EventPublisher stats reset")
