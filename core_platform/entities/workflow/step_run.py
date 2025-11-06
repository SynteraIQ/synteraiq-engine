"""
Step Run Entity

Represents the execution of an individual step within a workflow run.
Tracks approvals, validations, and other step-level operations.
"""

from datetime import datetime
from typing import Optional, Dict, Any
from sqlalchemy import (
    Column, String, Text, ForeignKey, 
    DateTime, Integer, JSON, Index, CheckConstraint, Boolean
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from ..base import BaseEntity
from ..mixins import TenantScopedMixin, WorkspaceScopedMixin
from core_platform.constants import (
    STEP_STATUS_PENDING,
    STEP_STATUS_RUNNING,
    STEP_STATUS_COMPLETED,
    STEP_STATUS_FAILED,
    STEP_STATUS_SKIPPED,
    STEP_STATUS_WAITING,
    StepStatus,
    STEP_TYPE_APPROVAL,
    STEP_TYPE_NOTIFICATION,
    STEP_TYPE_CONDITION,
    STEP_TYPE_ACTION,
    STEP_TYPE_PARALLEL,
    STEP_TYPE_WAIT,
    StepType,
    APPROVAL_ACTION_APPROVE,
    APPROVAL_ACTION_REJECT,
    APPROVAL_ACTION_REQUEST_INFO,
    APPROVAL_ACTION_ESCALATE,
    ApprovalAction,
    validate_value
)


class StepRun(BaseEntity, TenantScopedMixin, WorkspaceScopedMixin):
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
        Index("ix_step_run_actor", "actor_id"),
        Index("ix_step_run_type_status", "step_type", "status"),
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
        comment="Type of step (approval, validation, notification, action, etc.)"
    )
    
    
    # ========== Actor/Assignment ==========
    actor_id = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'),
        nullable=True,
        index=True,
        comment="User who performed the action"
    )
    
    action = Column(
        String(100),
        nullable=True,
        comment="Action taken on this step"
    )
    
    
    # ========== Execution State ==========
    status = Column(
        String(50),
        nullable=False,
        default=STEP_STATUS_PENDING,
        comment="Status: pending, running, completed, failed, skipped, waiting"
    )
    
    sequence = Column(
        Integer,
        nullable=False,
        default=0,
        comment="Step sequence number in workflow (for ordering)"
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
    
    
    # ========== Results and Metadata ==========
    result = Column(
        JSON,
        nullable=True,
        comment="Step execution result data"
    )
    
    context = Column(
        JSON,
        nullable=False,
        default=dict,
        comment="Step execution context and configuration"
    )
    
    # ========== Error Handling ==========
    error_message = Column(
        Text,
        nullable=True,
        comment="Error message if step failed"
    )
    
    
    
    # ========== Relationships ==========
    workflow_run = relationship(
        "WorkflowRun",
        backref="steps"
    )
    
    actor = relationship(
        "User",
        foreign_keys=[actor_id]
    )
    
    # ========== Deserialization Methods ==========
    
    def get_config(self):
        """
        Deserialize step configuration to typed Pydantic model.
        
        CENTRALIZED DESERIALIZATION - use this instead of direct JSON access!
        
        Returns:
            Typed step config (ApprovalStepConfig, TriggerStepConfig, AutomationStepConfig, etc.)
            
        Raises:
            ValueError: If config is missing or invalid
            
        Example:
            step_run = await repo.get_by_id(step_id)
            config = step_run.get_config()  # ✅ Returns typed Pydantic model!
            
            # Type-safe access
            if isinstance(config, ApprovalStepConfig):
                print(config.assignment.role_code)  # IDE autocomplete!
                print(config.level)
                print(config.decision_type)
        """
        from core_platform.entities.workflow.steps import parse_step_config
        
        if not self.context or 'config' not in self.context:
            raise ValueError(
                f"Step run {self.id} ('{self.step_name}') has no config in context. "
                f"Context keys: {list(self.context.keys()) if self.context else 'None'}"
            )
        
        config_data = self.context['config']
        
        # Parse and return typed model
        return parse_step_config(config_data)
    
    # ========== Properties ==========
    @property
    def duration_seconds(self) -> Optional[float]:
        """Calculate step duration in seconds"""
        if self.started_at and self.completed_at:
            return (self.completed_at - self.started_at).total_seconds()
        return None
    
    @property
    def is_approval_step(self) -> bool:
        """Check if this is an approval step"""
        return self.step_type == StepType.APPROVAL.value
    
    @property
    def is_waiting(self) -> bool:
        """Check if step is waiting for action"""
        return self.status == StepStatus.WAITING_FOR_APPROVAL.value
    
    @property
    def is_complete(self) -> bool:
        """Check if step execution is complete"""
        return self.status in [
            StepStatus.COMPLETED.value,
            StepStatus.APPROVED.value,
            StepStatus.REJECTED.value,
            StepStatus.FAILED.value,
            StepStatus.SKIPPED.value,
            StepStatus.CANCELLED.value
        ]
    
    @property
    def has_errors(self) -> bool:
        """Check if step has errors"""
        if self.error_message:
            return True
        if isinstance(self.step_metadata, dict):
            validation = self.step_metadata.get('validation', {})
            return bool(validation.get('errors'))
        return False
    
    @property
    def decision(self) -> Optional[str]:
        """Get decision from result for approval steps"""
        if self.is_approval_step and isinstance(self.result, dict):
            return self.result.get('decision')
        return None
    
    @property
    def comments(self) -> Optional[str]:
        """Get comments from result"""
        if isinstance(self.result, dict):
            return self.result.get('comments')
        return None
    
    def __repr__(self) -> Any:
        return f"<StepRun(id={self.id}, step={self.step_name}, status={self.status})>"