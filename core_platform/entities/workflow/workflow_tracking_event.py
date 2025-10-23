"""
Workflow Tracking Event Entity

Represents individual tracking events in a workflow's lifecycle.
Provides complete audit trail and observability for workflows.
"""

from datetime import datetime
from enum import Enum as PyEnum
from typing import Dict, Any, Optional
from sqlalchemy import (
    Column, String, ForeignKey, 
    DateTime, Index
)
from sqlalchemy.dialects.postgresql import ENUM as PGEnum
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins import TenantScopedMixin, WorkspaceScopedMixin


class TrackingEventType(str, PyEnum):
    """Types of workflow tracking events."""
    # Workflow lifecycle events
    WORKFLOW_STARTED = "workflow_started"
    WORKFLOW_PAUSED = "workflow_paused"
    WORKFLOW_RESUMED = "workflow_resumed"
    WORKFLOW_COMPLETED = "workflow_completed"
    WORKFLOW_FAILED = "workflow_failed"
    WORKFLOW_CANCELLED = "workflow_cancelled"
    
    # Step events
    STEP_STARTED = "step_started"
    STEP_COMPLETED = "step_completed"
    STEP_FAILED = "step_failed"
    STEP_SKIPPED = "step_skipped"
    STEP_RETRIED = "step_retried"
    STEP_TIMEOUT = "step_timeout"
    STEP_WAITING_FOR_EVENT = "step_waiting_for_event"
    
    # Approval events
    APPROVAL_REQUESTED = "approval_requested"
    APPROVAL_APPROVED = "approval_approved"
    APPROVAL_REJECTED = "approval_rejected"
    APPROVAL_DELEGATED = "approval_delegated"
    APPROVAL_TIMEOUT = "approval_timeout"
    
    # SLA events
    SLA_WARNING = "sla_warning"
    SLA_BREACHED = "sla_breached"
    
    # Error events
    ERROR_OCCURRED = "error_occurred"
    RETRY_ATTEMPTED = "retry_attempted"


# Legacy list for backward compatibility
TRACKING_EVENT_TYPES = [e.value for e in TrackingEventType]


class WorkflowTrackingEvent(BaseEntity, TenantScopedMixin, WorkspaceScopedMixin):
    """
    Workflow Tracking Event Entity
    
    Tracks every state change and significant action in a workflow's lifecycle.
    Provides complete audit trail for compliance, debugging, and analytics.
    
    Features:
    - Complete event history
    - Actor tracking (who did what)
    - State transitions (before/after)
    - Metadata for debugging
    - Time-series data for analytics
    """
    
    __tablename__ = "workflow_tracking_events"
    __table_args__ = (
        # Index for querying events by workflow run
        Index("idx_tracking_events_workflow_time", "workflow_run_id", "timestamp"),
        # Index for workspace-wide analytics
        Index("idx_tracking_events_workspace_time", "workspace_id", "timestamp"),
        # Index for event type analytics
        Index("idx_tracking_events_type_time", "event_type", "timestamp"),
        # Index for user activity tracking
        Index("idx_tracking_events_actor", "actor_id", "timestamp", 
              postgresql_where="actor_id IS NOT NULL"),
    )
    
    # ========== Workflow Reference ==========
    workflow_run_id = Column(
        UUID(as_uuid=True),
        ForeignKey('workflow_runs.id', ondelete='CASCADE'),
        nullable=False,
        index=True,
        comment="The workflow run this event belongs to"
    )
    
    # ========== Event Details ==========
    event_type = Column(
        PGEnum(
            TrackingEventType,
            name='tracking_event_type',
            create_type=False,
            values_callable=lambda enum_cls: [e.value for e in enum_cls]
        ),
        nullable=False,
        index=True,
        comment="Type of event: workflow_started, step_completed, approval_requested, etc."
    )
    
    timestamp = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        index=True,
        comment="When this event occurred"
    )
    
    # ========== Actor (Who triggered this event) ==========
    actor_id = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'),
        nullable=True,
        comment="User who triggered this event (if human action)"
    )
    
    actor_type = Column(
        String(50),
        nullable=True,
        comment="Type of actor: user (human), system (automated), integration (external system)"
    )
    
    # ========== Step Context (if event is step-related) ==========
    step_id = Column(
        String(100),
        nullable=True,
        comment="Step identifier if event is related to a specific step"
    )
    
    step_name = Column(
        String(200),
        nullable=True,
        comment="Step name for easier readability"
    )
    
    # ========== Event Data ==========
    previous_state = Column(
        JSONB,
        nullable=True,
        comment="State before the event occurred (for state transitions)"
    )
    
    new_state = Column(
        JSONB,
        nullable=True,
        comment="State after the event occurred (for state transitions)"
    )
    
    event_metadata = Column(
        "metadata",  # Keep DB column name as 'metadata' for backward compatibility
        JSONB,
        nullable=False,
        default=dict,
        comment="Additional event-specific data (duration_ms, error details, approval comments, etc.)"
    )
    
    # ========== Relationships ==========
    workflow_run = relationship(
        "WorkflowRun",
        back_populates="tracking_events",
        foreign_keys=[workflow_run_id]
    )
    
    actor = relationship(
        "User",
        foreign_keys=[actor_id]
    )
    
    # ========== Helper Methods ==========
    @property
    def is_workflow_event(self) -> bool:
        """Check if this is a workflow-level event"""
        return self.event_type.startswith('workflow_')
    
    @property
    def is_step_event(self) -> bool:
        """Check if this is a step-level event"""
        return self.event_type.startswith('step_')
    
    @property
    def is_approval_event(self) -> bool:
        """Check if this is an approval event"""
        return self.event_type.startswith('approval_')
    
    @property
    def is_sla_event(self) -> bool:
        """Check if this is an SLA event"""
        return self.event_type.startswith('sla_')
    
    @property
    def duration_ms(self) -> Optional[int]:
        """Get duration from metadata if available"""
        if isinstance(self.event_metadata, dict):
            return self.event_metadata.get('duration_ms')
        return None
    
    @property
    def error_message(self) -> Optional[str]:
        """Get error message from metadata if available"""
        if isinstance(self.event_metadata, dict):
            return self.event_metadata.get('error') or self.event_metadata.get('error_message')
        return None
    
    def __repr__(self) -> str:
        return f"<WorkflowTrackingEvent(type={self.event_type}, workflow_run_id={self.workflow_run_id})>"

