"""
Optional second channel for audit events (handover: disabled).

Audit events are persisted in PostgreSQL via ``EventStoreService.store_event``.
This module keeps a small ``EventPublisher`` API for tests or future adapters
(watchers, message buses) without any Redis dependency.
"""

from __future__ import annotations

from typing import Any, Dict, Optional
from uuid import UUID

from core_platform.entities.audit.audit_event import AuditEvent
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class EventPublisher:
    """
    No-op publisher: does not connect to Redis or any external broker.

    ``publish_event`` / ``publish_event_sync`` return success without side effects.
    """

    def __init__(self, _unused_stream_backend: Any = None) -> None:
        del _unused_stream_backend
        self._initialized = False
        self._stats = {"published": 0, "failed": 0, "retries": 0}

    async def initialize(self) -> bool:
        self._initialized = True
        logger.debug("EventPublisher: stream publishing disabled (PostgreSQL-only audit)")
        return True

    def _build_stream_name(self, account_id: UUID, entity_type: str) -> str:
        return f"audit:{account_id}:{entity_type}"

    def _serialize_event(self, event: AuditEvent) -> Dict[str, str]:
        return {
            "event_id": str(event.id),
            "event_type": event.event_type,
            "entity_type": event.entity_type,
            "entity_id": str(event.entity_id),
            "account_id": str(event.account_id),
            "actor_id": str(event.actor_id) if event.actor_id else "",
            "payload": str(event.payload),
            "metadata": str(event.event_metadata) if event.event_metadata else "",
            "timestamp": event.timestamp.isoformat(),
            "stream_id": event.stream_id,
        }

    async def publish_event(
        self,
        event: AuditEvent,
        max_retries: int = 3,
        retry_delay: float = 0.1,
    ) -> bool:
        del event, max_retries, retry_delay
        return True

    async def publish_event_sync(
        self,
        event: AuditEvent,
        max_retries: int = 3,
        retry_delay: float = 0.1,
    ) -> bool:
        del event, max_retries, retry_delay
        return True

    async def get_stream_info(self, account_id: UUID, entity_type: str) -> Optional[Dict[str, Any]]:
        del account_id, entity_type
        return None

    async def close(self) -> None:
        self._initialized = False

    def get_stats(self) -> Dict[str, int]:
        return self._stats.copy()

    def reset_stats(self) -> None:
        self._stats = {"published": 0, "failed": 0, "retries": 0}
