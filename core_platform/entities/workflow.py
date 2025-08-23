"""
Workflow Entities

Workflow definition and execution entities for business process automation.
"""

import enum
from typing import Dict, Any
from sqlalchemy import (
    Column, String, Text, ForeignKey, 
    Boolean, Integer, JSON, Index, UniqueConstraint
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins import WorkspaceEntityMixin


class WorkflowStatus(str, enum.Enum):
    """Workflow execution status"""
    DRAFT = "draft"
    ACTIVE = "active"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    SUSPENDED = "suspended"


class WorkflowDefinition(BaseEntity, WorkspaceEntityMixin):
    """
    Workflow Definition Entity
    
    Defines a reusable workflow template that can be instantiated for execution.
    Contains the workflow structure, steps, conditions, and rules.
    """
    
    __tablename__ = "workflow_definitions"
    __table_args__ = (
        UniqueConstraint("workspace_id", "name", "version", name="uq_workflow_def_workspace_name_version"),
        Index("ix_workflow_def_workspace", "workspace_id"),
        Index("ix_workflow_def_status", "status"),
        Index("ix_workflow_def_type", "workflow_type"),
    )
    
    # Identification
    name = Column(
        String(255),
        nullable=False,
        comment="Workflow definition name"
    )
    
    description = Column(
        Text,
        nullable=True,
        comment="Detailed description of the workflow"
    )
    
    version = Column(
        String(20),
        nullable=False,
        default="1.0.0",
        comment="Semantic version of the workflow definition"
    )
    
    # Workflow Type and Category
    workflow_type = Column(
        String(100),
        nullable=False,
        comment="Type of workflow (e.g., 'capex_approval', 'purchase_order')"
    )
    
    category = Column(
        String(100),
        nullable=True,
        comment="Category for grouping workflows"
    )
    
    # Status
    status = Column(
        String(50),
        nullable=False,
        default=WorkflowStatus.DRAFT.value,
        comment="Current status of the workflow definition"
    )
    
    is_template = Column(
        Boolean,
        nullable=False,
        default=False,
        comment="Whether this is a template for creating other workflows"
    )
    
    # Workflow Structure
    steps = Column(
        JSON,
        nullable=False,
        default=list,
        comment="Ordered list of workflow steps"
    )
    
    transitions = Column(
        JSON,
        nullable=False,
        default=dict,
        comment="State transitions and conditions"
    )
    
    rules = Column(
        JSON,
        nullable=False,
        default=dict,
        comment="Business rules and validation logic"
    )
    
    # Configuration
    config = Column(
        JSON,
        nullable=False,
        default=dict,
        comment="Workflow configuration and parameters"
    )
    
    # Approval Configuration
    approval_levels = Column(
        Integer,
        nullable=True,
        comment="Number of approval levels required"
    )
    
    approval_matrix = Column(
        JSON,
        nullable=True,
        comment="Approval matrix defining approvers and conditions"
    )
    
    # Notification Settings
    notifications = Column(
        JSON,
        nullable=False,
        default=dict,
        comment="Notification configuration for workflow events"
    )
    
    # SLA Configuration
    sla_hours = Column(
        Integer,
        nullable=True,
        comment="SLA in hours for workflow completion"
    )
    
    escalation_rules = Column(
        JSON,
        nullable=True,
        comment="Escalation rules for SLA breaches"
    )
    
    # Metadata
    tags = Column(
        JSON,
        nullable=True,
        comment="Tags for categorization and search"
    )
    
    # Usage Tracking
    usage_count = Column(
        Integer,
        nullable=False,
        default=0,
        comment="Number of times this workflow has been instantiated"
    )
    
    # Parent Template (if derived from another workflow)
    parent_id = Column(
        UUID(as_uuid=True),
        ForeignKey('workflow_definitions.id', ondelete='SET NULL'),
        nullable=True,
        comment="Parent workflow definition if derived"
    )
    
    # Relationships
    parent = relationship(
        "WorkflowDefinition",
        remote_side="WorkflowDefinition.id",
        backref="children"
    )
    
    @property
    def is_active(self) -> bool:
        """Check if workflow definition is active and can be instantiated"""
        return self.status == WorkflowStatus.ACTIVE.value
    
    @property
    def step_count(self) -> int:
        """Get the number of steps in the workflow"""
        return len(self.steps) if self.steps else 0
    
    def get_step(self, step_id: str) -> Dict[str, Any]:
        """Get a specific step by ID"""
        if self.steps:
            for step in self.steps:
                if step.get('id') == step_id:
                    return step
        return None
    
    def validate_structure(self) -> bool:
        """Validate workflow structure integrity"""
        if not self.steps:
            return False
        
        # Check that all transitions reference valid steps
        if self.transitions:
            step_ids = {step.get('id') for step in self.steps}
            for transition in self.transitions.values():
                if transition.get('from') not in step_ids or transition.get('to') not in step_ids:
                    return False
        
        return True
    
    def __repr__(self):
        return f"<WorkflowDefinition(name={self.name}, version={self.version}, type={self.workflow_type})>"