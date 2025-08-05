"""
Workflow  Models

This module contains the improved generic workflow models that support
efficient querying with joins and can be used for any type of workflow.
"""

import enum
import uuid
from datetime import datetime
from typing import Optional, Dict, Any

from sqlalchemy import (
    Column, String, DateTime, Text, JSON, ForeignKey, Enum as SQLEnum,
    Boolean, Integer, UniqueConstraint, Index, Numeric
)
from sqlalchemy.dialects.postgresql import UUID as PostgresUUID
from sqlalchemy.orm import relationship

from .base import Base, TenantScopedWithMetadata


# Reason Enums for different action types

class HoldReason(enum.Enum):
    """Reasons for putting a workflow/step on hold"""
    SCHEDULE_MEETING = "SCHEDULE_MEETING"
    MORE_INFO_REQUIRED = "MORE_INFO_REQUIRED"
    BUDGET_CLARIFICATION = "BUDGET_CLARIFICATION"
    TECHNICAL_REVIEW = "TECHNICAL_REVIEW"
    COMPLIANCE_REVIEW = "COMPLIANCE_REVIEW"
    EXECUTIVE_REVIEW = "EXECUTIVE_REVIEW"
    AWAITING_EXTERNAL_APPROVAL = "AWAITING_EXTERNAL_APPROVAL"
    RESOURCE_UNAVAILABLE = "RESOURCE_UNAVAILABLE"
    PENDING_DOCUMENTATION = "PENDING_DOCUMENTATION"
    OTHER = "OTHER"


class RejectReason(enum.Enum):
    """Reasons for rejecting a workflow/step"""
    BUDGET_EXCEEDED = "BUDGET_EXCEEDED"
    INSUFFICIENT_JUSTIFICATION = "INSUFFICIENT_JUSTIFICATION"
    NOT_ALIGNED_WITH_STRATEGY = "NOT_ALIGNED_WITH_STRATEGY"
    DUPLICATE_REQUEST = "DUPLICATE_REQUEST"
    INCOMPLETE_INFORMATION = "INCOMPLETE_INFORMATION"
    POLICY_VIOLATION = "POLICY_VIOLATION"
    TIMING_ISSUE = "TIMING_ISSUE"
    ALTERNATIVE_SOLUTION_EXISTS = "ALTERNATIVE_SOLUTION_EXISTS"
    RISK_TOO_HIGH = "RISK_TOO_HIGH"
    OTHER = "OTHER"


class EscalateReason(enum.Enum):
    """Reasons for escalating a workflow/step"""
    EXCEEDS_AUTHORITY = "EXCEEDS_AUTHORITY"
    URGENT_DECISION_NEEDED = "URGENT_DECISION_NEEDED"
    CONFLICT_OF_INTEREST = "CONFLICT_OF_INTEREST"
    SPECIAL_APPROVAL_REQUIRED = "SPECIAL_APPROVAL_REQUIRED"
    POLICY_EXCEPTION_NEEDED = "POLICY_EXCEPTION_NEEDED"
    RISK_ASSESSMENT_REQUIRED = "RISK_ASSESSMENT_REQUIRED"
    OTHER = "OTHER"


class CancelReason(enum.Enum):
    """Reasons for cancelling a workflow/step"""
    REQUESTER_WITHDREW = "REQUESTER_WITHDREW"
    DUPLICATE_REQUEST = "DUPLICATE_REQUEST"
    NO_LONGER_NEEDED = "NO_LONGER_NEEDED"
    REPLACED_BY_OTHER = "REPLACED_BY_OTHER"
    BUDGET_FROZEN = "BUDGET_FROZEN"
    PROJECT_CANCELLED = "PROJECT_CANCELLED"
    EXPIRED = "EXPIRED"
    OTHER = "OTHER"


class ReturnReason(enum.Enum):
    """Reasons for returning a workflow/step for revision"""
    INCOMPLETE_INFORMATION = "INCOMPLETE_INFORMATION"
    INCORRECT_AMOUNT = "INCORRECT_AMOUNT"
    MISSING_ATTACHMENTS = "MISSING_ATTACHMENTS"
    NEEDS_CLARIFICATION = "NEEDS_CLARIFICATION"
    WRONG_CATEGORY = "WRONG_CATEGORY"
    POLICY_ADJUSTMENTS = "POLICY_ADJUSTMENTS"
    OTHER = "OTHER"


class SkipReason(enum.Enum):
    """Reasons for skipping a workflow step"""
    AUTO_APPROVED = "AUTO_APPROVED"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    ALREADY_APPROVED = "ALREADY_APPROVED"
    THRESHOLD_NOT_MET = "THRESHOLD_NOT_MET"
    DELEGATED_AUTHORITY = "DELEGATED_AUTHORITY"
    OTHER = "OTHER"


