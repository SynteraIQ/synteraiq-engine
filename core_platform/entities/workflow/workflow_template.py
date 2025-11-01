"""
⚠️ DEPRECATED: Workflow Template Entity

THIS ENTITY IS DEPRECATED AND SHOULD NOT BE USED IN NEW CODE.
Workflow templates are not supported - create workflows directly via WorkflowDefinitionService.

Kept for database migration history and backward compatibility only.
The workflow_templates table still exists in the database but is no longer
actively used by the application.
"""

from typing import Optional, Dict, Any
from datetime import datetime
from uuid import UUID
from sqlalchemy import Column, String, Text, Boolean, JSON, ForeignKey, DateTime, Integer
from sqlalchemy.dialects.postgresql import UUID as PostgresUUID
from sqlalchemy.orm import relationship

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins.audit import VersionedBusinessEntityMixin


class WorkflowTemplate(BaseEntity, VersionedBusinessEntityMixin):
    """
    Workflow template entity.

    Templates are versioned, reusable workflow blueprints that define:
    - The workflow structure (activities, decisions, branches)
    - Required inputs and outputs
    - Default configurations
    - Approval matrices and rules

    Templates can be:
    - Published (available for use)
    - Versioned (1.0.0, 1.1.0, etc.)
    - Categorized (finance/capex, finance/opex, etc.)
    - Reused across multiple workflow definitions
    """

    __tablename__ = 'workflow_templates'

    # Version tracking configuration
    __version_unique_with__ = ['slug', 'account_id']  # Each account can have versions of same template

    # Identity and ownership
    account_id = Column(
        PostgresUUID(as_uuid=True),
        ForeignKey('accounts.id'),
        nullable=False,
        comment='Account that owns this template'
    )

    # Playbook association (optional - templates can be playbook-specific or global)
    playbook_id = Column(
        PostgresUUID(as_uuid=True),
        ForeignKey('playbooks.id', ondelete='SET NULL'),
        nullable=True,
        index=True,
        comment='Optional playbook - None means reusable across all playbooks'
    )

    # Template identification
    slug = Column(
        String(100),
        nullable=False,
        index=True,
        comment='URL-friendly identifier (e.g., wf-capex-budgeted)'
    )

    name = Column(
        String(255),
        nullable=False,
        comment='Template name (e.g., WF_CAPEX_BUDGETED)'
    )

    description = Column(
        Text,
        nullable=True,
        comment='Detailed description of template purpose and usage'
    )

    # Categorization
    domain = Column(
        String(50),
        nullable=False,
        default='general',
        comment='Business domain (finance, hr, operations, etc.)'
    )

    category = Column(
        String(100),
        nullable=True,
        comment='Specific category within domain (capex, budget, etc.)'
    )

    # Template schema
    template_schema = Column(
        JSON,
        nullable=False,
        comment='Complete template definition including workflow structure'
    )

    # Configuration
    default_config = Column(
        JSON,
        nullable=True,
        default=dict,
        comment='Default configuration values for this template'
    )

    # Metadata
    tags = Column(
        JSON,
        nullable=True,
        default=list,
        comment='Tags for search and filtering'
    )

    # Publishing and activation
    is_published = Column(
        Boolean,
        nullable=False,
        default=False,
        comment='Whether template is published for use'
    )

    published_at = Column(
        DateTime(timezone=True),
        nullable=True,
        comment='When template was published'
    )

    published_by = Column(
        PostgresUUID(as_uuid=True),
        ForeignKey('users.id'),
        nullable=True,
        comment='User who published the template'
    )

    # Deprecation support
    is_deprecated = Column(
        Boolean,
        nullable=False,
        default=False,
        comment='Whether template is deprecated'
    )

    deprecated_at = Column(
        DateTime(timezone=True),
        nullable=True,
        comment='When template was deprecated'
    )

    replacement_template_id = Column(
        PostgresUUID(as_uuid=True),
        ForeignKey('workflow_templates.id'),
        nullable=True,
        comment='ID of template that replaces this one if deprecated'
    )

    # Statistics
    usage_count = Column(
        Integer,
        nullable=False,
        default=0,
        comment='Number of workflow definitions created from this template'
    )

    last_used_at = Column(
        DateTime(timezone=True),
        nullable=True,
        comment='Last time a definition was created from this template'
    )

    # Relationships
    definitions = relationship(
        'WorkflowDefinition',
        back_populates='template',
        foreign_keys='WorkflowDefinition.template_id',
        cascade='all, delete-orphan'
    )

    replacement_template = relationship(
        'WorkflowTemplate',
        remote_side='WorkflowTemplate.id',
        foreign_keys=[replacement_template_id]
    )

    def __repr__(self) -> Any:
        return f"<WorkflowTemplate(name={self.name}, version={self.version}, published={self.is_published})>"

    def publish(self, user_id: UUID):
        """Publish the template for use."""
        self.is_published = True
        self.published_at = datetime.utcnow()
        self.published_by = user_id

    def deprecate(self, replacement_id: Optional[UUID] = None):
        """Deprecate the template."""
        self.is_deprecated = True
        self.deprecated_at = datetime.utcnow()
        if replacement_id:
            self.replacement_template_id = replacement_id

    def increment_usage(self) -> None:
        """Track template usage."""
        self.usage_count += 1
        self.last_used_at = datetime.utcnow()

    def get_approval_matrix(self) -> Optional[list]:
        """Extract approval matrix from template schema."""
        if not self.template_schema:
            return None

        # Handle different template structures
        workflow = self.template_schema.get('workflow', {})
        for activity in workflow.get('activities', []):
            if activity.get('type') == 'dynamic_sequence':
                return activity.get('matrix', [])

        return self.template_schema.get('approval_matrix', [])

    def get_cross_utilization_config(self) -> Optional[dict]:
        """Extract cross-utilization configuration if present."""
        if not self.template_schema:
            return None

        workflow = self.template_schema.get('workflow', {})
        for activity in workflow.get('activities', []):
            if activity.get('id') == 'trigger_cross_util':
                return activity

        return None

    def is_compatible_with_amount(self, amount: float) -> bool:
        """Check if template can handle the given amount."""
        matrix = self.get_approval_matrix()
        if not matrix:
            return True  # No restrictions

        # Check if amount falls within any defined range
        for level in matrix:
            range_vals = level.get('range', [])
            if len(range_vals) >= 2:
                min_val = range_vals[0]
                max_val = range_vals[1]

                if min_val is not None and amount < min_val:
                    continue
                if max_val is not None and amount > max_val:
                    continue

                return True  # Found matching range

        return False  # No matching range found
