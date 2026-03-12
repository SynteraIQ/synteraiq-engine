"""
Workflow Instance Entity

Represents a running instance of a workflow definition.
Tracks the current state and progress of a workflow execution.
"""

from datetime import datetime
from typing import Dict, Any, Optional
from sqlalchemy import (
    Column, String, Text, ForeignKey,
    DateTime, Integer, JSON, Index, CheckConstraint
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins import TenantScopedMixin, WorkspaceScopedMixin
from core_platform.constants import (
    RUN_STATUS_PENDING,
    RUN_STATUS_RUNNING,
    RUN_STATUS_COMPLETED,
    RUN_STATUS_FAILED,
    RUN_STATUS_CANCELLED,
    RUN_STATUS_PAUSED,
    RUN_STATUS_EXPIRED,
    RunStatus,
    validate_value
)


class WorkflowRun(BaseEntity, TenantScopedMixin, WorkspaceScopedMixin):
    """
    A runtime instance of a workflow definition.

    Tracks the execution of a specific workflow for a business entity
    (e.g., a CapEx proposal going through approval).

    Production Features:
    - Immutable audit trail of workflow execution
    - State machine tracking
    - Performance metrics (start, end, duration)
    - Error handling and retry capability
    - Context data for business entity
    """

    __tablename__ = "workflow_runs"
    __table_args__ = (
        Index("ix_workflow_run_definition", "workflow_definition_id"),
        Index("ix_workflow_run_status", "status"),
        Index("ix_workflow_run_entity", "entity_type", "entity_id"),
        Index("ix_workflow_run_workspace_status", "workspace_id", "status"),
        Index("ix_workflow_run_started", "started_at"),
        CheckConstraint("current_step >= 0", name="ck_workflow_run_valid_step"),
        # SLA monitoring index
        CheckConstraint("progress_percentage >= 0 AND progress_percentage <= 100", name="workflow_runs_progress_percentage_check"),
    )

    # ========== Workflow Reference ==========
    workflow_definition_id = Column(
        UUID(as_uuid=True),
        ForeignKey('workflow_definitions.id', ondelete='RESTRICT'),
        nullable=False,
        comment="The workflow definition being executed"
    )

    temporal_workflow_id = Column(
        String(255),
        nullable=True,
        comment="Temporal workflow ID (for signal routing) - format: {entity_type}-{entity_number}-{workflow_run_id}"
    )


    # ========== Business Entity Reference ==========
    entity_type = Column(
        String(50),
        nullable=False,
        comment="Type of entity (e.g., 'capex_proposal', 'purchase_order')"
    )

    entity_id = Column(
        UUID(as_uuid=True),
        nullable=False,
        comment="ID of the business entity"
    )

    # Note: entity_data is stored in the 'context' JSON field
    # The context field contains both workflow context and entity snapshot data

    # ========== Execution State ==========
    status = Column(
        String(50),
        nullable=False,
        default=RUN_STATUS_RUNNING,
        comment="Current status: pending, running, completed, failed, cancelled, paused, expired"
    )

    current_step = Column(
        String(100),
        nullable=True,
        comment="Current step identifier"
    )

    run_number = Column(
        String(50),
        nullable=False,
        comment="Unique run number within workspace"
    )

    # ========== Timing ==========
    started_at = Column(
        DateTime,
        nullable=True,
        comment="When the workflow execution started"
    )

    completed_at = Column(
        DateTime,
        nullable=True,
        comment="When the workflow execution completed"
    )


    # ========== Execution Context ==========
    context = Column(
        JSON,
        nullable=False,
        default=dict,
        comment="Workflow execution context and data"
    )

    # ========== Entity Snapshot & Audit Trail ==========
    entity_snapshot = Column(
        JSON,
        nullable=False,
        default=dict,
        comment="Immutable snapshot of entity at workflow start time - used for audit trail and historical reference"
    )

    # ========== SLA Tracking ==========
    sla_deadline = Column(
        DateTime,
        nullable=True,
        comment="Deadline for workflow completion based on SLA configuration"
    )

    sla_status = Column(
        String(20),
        nullable=True,
        comment="SLA status: on_track (within SLA), at_risk (approaching deadline), breached (past deadline)"
    )

    # ========== Progress Tracking ==========
    progress_percentage = Column(
        Integer,
        nullable=False,
        default=0,
        comment="Workflow completion progress: 0 (not started) to 100 (completed)"
    )

    # ========== Error Handling ==========
    error_message = Column(
        Text,
        nullable=True,
        comment="Error message if workflow failed"
    )


    # ========== User Tracking ==========
    started_by = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'),
        nullable=False,
        comment="User who started the workflow"
    )

    completed_by = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'),
        nullable=True,
        comment="User who completed the workflow"
    )

    cancelled_by = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'),
        nullable=True,
        comment="User who cancelled the workflow"
    )

    cancelled_at = Column(
        DateTime,
        nullable=True,
        comment="When the workflow was cancelled"
    )

    cancel_reason = Column(
        Text,
        nullable=True,
        comment="Reason for cancellation"
    )


    # ========== Relationships ==========
    workflow_definition = relationship(
        "WorkflowDefinition",
        backref="runs"
    )

    starter = relationship(
        "User",
        foreign_keys=[started_by]
    )

    completer = relationship(
        "User",
        foreign_keys=[completed_by]
    )

    canceller = relationship(
        "User",
        foreign_keys=[cancelled_by]
    )

    approval_requests = relationship(
        "ApprovalRequest",
        back_populates="workflow_run",
        cascade="all, delete-orphan",
        lazy="selectin"
    )

    # Tracking events relationship
    tracking_events = relationship(
        "WorkflowTrackingEvent",
        back_populates="workflow_run",
        cascade="all, delete-orphan",
        order_by="WorkflowTrackingEvent.timestamp",
        lazy="dynamic"
    )

    # Step runs relationship - defined via backref in StepRun entity
    # Accessible via 'steps' attribute

    # ========== Properties ==========
    @property
    def duration_seconds(self) -> Optional[float]:
        """Calculate workflow duration in seconds"""
        if self.started_at and self.completed_at:
            return (self.completed_at - self.started_at).total_seconds()
        return None

    # Removed context property - it was shadowing the column
    # Context is a JSON column that stores workflow context data

    @property
    def input_data(self) -> Dict[str, Any]:
        """Get input data from context"""
        if isinstance(self.context, dict):
            return self.context.get('input', {})
        return {}

    @property
    def output_data(self) -> Dict[str, Any]:
        """Get output data from context"""
        if isinstance(self.context, dict):
            return self.context.get('output', {})
        return {}

    @property
    def is_active(self) -> bool:
        """Check if workflow is currently active"""
        return self.status in [RUN_STATUS_RUNNING, RUN_STATUS_PENDING]

    @property
    def is_complete(self) -> bool:
        """Check if workflow has completed (success, failure, rejected, or expired). No further step actions allowed."""
        return self.status in [
            RUN_STATUS_COMPLETED,
            RUN_STATUS_FAILED,
            RUN_STATUS_CANCELLED,
            "rejected",  # Stored by persistence when proposal is rejected; no RUN_STATUS_REJECTED constant
            RUN_STATUS_EXPIRED,
        ]

    @property
    def can_resume(self) -> bool:
        """Check if workflow can be resumed"""
        return self.status in [RUN_STATUS_PAUSED, RUN_STATUS_FAILED]

    def __repr__(self) -> Any:
        return f"<WorkflowRun(id={self.id}, entity={self.entity_type}:{self.entity_id}, status={self.status})>"