class StepType(enum.Enum):
    """Types of workflow steps"""
    APPROVAL = "APPROVAL"
    REVIEW = "REVIEW"
    NOTIFICATION = "NOTIFICATION"
    SYSTEM_ACTION = "SYSTEM_ACTION"
    MANUAL_TASK = "MANUAL_TASK"
    CONDITION = "CONDITION"  # For conditional branching
    PARALLEL_GATEWAY = "PARALLEL_GATEWAY"  # For parallel execution


class WorkflowStatus(enum.Enum):
    """Workflow status enumeration"""
    DRAFT = "DRAFT"
    PENDING = "PENDING"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"
    ERROR = "ERROR"
    ON_HOLD = "ON_HOLD"  # Added to match CapEx needs


class StepStatus(enum.Enum):
    """Step status enumeration"""
    PENDING = "PENDING"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    SKIPPED = "SKIPPED"
    FAILED = "FAILED"
    EXPIRED = "EXPIRED"
    WAITING = "WAITING"  # Waiting for external event


class ActionType(enum.Enum):
    """Types of actions that can be taken on a step"""
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    COMMENTED = "COMMENTED"
    ESCALATED = "ESCALATED"
    REASSIGNED = "REASSIGNED"
    CANCELLED = "CANCELLED"
    HOLD = "HOLD"  # Put on hold
    RESUME = "RESUME"  # Resume from hold
    DELEGATE = "DELEGATE"  # Delegate to another user
    RETURNED = "RETURNED"  # Return for revision
    SKIPPED = "SKIPPED"  # Skip this step


