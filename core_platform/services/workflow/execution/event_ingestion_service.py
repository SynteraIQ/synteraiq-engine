"""
Workflow event ingestion service.

Provides the persistence layer for validated workflow events before they
are dispatched to runtime handlers.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from flow.events.base import EventEnvelope, EventMetadata
from core_platform.entities.workflow.workflow_event import WorkflowEvent, WorkflowEventStatus
from core_platform.repositories.workflow.event import WorkflowEventRepository

logger = logging.getLogger(__name__)


class WorkflowEventIngestionService:
    """Co-ordinates durable persistence of workflow events."""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.repository = WorkflowEventRepository(session)

    async def enqueue_event(
        self,
        *,
        envelope: EventEnvelope,
        metadata: EventMetadata,
        priority: int = 0,
        source: Optional[str] = None,
        target_workflow_id: Optional[str] = None,
        target_workflow_type: Optional[str] = None,
    ) -> WorkflowEvent:
        """
        Persist an event and return the stored entity.

        Args:
            envelope: Validated event envelope.
            metadata: Event metadata snapshot.
            priority: Dispatch priority (lower processes earlier).
            source: Optional source/system tag.
            target_workflow_id: Optional specific workflow execution to signal.
            target_workflow_type: Optional workflow type routing hint.
        """
        context_dict = envelope.context.model_dump()
        tenant_id = context_dict.get("tenant_id")
        workspace_id = context_dict.get("workspace_id")

        metadata_snapshot: Dict[str, Any] = {
            "description": metadata.description,
            "event_type": metadata.event_type.value,
            "category": metadata.category.value,
            "version": metadata.version,
            "signal_name": metadata.signal_name,
            "tags": sorted(metadata.tags),
            "requires_correlation_id": metadata.requires_correlation_id,
            "requires_trace_id": metadata.requires_trace_id,
            "required_context_keys": sorted(metadata.required_context_keys),
            "optional_context_keys": sorted(metadata.optional_context_keys),
        }

        event = await self.repository.create_event(
            event_name=envelope.event_name,
            event_version=envelope.version,
            event_type=metadata.event_type.value,
            category=metadata.category.value,
            signal_name=metadata.signal_name,
            status=WorkflowEventStatus.PENDING.value,
            priority=priority,
            source=source,
            tenant_id=str(tenant_id) if tenant_id else None,
            workspace_id=str(workspace_id) if workspace_id else None,
            correlation_id=context_dict.get("correlation_id"),
            causation_id=context_dict.get("causation_id"),
            trace_id=context_dict.get("trace_id"),
            triggered_by=context_dict.get("triggered_by"),
            target_workflow_id=target_workflow_id,
            target_workflow_type=target_workflow_type,
            available_at=datetime.now(timezone.utc),
            payload=envelope.payload,
            context=context_dict,
            metadata_snapshot=metadata_snapshot,
        )

        logger.info(
            "Workflow event enqueued",
            extra={
                "event_id": str(event.id),
                "event_name": envelope.event_name,
                "tenant_id": tenant_id,
                "correlation_id": context_dict.get("correlation_id"),
                "source": source,
            },
        )

        return event


