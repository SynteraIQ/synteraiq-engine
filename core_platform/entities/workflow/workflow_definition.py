"""
Workflow Entities

Workflow definition and execution entities for business process automation.
"""

import enum
from typing import Dict, Any, List, Optional
from sqlalchemy import (
    Column, String, Text, ForeignKey,
    Boolean, JSON, Index, UniqueConstraint, text
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship, declared_attr

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins import WorkspaceEntityMixin
from core_platform.entities.mixins.audit import VersionedEntityMixin


# WorkflowStatus enum removed - using is_active boolean instead


class WorkflowDefinition(BaseEntity, WorkspaceEntityMixin, VersionedEntityMixin):
    """
    Workflow Definition Entity

    Defines a reusable workflow template that can be instantiated for execution.
    Contains the workflow structure, steps, conditions, and rules.
    """

    @declared_attr.directive
    def __tablename__(cls) -> str:  # noqa: N805
        return "workflow_definitions"
    __version_unique_with__ = ['name', 'workspace_id']  # Each workspace can have versions of same workflow
    __table_args__ = (
        UniqueConstraint("workspace_id", "name", name="uq_workflow_definitions_workspace_name"),
        Index("ix_workflow_def_workspace", "workspace_id"),
        Index("ix_workflow_def_active", "workspace_id", "is_active"),
        Index("ix_workflow_def_type", "workflow_type"),
        Index("ix_workflow_def_flavor", "workflow_flavor"),
        # NEW: Index for domain filtering (Step 1.1)
        Index("idx_workflow_definitions_domain_entity", "domain", "entity_type", postgresql_where=text("deleted_at IS NULL")),
    )

    # Link to template
    template_id = Column(
        UUID(as_uuid=True),
        ForeignKey('workflow_templates.id'),
        nullable=True,
        comment='Template this definition was created from'
    )

    # Playbook association (optional - workflows can be playbook-specific or global)
    playbook_id = Column(
        UUID(as_uuid=True),
        ForeignKey('playbooks.id', ondelete='SET NULL'),
        nullable=True,
        index=True,
        comment='Optional playbook - None means reusable across all playbooks'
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

    # Workflow Type and Category
    workflow_type = Column(
        String(100),
        nullable=False,
        comment="Type of workflow (e.g., 'capex_approval', 'purchase_order')"
    )

    # Domain Classification
    domain = Column(
        String(100),
        nullable=True,
        comment="Business domain: finance, hr, procurement, legal, operations, etc."
    )

    # Entity Type
    entity_type = Column(
        String(100),
        nullable=False,
        default='capex_proposal',
        comment="Type of entity this workflow operates on (e.g., capex_proposal, job_application, purchase_order)"
    )

    # Entity Schema
    entity_schema = Column(
        JSON,
        nullable=False,
        default=dict,
        comment="JSON Schema for validating entities before workflow execution"
    )

    # Workflow Flavor (how it was created)
    workflow_flavor = Column(
        String(50),
        nullable=True,
        default='code',
        comment="How workflow was created: 'visual' (React Flow), 'code' (programmatic), 'template' (from template)"
    )

    # Status
    is_active = Column(
        Boolean,
        nullable=False,
        default=True,
        comment="Whether this workflow is active and can be instantiated"
    )

    # Workflow Structure - stored in 'definition' column
    definition = Column(
        JSON,
        nullable=False,
        default=dict,
        comment="Complete workflow definition including steps, transitions, and rules"
    )

    # UI Definition (React Flow JSON) - for visual workflows only
    ui_definition = Column(
        JSON,
        nullable=True,
        comment="React Flow JSON for visual workflow builder (nodes, edges, viewport)"
    )

    # Configuration - stored in 'settings' column
    settings = Column(
        JSON,
        nullable=False,
        default=dict,
        comment="Workflow configuration and parameters"
    )

    # No tags or parent_id fields in the database migration

    @property
    def is_enabled(self):
        """Check if workflow definition is enabled"""
        return bool(self.is_active)

    @property
    def is_visual_workflow(self):
        """Check if this is a visual workflow created from React Flow"""
        return self.workflow_flavor == 'visual'

    @property
    def has_ui_definition(self) -> bool:
        """Check if workflow has UI definition (React Flow JSON)"""
        return self.ui_definition is not None and isinstance(self.ui_definition, dict)

    @property
    def steps(self) -> List[Any]:
        """Get workflow steps from definition"""
        if isinstance(self.definition, dict):
            return self.definition.get('steps', [])
        return []

    @property
    def transitions(self) -> Dict[str, Any]:
        """Get workflow transitions from definition"""
        if isinstance(self.definition, dict):
            return self.definition.get('transitions', {})
        return {}

    @property
    def rules(self) -> Dict[str, Any]:
        """Get workflow rules from definition"""
        if isinstance(self.definition, dict):
            return self.definition.get('rules', {})
        return {}


    @property
    def step_count(self) -> int:
        """Get the number of steps in the workflow"""
        return len(self.steps)

    def get_step(self, step_id: str) -> Optional[Dict[str, Any]]:
        """Get a specific step by ID"""
        if self.steps:
            for step in self.steps:
                if step.get('id') == step_id:
                    return step
        return None

    # Relationships
    template = relationship(
        'WorkflowTemplate',
        back_populates='definitions',
        foreign_keys=[template_id]
    )

    def validate_structure(self) -> bool:
        """Validate workflow structure integrity"""
        if not self.steps:
            return False

        # Check that all transitions reference valid steps
        if self.transitions:
            step_ids = {step.get('id') for step in self.steps if step.get('id')}
            for transition in self.transitions.values():
                from_step = transition.get('from')
                to_step = transition.get('to')
                if from_step and from_step not in step_ids:
                    return False
                if to_step and to_step not in step_ids:
                    return False

        return True


    def __repr__(self) -> Any:
        return f"<WorkflowDefinition(name={self.name}, type={self.workflow_type})>"
