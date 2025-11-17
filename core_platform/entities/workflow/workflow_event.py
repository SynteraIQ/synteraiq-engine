"""
WorkflowEvent entity - durable workflow event persistence.

Stores validated events emitted into the workflow engine for durable
ingestion, dispatch, and recovery workflows.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, Optional

from sqlalchemy import (
    Column,
    DateTime,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB

from core_platform.entities.base import BaseEntity


class WorkflowEventStatus(str, Enum):
    """Lifecycle status for workflow events."""

    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class WorkflowEvent(BaseEntity):
    """
    Durable event persisted before dispatch to workflow handlers.

    Columns capture the validated payload, event metadata, tenant context,
    delivery hints, and processing lifecycle.
    """

    __tablename__ = "workflow_events"
    __table_args__ = (
        Index("ix_workflow_events_status_available", "status", "available_at"),
        Index("ix_workflow_events_event_name_status", "event_name", "status"),
        Index("ix_workflow_events_correlation_id", "correlation_id"),
        Index("ix_workflow_events_tenant_status", "tenant_id", "status"),
    )

    event_name = Column(String(150), nullable=False, comment="Canonical event identifier")
    event_version = Column(String(32), nullable=False, default="1.0.0")
    event_type = Column(String(32), nullable=True, comment="Event type classification from metadata")
    category = Column(String(32), nullable=False, default="custom")
    signal_name = Column(String(128), nullable=True, comment="Temporal signal name to emit")

    status = Column(
        String(32),
        nullable=False,
        default=WorkflowEventStatus.PENDING.value,
        comment="Current lifecycle state",
    )
    priority = Column(Integer, nullable=False, default=0, comment="Lower numbers process first")
    source = Column(String(128), nullable=True, comment="Originating subsystem or component")

    tenant_id = Column(String(64), nullable=True, comment="Tenant/account identifier from context")
    workspace_id = Column(String(64), nullable=True, comment="Workspace identifier when available")
    correlation_id = Column(String(128), nullable=True, comment="Correlation ID for tracing")
    causation_id = Column(String(128), nullable=True, comment="Originating event identifier")
    trace_id = Column(String(128), nullable=True, comment="Distributed tracing identifier")
    triggered_by = Column(String(128), nullable=True, comment="User/system that triggered the event")

    target_workflow_id = Column(String(255), nullable=True, comment="Specific workflow execution target")
    target_workflow_type = Column(String(128), nullable=True, comment="Workflow type routing hint")

    available_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        comment="When the event becomes eligible for dispatch",
    )
    processing_started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    locked_at = Column(DateTime(timezone=True), nullable=True)
    locked_by = Column(String(64), nullable=True, comment="Worker identifier holding the lock")

    retry_count = Column(Integer, nullable=False, default=0)
    max_retries = Column(Integer, nullable=False, default=5)
    last_error = Column(Text, nullable=True)

    payload = Column(JSONB, nullable=False, comment="Validated event payload")
    context = Column(JSONB, nullable=False, comment="EventContext as JSON")
    metadata_snapshot = Column(
        JSONB,
        nullable=True,
        comment="Snapshot of EventMetadata (description, tags, requirements)",
    )

    def mark_processing(self, worker_id: str) -> None:
        """Mark the event as processing for the specified worker."""
        self.status = WorkflowEventStatus.PROCESSING.value
        self.locked_by = worker_id
        self.locked_at = datetime.now(timezone.utc)
        self.processing_started_at = self.locked_at

    def mark_completed(self) -> None:
        """Mark the event as completed."""
        self.status = WorkflowEventStatus.COMPLETED.value
        self.completed_at = datetime.now(timezone.utc)
        self.locked_at = None
        self.locked_by = None

    def mark_failed(self, error_message: str) -> None:
        """Record a failure and increment retry counter."""
        self.status = WorkflowEventStatus.FAILED.value
        self.last_error = error_message[-1000:]
        self.locked_at = None
        self.locked_by = None
        self.retry_count += 1

    def to_dict(self) -> Dict[str, Any]:
        """Serialize event for logging or diagnostics."""
        return {
            "id": str(self.id),
            "event_name": self.event_name,
            "event_version": self.event_version,
            "status": self.status,
            "priority": self.priority,
            "tenant_id": self.tenant_id,
            "workspace_id": self.workspace_id,
            "correlation_id": self.correlation_id,
            "retry_count": self.retry_count,
            "available_at": self.available_at.isoformat() if self.available_at else None,
            "processing_started_at": (
                self.processing_started_at.isoformat() if self.processing_started_at else None
            ),
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
        }


