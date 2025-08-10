"""
Workflow Template Entity

Defines reusable workflow patterns that can be instantiated into specific workflow definitions.
Templates are the 'blueprint' from which actual workflows are created.
"""

from datetime import datetime
from sqlalchemy import (
    Column, String, Text, Boolean, DateTime, ForeignKey,
    Index, UniqueConstraint, Integer
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID, JSONB
from sqlalchemy.orm import relationship

from core_platform.entities.core.base import BaseEntity
from core_platform.entities.core.mixins import VersionedEntityMixin


class WorkflowTemplate(BaseEntity, VersionedEntityMixin):
    """
    Reusable workflow template that defines the pattern.
    
    Key Concepts:
    - Templates are organization-wide patterns
    - Can be instantiated into multiple definitions with different configurations
    - Support rule-based customization
    - Immutable once published
    
    Template Schema Structure:
    {
        "version": "1.0",
        "base_steps": [
            {
                "id": "step-1",
                "name": "Initial Review",
                "type": "approval",
                "agent": "human",
                "config": {
                    "assignee": {"role": "manager"},
                    "timeout_hours": 48
                }
            }
        ],
        "conditional_steps": [
            {
                "condition": {"field": "amount", "operator": ">", "value": 50000},
                "steps": [...]
            }
        ],
        "parallel_groups": [...],
        "customizable": true,
        "rule_based": true
    }
    """
    __tablename__ = "workflow_templates"
    __version_unique_with__ = ['slug']  # Slug identifies the template across versions
    
    # ========== Multi-tenancy ==========
    account_id = Column(
        PGUUID(as_uuid=True), 
        nullable=False, 
        index=True,
        comment="Account that owns this template"
    )
    
    # ========== Identity ==========
    slug = Column(
        String(255), 
        nullable=False, 
        index=True,
        comment="URL-safe identifier, e.g., 'capex-approval-template'"
    )
    
    name = Column(
        String(255), 
        nullable=False,
        comment="Human-readable name, e.g., 'CapEx Approval Workflow'"
    )
    
    description = Column(
        Text, 
        nullable=True,
        comment="Detailed description of the workflow template"
    )
    
    # ========== Classification ==========
    domain = Column(
        String(50), 
        nullable=False, 
        index=True,
        comment="Business domain: finance, hr, engineering, procurement, etc."
    )
    
    category = Column(
        String(50), 
        nullable=True, 
        index=True,
        comment="Category within domain: approval, processing, integration, etc."
    )
    
    # ========== Template Structure ==========
    template_schema = Column(
        JSONB, 
        nullable=False,
        comment="The workflow pattern definition with steps and rules"
    )
    
    default_config = Column(
        JSONB, 
        nullable=False, 
        default={},
        comment="Default configuration values for the template"
    )
    
    # ========== Customization Rules ==========
    customizable_fields = Column(
        JSONB, 
        nullable=False, 
        default=[],
        comment="List of fields that can be overridden when creating definitions"
    )
    
    required_context = Column(
        JSONB, 
        nullable=False, 
        default={},
        comment="Required context fields and their types for execution"
    )
    
    # ========== Rule Integration ==========
    supports_rules = Column(
        Boolean, 
        default=True, 
        nullable=False,
        comment="Whether this template supports rule-based customization"
    )
    
    rule_evaluation_order = Column(
        String(20), 
        default="priority", 
        nullable=False,
        comment="How to evaluate rules: priority, sequential, parallel"
    )
    
    # ========== Approval Matrix ==========
    approval_matrix = Column(
        JSONB, 
        nullable=True,
        comment="Optional approval matrix configuration for approval workflows"
    )
    
    # ========== SLA Configuration ==========
    default_sla_hours = Column(
        Integer, 
        nullable=True,
        comment="Default SLA in hours for workflow completion"
    )
    
    escalation_config = Column(
        JSONB, 
        nullable=True,
        comment="Escalation rules and paths"
    )
    
    # ========== Status ==========
    is_active = Column(
        Boolean, 
        default=True, 
        nullable=False,
        comment="Whether this template is available for use"
    )
    
    is_system = Column(
        Boolean, 
        default=False, 
        nullable=False,
        comment="System-provided template that cannot be modified"
    )
    
    is_published = Column(
        Boolean, 
        default=False, 
        nullable=False,
        comment="Whether this template is published and immutable"
    )
    
    # ========== Versioning ==========
    version = Column(
        String(20), 
        default="1.0.0", 
        nullable=False,
        comment="Template version"
    )
    
    parent_template_id = Column(
        PGUUID(as_uuid=True), 
        ForeignKey("workflow_templates.id"),
        nullable=True,
        comment="Parent template if this is a version"
    )
    
    # ========== Integration ==========
    integration_points = Column(
        JSONB, 
        nullable=True,
        comment="External system integration points"
    )
    
    webhook_config = Column(
        JSONB, 
        nullable=True,
        comment="Webhook configuration for notifications"
    )
    
    # ========== Metadata ==========
    tags = Column(
        JSONB, 
        default=[], 
        nullable=False,
        comment="Tags for categorization and search"
    )
    
    meta_data = Column("metadata",
        JSONB, 
        default={}, 
        nullable=False,
        comment="Additional metadata"
    )
    
    # ========== Audit ==========
    created_by = Column(
        PGUUID(as_uuid=True), 
        nullable=False,
        comment="User who created this template"
    )
    
    published_at = Column(
        DateTime, 
        nullable=True,
        comment="When the template was published"
    )
    
    published_by = Column(
        PGUUID(as_uuid=True), 
        nullable=True,
        comment="User who published this template"
    )
    
    # ========== Relationships ==========
    definitions = relationship(
        "WorkflowDefinition",
        back_populates="template",
        foreign_keys="WorkflowDefinition.template_id",
        cascade="all, delete-orphan"
    )
    
    parent_template = relationship(
        "WorkflowTemplate",
        remote_side="WorkflowTemplate.id",
        backref="child_versions"
    )
    
    # ========== Constraints ==========
    __table_args__ = (
        UniqueConstraint('account_id', 'slug', 'version', name='uq_workflow_template_slug_version'),
        Index('idx_template_domain', 'domain', 'category'),
        Index('idx_template_active', 'is_active'),
        Index('idx_template_published', 'is_published'),
        Index('idx_template_tags', 'tags', postgresql_using='gin'),
    )
    
    def __repr__(self):
        return f"<WorkflowTemplate {self.slug}:{self.version} ({self.domain})>"
    
    def to_dict(self):
        """Convert to dictionary for API responses."""
        return {
            "id": str(self.id),
            "slug": self.slug,
            "name": self.name,
            "description": self.description,
            "domain": self.domain,
            "category": self.category,
            "version": self.version,
            "is_active": self.is_active,
            "is_published": self.is_published,
            "supports_rules": self.supports_rules,
            "template_schema": self.template_schema,
            "default_config": self.default_config,
            "tags": self.tags,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "published_at": self.published_at.isoformat() if self.published_at else None
        }