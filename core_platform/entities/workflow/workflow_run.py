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
        default="running",
        comment="Current status: running, completed, failed, cancelled, paused"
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
    workflow_metadata = Column(
        'metadata',
        JSON,
        nullable=False,
        default=dict,
        comment="Workflow execution metadata, context, input/output data"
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
    
    # ========== Properties ==========
    @property
    def duration_seconds(self) -> Optional[float]:
        """Calculate workflow duration in seconds"""
        if self.started_at and self.completed_at:
            return (self.completed_at - self.started_at).total_seconds()
        return None
    
    @property
    def context(self) -> dict:
        """Get context from metadata"""
        if isinstance(self.workflow_metadata, dict):
            return self.workflow_metadata.get('context', {})
        return {}
    
    @property
    def input_data(self) -> dict:
        """Get input data from metadata"""
        if isinstance(self.workflow_metadata, dict):
            return self.workflow_metadata.get('input', {})
        return {}
    
    @property
    def output_data(self) -> dict:
        """Get output data from metadata"""
        if isinstance(self.workflow_metadata, dict):
            return self.workflow_metadata.get('output', {})
        return {}
    
    @property
    def is_active(self) -> bool:
        """Check if workflow is currently active"""
        return self.status in [RunStatus.RUNNING.value, RunStatus.PENDING.value]
    
    @property
    def is_complete(self) -> bool:
        """Check if workflow has completed (success or failure)"""
        return self.status in [RunStatus.COMPLETED.value, RunStatus.FAILED.value, RunStatus.CANCELLED.value]
    
    @property
    def can_resume(self) -> bool:
        """Check if workflow can be resumed"""
        return self.status in [RunStatus.SUSPENDED.value, RunStatus.FAILED.value]
    
    def __repr__(self):
        return f"<WorkflowRun(id={self.id}, entity={self.entity_type}:{self.entity_id}, status={self.status})>"