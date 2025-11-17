"""
WorkflowEventDLQ entity - persistent dead-letter event entries.

Stores handler failures for workflow events so they can be replayed with
controlled backoff and operator intervention.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID

from core_platform.entities.base import BaseEntity


class WorkflowEventDLQ(BaseEntity):
    """
    Dead-letter queue entry for a workflow event handler failure.
    """

    __tablename__ = "workflow_event_dlq"
    __table_args__ = (
        Index("ix_workflow_event_dlq_next_attempt", "next_attempt_at"),
        Index(
            "uq_workflow_event_dlq_event_handler",
            "event_id",
            "handler_name",
            unique=True,
        ),
    )

    event_id = Column(
        PGUUID(as_uuid=True),
        ForeignKey("workflow_events.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Workflow event associated with this DLQ entry.",
    )
    event_name = Column(String(150), nullable=False, comment="Event name snapshot.")
    handler_name = Column(String(128), nullable=False, comment="Failing handler name.")
    tenant_id = Column(String(64), nullable=True, comment="Tenant context snapshot.")
    correlation_id = Column(
        String(128),
        nullable=True,
        comment="Correlation identifier snapshot.",
    )
    last_error = Column(Text, nullable=False, comment="Truncated error message.")
    retry_count = Column(Integer, nullable=False, default=0)
    max_retries = Column(Integer, nullable=False, default=5)
    next_attempt_at = Column(
        DateTime(timezone=True),
        nullable=True,
        comment="When the event becomes eligible for replay.",
    )
    last_attempt_at = Column(
        DateTime(timezone=True),
        nullable=True,
        comment="When a replay was last attempted.",
    )
    locked_at = Column(DateTime(timezone=True), nullable=True)
    locked_by = Column(String(64), nullable=True, comment="Dispatcher lock owner.")
    metadata_snapshot = Column(
        JSONB,
        nullable=True,
        comment="Metadata snapshot to assist replay tooling.",
    )

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the DLQ entry for diagnostics or CLI output."""
        return {
            "id": str(self.id),
            "event_id": str(self.event_id),
            "event_name": self.event_name,
            "handler_name": self.handler_name,
            "tenant_id": self.tenant_id,
            "correlation_id": self.correlation_id,
            "retry_count": self.retry_count,
            "max_retries": self.max_retries,
            "next_attempt_at": (
                self.next_attempt_at.isoformat() if self.next_attempt_at else None
            ),
            "last_attempt_at": (
                self.last_attempt_at.isoformat() if self.last_attempt_at else None
            ),
            "locked_by": self.locked_by,
            "locked_at": self.locked_at.isoformat() if self.locked_at else None,
            "last_error": self.last_error,
        }


__all__ = ["WorkflowEventDLQ"]