class Workflow(TenantScopedWithMetadata):
    """Generic workflow that can be used for any process"""
    __tablename__ = "workflows"

    id = Column(PostgresUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    # Workflow details
    name = Column(String(255), nullable=False)
    workflow_type = Column(String(50), nullable=False, index=True)  # 'capex_approval', 'expense_approval', etc.
    workflow_version = Column(String(20), default="1.0", nullable=False)  # Support versioning

    # External references
    temporal_workflow_id = Column(String(255), nullable=True, unique=True, index=True)
    temporal_run_id = Column(String(255), nullable=True)  # Temporal run ID
    reference_id = Column(String(100), nullable=True, index=True)  # External reference (e.g., proposal ID)
    reference_type = Column(String(50), nullable=True)  # Type of reference (e.g., 'capex_proposal')

    # Status tracking
    status = Column(SQLEnum(WorkflowStatus), default=WorkflowStatus.PENDING, nullable=False, index=True)
    current_step_number = Column(Integer, default=1, nullable=False)
    total_steps = Column(Integer, default=0, nullable=False)

    # Timing
    started_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    expected_completion_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    last_activity_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    # Hold support
    on_hold_reason = Column(String(255), nullable=True)
    on_hold_notes = Column(Text, nullable=True)
    on_hold_since = Column(DateTime, nullable=True)

    # Flags
    auto_approved = Column(Boolean, default=False, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    is_test = Column(Boolean, default=False, nullable=False)  # For testing workflows

    # Initiator info
    initiated_by_id = Column(PostgresUUID(as_uuid=True), nullable=False)
    initiated_by_name = Column(String(255), nullable=True)
    initiated_by_email = Column(String(255), nullable=True)

    # Additional metadata
    workflow_config = Column(JSON, nullable=True)  # Store workflow-specific configuration
    context_data = Column(JSON, nullable=True)  # Runtime context data

    # Relationships
    steps = relationship("Step", back_populates="workflow", cascade="all, delete-orphan", order_by="Step.step_number")

    # Constraints and indexes
    __table_args__ = (
        Index('idx_workflows_account_id', 'account_id'),
        Index('idx_workflows_organization_id', 'organization_id'),
        Index('idx_workflows_created_at', 'created_at'),
        Index('idx_workflows_status', 'status'),
        Index('idx_workflows_type', 'workflow_type'),
        Index('idx_workflows_reference', 'reference_type', 'reference_id'),
        Index('idx_workflows_initiated_by', 'initiated_by_id'),
        {'extend_existing': True}
    )

    def __repr__(self):
        return f"<Workflow(id={self.id}, type={self.workflow_type}, status={self.status})>"


class Step(Base):
    """Generic step that can be part of any workflow"""
    __tablename__ = "steps"

    id = Column(PostgresUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workflow_id = Column(PostgresUUID(as_uuid=True), ForeignKey("workflows.id"), nullable=False)

    # Step details
    step_number = Column(Integer, nullable=False)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    step_type = Column(SQLEnum(StepType), nullable=False, index=True)

    # Status
    status = Column(SQLEnum(StepStatus), default=StepStatus.PENDING, nullable=False, index=True)

    # Assignment
    assigned_to_id = Column(PostgresUUID(as_uuid=True), nullable=True, index=True)
    assigned_to_name = Column(String(255), nullable=True)
    assigned_to_email = Column(String(255), nullable=True)
    assigned_to_role = Column(String(100), nullable=True)  # Role-based assignment
    assigned_to_group = Column(String(100), nullable=True)  # Group-based assignment

    # Configuration (JSON for flexibility)
    # For APPROVAL type: {"approval_level": "manager", "required_approvers": 1, "approver_role": "Department Manager"}
    # For REVIEW type: {"review_type": "technical", "required_reviewers": 2}
    # For NOTIFICATION type: {"recipients": ["user1", "user2"], "template": "approval_notification"}
    # For CONDITION type: {"condition": "amount > 50000", "true_next": 3, "false_next": 5}
    config = Column(JSON, nullable=True)

    # Timing
    timeout_hours = Column(Integer, default=72, nullable=False)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    expires_at = Column(DateTime, nullable=True)

    # Result data (what this step produced)
    result_data = Column(JSON, nullable=True)

    # Relationships
    workflow = relationship("Workflow", back_populates="steps")
    step_actions = relationship("StepAction", back_populates="step", cascade="all, delete-orphan", order_by="StepAction.created_at")

    # Constraints
    __table_args__ = (
        UniqueConstraint('workflow_id', 'step_number', name='uq_workflow_step_number'),
        Index('idx_steps_workflow_id', 'workflow_id'),
        Index('idx_steps_status', 'status'),
        Index('idx_steps_type', 'step_type'),
        Index('idx_steps_expires_at', 'expires_at'),
        Index('idx_steps_assigned_to', 'assigned_to_id'),
        {'extend_existing': True}
    )

    def __repr__(self):
        return f"<Step(id={self.id}, number={self.step_number}, type={self.step_type}, status={self.status})>"


class StepAction(Base):
    """Actions taken on a step (approvals, rejections, comments, etc.)"""
    __tablename__ = "step_actions"

    id = Column(PostgresUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    step_id = Column(PostgresUUID(as_uuid=True), ForeignKey("steps.id"), nullable=False)

    # Action details
    action_type = Column(SQLEnum(ActionType), nullable=False, index=True)
    actor_id = Column(PostgresUUID(as_uuid=True), nullable=False, index=True)  # User who took the action
    actor_name = Column(String(255), nullable=False)
    actor_email = Column(String(255), nullable=True)
    actor_role = Column(String(100), nullable=True)

    # Delegation support
    on_behalf_of_id = Column(PostgresUUID(as_uuid=True), nullable=True)  # If acting on behalf of someone
    on_behalf_of_name = Column(String(255), nullable=True)

    # Action data
    comments = Column(Text, nullable=True)
    
    # Structured reason based on action type
    # Store as string but validate against appropriate enum
    action_reason = Column(String(50), nullable=True)  # Generic reason from enum
    
    # Workflow-specific reason (optional)
    specific_reason = Column(String(100), nullable=True)  # Specific to workflow type
    
    # Additional context
    reason_details = Column(Text, nullable=True)  # Free-form explanation
    
    # Additional data like approved_amount, conditions, attachments, etc.
    # For APPROVED: {"approved_amount": 15000.00, "conditions": "Subject to quarterly review"}
    # For REJECTED: {"suggestions": ["Reduce scope", "Split into phases"]}
    # For HOLD: {"expected_resume_date": "2024-01-20", "follow_up_required": true}
    data = Column(JSON, nullable=True)

    # File attachments (store references)
    attachments = Column(JSON, nullable=True)  # [{"name": "file.pdf", "url": "s3://...", "size": 1024}]

    # Timing
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    step = relationship("Step", back_populates="step_actions")

    # Indexes
    __table_args__ = (
        Index('idx_step_actions_step_id', 'step_id'),
        Index('idx_step_actions_actor_id', 'actor_id'),
        Index('idx_step_actions_created_at', 'created_at'),
        Index('idx_step_actions_action_type', 'action_type'),
        {'extend_existing': True}
    )

    def __repr__(self):
        return f"<StepAction(id={self.id}, type={self.action_type}, actor={self.actor_name})>"


# Optional: Workflow templates for system-defined workflows
class WorkflowTemplate(TenantScopedWithMetadata):
    """Pre-defined workflow templates"""
    __tablename__ = "workflow_templates"

    id = Column(PostgresUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    # Template info
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    workflow_type = Column(String(50), nullable=False)
    version = Column(String(20), default="1.0", nullable=False)

    # Template definition
    template_config = Column(JSON, nullable=False)  # Complete workflow definition

    # Usage
    is_active = Column(Boolean, default=True, nullable=False)
    is_system = Column(Boolean, default=False, nullable=False)  # System vs user-created
    usage_count = Column(Integer, default=0, nullable=False)

    __table_args__ = (
        UniqueConstraint('account_id', 'organization_id', 'workflow_type', 'version',
                         name='uq_workflow_template_type_version'),
        Index('idx_workflow_templates_type', 'workflow_type'),
        Index('idx_workflow_templates_active', 'is_active'),
        {'extend_existing': True}
    )
