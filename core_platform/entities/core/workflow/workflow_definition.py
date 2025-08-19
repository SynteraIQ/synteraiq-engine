"""
WorkflowDefinition Entity - MVP Version

Simplified workflow definition for MVP with only essential fields.
"""

from datetime import datetime
from sqlalchemy import (
    Column, String, Text, Boolean, ForeignKey,
    Index, UniqueConstraint
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID, JSONB
from sqlalchemy.orm import relationship

from core_platform.entities.core.base import BaseEntity
from core_platform.entities.core.mixins import TenantScopedMixin, WorkspaceScopedMixin


class WorkflowDefinition(BaseEntity, TenantScopedMixin, WorkspaceScopedMixin):
    """
    Simplified WorkflowDefinition for MVP.
    
    Contains only essential fields:
    - Core identity (id, name, version)
    - Multi-tenancy (account_id, workspace_id)
    - Workflow definition (single JSON field)
    - Lifecycle management (status)
    - Basic audit (created_at, created_by, etc.)
    """
    __tablename__ = "workflow_definitions"
    
    # ========== Core Identity ==========
    name = Column(
        String(255), 
        nullable=False,
        comment="Workflow name (e.g., 'CapEx Approval')"
    )
    
    description = Column(
        Text, 
        nullable=True,
        comment="Brief description"
    )
    
    # ========== Workflow Configuration ==========
    trigger = Column(
        String(50),
        nullable=False,
        comment="Trigger type for workflow"
    )
    
    steps = Column(
        JSONB, 
        nullable=False,
        comment="Workflow steps configuration"
    )
    
    # ========== Status Management ==========
    status = Column(
        String(20), 
        nullable=False, 
        default="DRAFT",
        comment="Lifecycle status: DRAFT, PUBLISHED, ARCHIVED"
    )
    
    is_active = Column(
        Boolean,
        nullable=False,
        default=True,
        comment="Whether workflow is active"
    )
    
    # ========== Optional Metadata ==========
    category = Column(
        String(50), 
        nullable=True,
        comment="Category (e.g., 'finance', 'hr')"
    )
    
    # ========== Relationships ==========
    runs = relationship(
        "WorkflowRun",
        back_populates="definition_ref",
        foreign_keys="WorkflowRun.workflow_definition_id"
    )
    
    # ========== Constraints & Indexes ==========
    __table_args__ = (
        Index('ix_workflow_definitions_account_workspace', 'account_id', 'workspace_id'),
        Index('ix_workflow_definitions_trigger', 'trigger'),
        Index('ix_workflow_definitions_status', 'status'),
    )
    
    def __repr__(self):
        return f"<WorkflowDefinition {self.name} ({self.status})>"
    
    def to_dict(self):
        """Convert to dictionary for API responses."""
        return {
            "id": str(self.id),
            "name": self.name,
            "description": self.description,
            "trigger": self.trigger,
            "steps": self.steps,
            "status": self.status,
            "is_active": self.is_active,
            "category": self.category,
            "account_id": str(self.account_id),
            "workspace_id": str(self.workspace_id),
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None
        }