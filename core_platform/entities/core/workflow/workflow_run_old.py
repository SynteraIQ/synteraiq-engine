"""
Workflow Run and Step Run Entities

Execution instances of workflows with runtime state and metrics.
"""

from datetime import datetime
from sqlalchemy import (
    Column, String, Text, DateTime, ForeignKey, Integer,
    DECIMAL, Index, UniqueConstraint, Boolean
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID, JSONB, ARRAY
from sqlalchemy.orm import relationship

from core_platform.entities.core.base import BaseEntity
from core_platform.entities.core.mixins import TenantScopedMixin, WorkspaceScopedMixin


class WorkflowRun(BaseEntity, TenantScopedMixin, WorkspaceScopedMixin):
    """
    Execution instance of a workflow.
    Tracks runtime state, results, and metrics.
    
    Key Concepts:
    - Immutable snapshot of definition at execution time
    - Tracks complete execution state
    - Links to any target entity generically
    - Supports resubmission/revision
    - NO soft delete - audit logs must be immutable
    - MUST belong to a workspace for proper scoping
    """
    __tablename__ = "workflow_runs"
    
    # account_id comes from TenantScopedMixin (required)
    # workspace_id comes from WorkspaceScopedMixin (required)
    
    # ========== Link to Definition (REQUIRED) ==========
    definition_id = Column(
        PGUUID(as_uuid=True), 
        ForeignKey("workflow_definitions.id"), 
        nullable=False, 
        index=True,
        comment="Workflow definition being executed"
    )
    
    definition_version = Column(
        String(50), 
        nullable=False,
        comment="Version of definition used"
    )
    
    definition_snapshot = Column(
        JSONB, 
        nullable=False,
        comment="Immutable copy of definition at execution time"
    )
    
    # ========== Target Entity (Generic) ==========
    target_type = Column(
        String(100), 
        nullable=False, 
        index=True,
        comment="Entity type: CapexProposal, PurchaseOrder, LeaveRequest, etc."
    )
    
    target_id = Column(
        PGUUID(as_uuid=True), 
        nullable=False, 
        index=True,
        comment="ID of the target entity"
    )
    
    # ========== Execution Context ==========
    domain = Column(
        String(50), 
        nullable=False, 
        index=True,
        comment="Business domain for quick filtering"
    )
    
    context = Column(
        JSONB, 
        nullable=False, 
        default={},
        comment="Runtime context and variables"
    )
    
    # ========== State ==========
    status = Column(
        String(20), 
        nullable=False, 
        default="pending", 
        index=True,
        comment="pending, running, completed, failed, cancelled, timeout"
    )
    
    current_group_id = Column(
        String(255), 
        nullable=True,
        comment="Currently executing step group"
    )
    
    current_step_id = Column(
        String(255), 
        nullable=True,
        comment="Currently executing step"
    )
    
    # ========== Progress ==========
    total_steps = Column(
        Integer, 
        default=0,
        comment="Total number of steps"
    )
    
    completed_steps = Column(
        Integer, 
        default=0,
        comment="Number of completed steps"
    )
    
    progress_percentage = Column(
        Integer, 
        default=0,
        comment="Progress percentage (0-100)"
    )
    
    # ========== Results ==========
    outputs = Column(
        JSONB, 
        nullable=True, 
        default={},
        comment="Workflow outputs"
    )
    
    error_message = Column(
        Text, 
        nullable=True,
        comment="Error message if failed"
    )
    
    error_details = Column(
        JSONB, 
        nullable=True,
        comment="Detailed error information"
    )
    
    # ========== Metrics ==========
    total_cost = Column(
        DECIMAL(10, 4), 
        nullable=True,
        comment="Total cost of execution"
    )
    
    tokens_used = Column(
        Integer, 
        nullable=True,
        comment="Total tokens used (for AI agents)"
    )
    
    api_calls_made = Column(
        Integer, 
        nullable=True,
        comment="Total API calls made"
    )
    
    # ========== Timing ==========
    started_at = Column(
        DateTime, 
        nullable=True,
        comment="When execution started"
    )
    
    completed_at = Column(
        DateTime, 
        nullable=True,
        comment="When execution completed"
    )
    
    timeout_at = Column(
        DateTime, 
        nullable=True,
        comment="When execution will timeout"
    )
    
    duration_seconds = Column(
        Integer, 
        nullable=True,
        comment="Total duration in seconds"
    )
    
    # ========== User ==========
    initiated_by = Column(
        PGUUID(as_uuid=True), 
        nullable=False,
        comment="User who initiated the workflow"
    )
    
    cancelled_by = Column(
        PGUUID(as_uuid=True), 
        nullable=True,
        comment="User who cancelled (if applicable)"
    )
    
    # ========== Resubmission ==========
    parent_run_id = Column(
        PGUUID(as_uuid=True), 
        ForeignKey("workflow_runs.id"), 
        nullable=True,
        comment="Parent run if this is a resubmission"
    )
    
    revision_number = Column(
        Integer, 
        default=0,
        comment="Revision number for resubmissions"
    )
    
    # ========== External Integration ==========
    external_id = Column(
        String(255), 
        nullable=True,
        comment="External system ID (e.g., Temporal workflow ID)"
    )
    
    external_status = Column(
        JSONB, 
        nullable=True,
        comment="Status from external system"
    )
    
    # ========== Metadata ==========
    meta_data = Column("metadata",
        JSONB, 
        default={}, 
        nullable=False,
        comment="Additional metadata"
    )
    
    # ========== Relationships ==========
    definition = relationship(
        "WorkflowDefinition",
        back_populates="runs"
    )
    
    step_runs = relationship(
        "StepRun",
        back_populates="workflow_run",
        cascade="all, delete-orphan",
        order_by="StepRun.created_at"
    )
    
    parent_run = relationship(
        "WorkflowRun",
        remote_side="WorkflowRun.id",
        backref="child_runs"
    )
    
    # ========== Indexes ==========
    __table_args__ = (
        Index('idx_run_target', 'target_type', 'target_id'),
        Index('idx_run_domain_status', 'domain', 'status'),
        Index('idx_run_account_status', 'account_id', 'status'),
        Index('idx_run_started_at', 'started_at'),
        Index('idx_run_external_id', 'external_id'),
    )
    
    def __repr__(self):
        return f"<WorkflowRun {self.id} ({self.domain}:{self.status})>"


class StepRun(BaseEntity, TenantScopedMixin, WorkspaceScopedMixin):
    """
    Execution of a single step (agent invocation) within a workflow.
    
    Tracks:
    - Step execution state
    - Agent performance metrics
    - Input/output data
    - Decisions and approvals
    - NO soft delete - audit logs must be immutable
    - Inherits workspace scope from parent WorkflowRun
    """
    __tablename__ = "step_runs"
    
    # ========== Parent Workflow ==========
    workflow_run_id = Column(
        PGUUID(as_uuid=True), 
        ForeignKey("workflow_runs.id"), 
        nullable=False,
        index=True,
        comment="Parent workflow run"
    )
    
    # ========== Step Identity ==========
    group_id = Column(
        String(255), 
        nullable=False,
        comment="Step group identifier"
    )
    
    step_id = Column(
        String(255), 
        nullable=False,
        comment="Step identifier from definition"
    )
    
    step_name = Column(
        String(255), 
        nullable=False,
        comment="Human-readable step name"
    )
    
    step_type = Column(
        String(50), 
        nullable=False,
        comment="Type: approval, validation, processing, notification, etc."
    )
    
    # ========== Agent Information ==========
    agent_type = Column(
        String(50), 
        nullable=False,
        comment="Agent type: human, ai, system, external"
    )
    
    agent_engine = Column(
        String(50), 
        nullable=False,
        comment="Engine: gpt-4, claude, human-in-loop, lambda, etc."
    )
    
    agent_config = Column(
        JSONB, 
        nullable=False, 
        default={},
        comment="Agent configuration"
    )
    
    # ========== Execution State ==========
    status = Column(
        String(20), 
        nullable=False, 
        default="pending",
        comment="pending, running, completed, failed, skipped, timeout"
    )
    
    # ========== Data ==========
    inputs = Column(
        JSONB, 
        nullable=False, 
        default={},
        comment="Step inputs"
    )
    
    outputs = Column(
        JSONB, 
        nullable=True,
        comment="Step outputs"
    )
    
    error_message = Column(
        Text, 
        nullable=True,
        comment="Error message if failed"
    )
    
    error_details = Column(
        JSONB, 
        nullable=True,
        comment="Detailed error information"
    )
    
    # ========== Timing ==========
    start_time = Column(
        DateTime, 
        nullable=True,
        comment="When step started"
    )
    
    end_time = Column(
        DateTime, 
        nullable=True,
        comment="When step ended"
    )
    
    duration_ms = Column(
        Integer, 
        nullable=True,
        comment="Duration in milliseconds"
    )
    
    timeout_at = Column(
        DateTime, 
        nullable=True,
        comment="When step will timeout"
    )
    
    # ========== Metrics ==========
    cost = Column(
        DECIMAL(10, 6), 
        nullable=True,
        comment="Cost of this step"
    )
    
    tokens_used = Column(
        Integer, 
        nullable=True,
        comment="Tokens used (for AI agents)"
    )
    
    api_calls = Column(
        Integer, 
        nullable=True,
        comment="API calls made"
    )
    
    # ========== Retry Information ==========
    retry_count = Column(
        Integer, 
        default=0,
        comment="Number of retries"
    )
    
    max_retries = Column(
        Integer, 
        default=3,
        comment="Maximum retries allowed"
    )
    
    retry_delay_seconds = Column(
        Integer, 
        nullable=True,
        comment="Delay between retries"
    )
    
    # ========== Assignment (for human tasks) ==========
    assigned_to = Column(
        ARRAY(String), 
        nullable=True,
        comment="User IDs or roles assigned to"
    )
    
    assigned_at = Column(
        DateTime, 
        nullable=True,
        comment="When task was assigned"
    )
    
    completed_by = Column(
        PGUUID(as_uuid=True), 
        nullable=True,
        comment="User who completed (for human tasks)"
    )
    
    # ========== Decisions (for approval steps) ==========
    decisions = Column(
        JSONB, 
        nullable=True,
        comment="Approval decisions and comments"
    )
    
    # ========== Metadata ==========
    meta_data = Column("metadata",
        JSONB, 
        default={}, 
        nullable=False,
        comment="Additional metadata"
    )
    
    # ========== Relationships ==========
    workflow_run = relationship(
        "WorkflowRun",
        back_populates="step_runs"
    )
    
    # ========== Constraints & Indexes ==========
    __table_args__ = (
        UniqueConstraint('workflow_run_id', 'step_id', name='uq_step_run'),
        Index('idx_step_run_workflow', 'workflow_run_id'),
        Index('idx_step_run_agent_type', 'agent_type', 'agent_engine'),
        Index('idx_step_run_status', 'status'),
        Index('idx_step_run_assigned', 'assigned_to', postgresql_using='gin'),
    )
    
    def __repr__(self):
        return f"<StepRun {self.step_id} ({self.status})>"