"""
Workflow Instance Entity

Represents a running instance of a workflow definition.
Tracks the current state and progress of a workflow execution.
"""

from datetime import datetime
from typing import Dict, Any, Optional
from enum import Enum
from sqlalchemy import (
    Column, String, Text, ForeignKey, 
    DateTime, Integer, JSON, Index, CheckConstraint
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins import WorkspaceEntityMixin


class RunStatus(str, Enum):
    """Workflow run status values"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    SUSPENDED = "suspended"


class WorkflowRun(BaseEntity, WorkspaceEntityMixin):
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
    )
    
    # ========== Workflow Reference ==========
    workflow_definition_id = Column(
        UUID(as_uuid=True),
        ForeignKey('workflow_definitions.id', ondelete='RESTRICT'),
        nullable=False,
        comment="The workflow definition being executed"
    )
    
    workflow_version = Column(
        String(20),
        nullable=False,
        comment="Version of the workflow definition at start time"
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
    
    entity_data = Column(
        JSON,
        nullable=False,
        default=dict,
        comment="Snapshot of entity data at workflow start"
    )
    
    # ========== Execution State ==========
    status = Column(
        String(50),
        nullable=False,
        default="pending",
        comment="Current status: pending, running, completed, failed, cancelled, suspended"
    )
    
    current_step = Column(
        Integer,
        nullable=False,
        default=0,
        comment="Current step number in the workflow (0-based)"
    )
    
    total_steps = Column(
        Integer,
        nullable=False,
        comment="Total number of steps in this workflow"
    )
    
    current_step_name = Column(
        String(255),
        nullable=True,
        comment="Name of the current step for display"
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
    
    suspended_at = Column(
        DateTime,
        nullable=True,
        comment="When the workflow was suspended (if applicable)"
    )
    
    # ========== Execution Context ==========
    context = Column(
        JSON,
        nullable=False,
        default=dict,
        comment="Workflow execution context and variables"
    )
    
    input_data = Column(
        JSON,
        nullable=False,
        default=dict,
        comment="Initial input data for the workflow"
    )
    
    output_data = Column(
        JSON,
        nullable=True,
        comment="Final output data from the workflow"
    )
    
    # ========== Error Handling ==========
    error_message = Column(
        Text,
        nullable=True,
        comment="Error message if workflow failed"
    )
    
    error_step = Column(
        String(255),
        nullable=True,
        comment="Step where the error occurred"
    )
    
    retry_count = Column(
        Integer,
        nullable=False,
        default=0,
        comment="Number of retry attempts"
    )
    
    max_retries = Column(
        Integer,
        nullable=False,
        default=3,
        comment="Maximum retry attempts allowed"
    )
    
    # ========== User Tracking ==========
    initiated_by = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'),
        nullable=True,
        comment="User who initiated the workflow"
    )
    
    cancelled_by = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'),
        nullable=True,
        comment="User who cancelled the workflow"
    )
    
    # ========== External Integration ==========
    external_id = Column(
        String(255),
        nullable=True,
        comment="External workflow engine ID (e.g., Temporal, Airflow)"
    )
    
    external_status = Column(
        String(100),
        nullable=True,
        comment="Status from external workflow engine"
    )
    
    # ========== Relationships ==========
    workflow_definition = relationship(
        "WorkflowDefinition",
        backref="runs"
    )
    
    initiator = relationship(
        "User",
        foreign_keys=[initiated_by]
    )
    
    canceller = relationship(
        "User",
        foreign_keys=[cancelled_by]
    )
    
    # ========== Properties ==========
    @property
    def duration_seconds(self) -> Optional[float]:
        """Calculate workflow duration in seconds"""
        if self.started_at and self.completed_at:
            return (self.completed_at - self.started_at).total_seconds()
        return None
    
    @property
    def progress_percentage(self) -> float:
        """Calculate progress as percentage"""
        if self.total_steps > 0:
            return (self.current_step / self.total_steps) * 100
        return 0.0
    
    @property
    def is_active(self) -> bool:
        """Check if workflow is currently active"""
        return self.status in ['running', 'pending']
    
    @property
    def is_complete(self) -> bool:
        """Check if workflow has completed (success or failure)"""
        return self.status in ['completed', 'failed', 'cancelled']
    
    @property
    def can_retry(self) -> bool:
        """Check if workflow can be retried"""
        return (
            self.status == 'failed' and 
            self.retry_count < self.max_retries
        )
    
    def __repr__(self):
        return f"<WorkflowRun(id={self.id}, entity={self.entity_type}:{self.entity_id}, status={self.status})>"