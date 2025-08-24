"""
Step Run Entity

Represents the execution of an individual step within a workflow run.
Tracks approvals, validations, and other step-level operations.
"""

from datetime import datetime
from typing import Optional
from enum import Enum
from sqlalchemy import (
    Column, String, Text, ForeignKey, 
    DateTime, Integer, JSON, Index, CheckConstraint
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from ..base import BaseEntity
from ..mixins import WorkspaceEntityMixin


class StepStatus(str, Enum):
    """Step execution status values"""
    PENDING = "pending"
    RUNNING = "running"
    WAITING_FOR_APPROVAL = "waiting_for_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"
    CANCELLED = "cancelled"


class StepRun(BaseEntity, WorkspaceEntityMixin):
    """
    Execution record for an individual workflow step.
    
    Tracks the state and outcome of each step in a workflow run,
    including approvals, validations, notifications, and custom actions.
    
    Production Features:
    - Immutable audit trail of step execution
    - Approval tracking with decision and comments
    - Performance metrics per step
    - Assignment and delegation support
    - SLA/deadline tracking
    """
    
    __tablename__ = "step_runs"
    __table_args__ = (
        Index("ix_step_run_workflow", "workflow_run_id"),
        Index("ix_step_run_status", "status"),
        Index("ix_step_run_assigned", "assigned_to"),
        Index("ix_step_run_due", "due_at"),
        Index("ix_step_run_type_status", "step_type", "status"),
        CheckConstraint("step_order >= 0", name="ck_step_run_valid_order"),
    )
    
    # ========== Parent Workflow ==========
    workflow_run_id = Column(
        UUID(as_uuid=True),
        ForeignKey('workflow_runs.id', ondelete='CASCADE'),
        nullable=False,
        comment="Parent workflow run"
    )
    
    # ========== Step Identity ==========
    step_id = Column(
        String(100),
        nullable=False,
        comment="Unique step identifier from workflow definition"
    )
    
    step_name = Column(
        String(255),
        nullable=False,
        comment="Human-readable step name"
    )
    
    step_type = Column(
        String(50),
        nullable=False,
        comment="Type: approval, validation, notification, action, parallel, conditional"
    )
    
    step_order = Column(
        Integer,
        nullable=False,
        comment="Execution order within the workflow"
    )
    
    # ========== Assignment ==========
    assigned_to = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'),
        nullable=True,
        index=True,
        comment="User assigned to complete this step"
    )
    
    assigned_role = Column(
        UUID(as_uuid=True),
        ForeignKey('roles.id', ondelete='SET NULL'),
        nullable=True,
        comment="Role that can complete this step"
    )
    
    delegated_from = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'),
        nullable=True,
        comment="Original assignee if step was delegated"
    )
    
    # ========== Execution State ==========
    status = Column(
        String(50),
        nullable=False,
        default="pending",
        comment="Status: pending, running, completed, failed, skipped, waiting_approval, approved, rejected, cancelled"
    )
    
    decision = Column(
        String(50),
        nullable=True,
        comment="Decision for approval steps: approved, rejected, needs_info, escalated"
    )
    
    decision_reason = Column(
        String(100),
        nullable=True,
        comment="Categorized reason for the decision"
    )
    
    # ========== Comments and Notes ==========
    comments = Column(
        Text,
        nullable=True,
        comment="User comments or approval notes"
    )
    
    internal_notes = Column(
        Text,
        nullable=True,
        comment="Internal system notes or error details"
    )
    
    # ========== Timing ==========
    started_at = Column(
        DateTime,
        nullable=True,
        comment="When step execution started"
    )
    
    completed_at = Column(
        DateTime,
        nullable=True,
        comment="When step execution completed"
    )
    
    due_at = Column(
        DateTime,
        nullable=True,
        index=True,
        comment="Deadline for step completion"
    )
    
    response_time_seconds = Column(
        Integer,
        nullable=True,
        comment="Time taken to complete step in seconds"
    )
    
    # ========== Step Data ==========
    input_data = Column(
        JSON,
        nullable=False,
        default=dict,
        comment="Input data passed to the step"
    )
    
    output_data = Column(
        JSON,
        nullable=True,
        comment="Output data from step execution"
    )
    
    step_config = Column(
        JSON,
        nullable=False,
        default=dict,
        comment="Step configuration from workflow definition"
    )
    
    # ========== Validation Results ==========
    validation_results = Column(
        JSON,
        nullable=True,
        comment="Results from validation steps"
    )
    
    validation_errors = Column(
        JSON,
        nullable=True,
        comment="Validation errors if any"
    )
    
    # ========== Error Handling ==========
    error_message = Column(
        Text,
        nullable=True,
        comment="Error message if step failed"
    )
    
    error_code = Column(
        String(100),
        nullable=True,
        comment="Structured error code"
    )
    
    retry_count = Column(
        Integer,
        nullable=False,
        default=0,
        comment="Number of retry attempts for this step"
    )
    
    # ========== External Integration ==========
    external_task_id = Column(
        String(255),
        nullable=True,
        comment="External system task ID (e.g., JIRA, ServiceNow)"
    )
    
    external_status = Column(
        String(100),
        nullable=True,
        comment="Status from external system"
    )
    
    # ========== Notification Tracking ==========
    notifications_sent = Column(
        JSON,
        nullable=True,
        comment="Record of notifications sent for this step"
    )
    
    reminder_count = Column(
        Integer,
        nullable=False,
        default=0,
        comment="Number of reminders sent"
    )
    
    # ========== Relationships ==========
    workflow_run = relationship(
        "WorkflowRun",
        backref="step_runs"
    )
    
    assignee = relationship(
        "User",
        foreign_keys=[assigned_to],
        backref="assigned_steps"
    )
    
    delegator = relationship(
        "User",
        foreign_keys=[delegated_from]
    )
    
    role = relationship(
        "Role",
        foreign_keys=[assigned_role]
    )
    
    # ========== Properties ==========
    @property
    def duration_seconds(self) -> Optional[float]:
        """Calculate step duration in seconds"""
        if self.started_at and self.completed_at:
            return (self.completed_at - self.started_at).total_seconds()
        return None
    
    @property
    def is_overdue(self) -> bool:
        """Check if step is overdue"""
        if self.due_at and not self.completed_at:
            return datetime.utcnow() > self.due_at
        return False
    
    @property
    def is_approval_step(self) -> bool:
        """Check if this is an approval step"""
        return self.step_type == 'approval'
    
    @property
    def is_complete(self) -> bool:
        """Check if step is complete"""
        return self.status in ['completed', 'approved', 'rejected', 'skipped']
    
    @property
    def needs_action(self) -> bool:
        """Check if step needs user action"""
        return self.status in ['pending', 'waiting_approval', 'running']
    
    def __repr__(self):
        return f"<StepRun(id={self.id}, step={self.step_name}, status={self.status})>"