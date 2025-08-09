"""
Workflow Definition Entity

Specific instance of a workflow template with concrete configuration.
This is what actually gets executed in workflow runs.
"""

from datetime import datetime
from sqlalchemy import (
    Column, String, Text, DateTime, ForeignKey, Integer,
    Index, UniqueConstraint, CheckConstraint
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID, JSONB
from sqlalchemy.orm import relationship, validates
import re

from core_platform.entities.core.base import BaseEntity
from core_platform.entities.core.mixins import AuditMixin, TenantScopedMixin


class WorkflowDefinition(BaseEntity, TenantScopedMixin, AuditMixin):
    """
    Specific instance/version of a workflow template.
    
    Key Principles:
    - Created from a WorkflowTemplate
    - Contains specific configuration and version
    - Immutable (each version is a new record, never updated)
    - What actually gets executed in WorkflowRuns
    
    Relationship:
    - Template: "CapEx Approval Template" (the pattern)
    - Definition: "CapEx Approval v1.0.0 for Finance Dept" (specific instance)
    
    Schema JSON Structure:
    {
        "version": "1.0",
        "step_groups": [
            {
                "id": "initial-review",
                "name": "Initial Review",
                "execution_type": "sequential",
                "steps": [...]
            }
        ],
        "transitions": [...],
        "variables": {...},
        "outputs": {...}
    }
    """
    __tablename__ = "workflow_definitions"
    
    # ========== Multi-tenancy ==========
    account_id = Column(
        PGUUID(as_uuid=True), 
        nullable=False, 
        index=True,
        comment="Account that owns this definition"
    )
    
    workspace_id = Column(
        PGUUID(as_uuid=True), 
        nullable=True, 
        index=True,
        comment="Optional workspace scope"
    )
    
    # ========== Template Reference ==========
    template_id = Column(
        PGUUID(as_uuid=True), 
        ForeignKey("workflow_templates.id"), 
        nullable=False, 
        index=True,
        comment="Source template this was created from"
    )
    
    # ========== Identity ==========
    slug = Column(
        String(255), 
        nullable=False, 
        index=True,
        comment="Unique identifier, e.g., 'capex-approval-finance-v1'"
    )
    
    version = Column(
        String(50), 
        nullable=False,
        comment="Semantic version: 1.0.0"
    )
    
    name = Column(
        String(255), 
        nullable=False,
        comment="Human-readable name"
    )
    
    description = Column(
        Text, 
        nullable=True,
        comment="Description of this specific definition"
    )
    
    # ========== Classification ==========
    domain = Column(
        String(50), 
        nullable=False, 
        index=True,
        comment="Inherited from template"
    )
    
    category = Column(
        String(50), 
        nullable=True, 
        index=True,
        comment="Inherited from template"
    )
    
    purpose = Column(
        Text, 
        nullable=True,
        comment="Specific purpose of this definition"
    )
    
    # ========== Schema ==========
    schema_json = Column(
        JSONB, 
        nullable=False,
        comment="The complete workflow structure"
    )
    
    context_schema = Column(
        JSONB, 
        nullable=True,
        comment="Expected context/input schema"
    )
    
    output_schema = Column(
        JSONB, 
        nullable=True,
        comment="Expected output schema"
    )
    
    # ========== Agents Configuration ==========
    agents = Column(
        JSONB, 
        nullable=False, 
        default={},
        comment="Agent configurations for this workflow"
    )
    
    # ========== Configuration ==========
    config = Column(
        JSONB, 
        nullable=False, 
        default={},
        comment="Specific configuration overrides"
    )
    
    ui_config = Column(
        JSONB, 
        nullable=False, 
        default={},
        comment="UI rendering configuration"
    )
    
    # ========== Rules Applied ==========
    rules_applied = Column(
        JSONB, 
        nullable=True,
        comment="Rules that were applied to generate this definition"
    )
    
    rule_evaluation_results = Column(
        JSONB, 
        nullable=True,
        comment="Results of rule evaluation"
    )
    
    # ========== Performance ==========
    sla_hours = Column(
        Integer, 
        nullable=True,
        comment="SLA for completion in hours"
    )
    
    cost_estimate = Column(
        JSONB, 
        nullable=True,
        comment="Estimated cost breakdown"
    )
    
    # ========== Status ==========
    status = Column(
        String(20), 
        nullable=False, 
        default="draft",
        comment="draft, published, archived, deprecated"
    )
    
    # ========== Lineage ==========
    parent_version_id = Column(
        PGUUID(as_uuid=True), 
        ForeignKey("workflow_definitions.id"),
        nullable=True,
        comment="Previous version of this definition"
    )
    
    # ========== Metadata ==========
    metadata = Column(
        JSONB, 
        nullable=False, 
        default={},
        comment="Additional metadata"
    )
    
    tags = Column(
        JSONB, 
        nullable=False, 
        default=[],
        comment="Tags for categorization"
    )
    
    # ========== Audit ==========
    created_by = Column(
        PGUUID(as_uuid=True), 
        nullable=False,
        comment="User who created this definition"
    )
    
    published_at = Column(
        DateTime, 
        nullable=True,
        comment="When this was published"
    )
    
    published_by = Column(
        PGUUID(as_uuid=True), 
        nullable=True,
        comment="User who published"
    )
    
    archived_at = Column(
        DateTime, 
        nullable=True,
        comment="When this was archived"
    )
    
    archived_by = Column(
        PGUUID(as_uuid=True), 
        nullable=True,
        comment="User who archived"
    )
    
    # ========== Relationships ==========
    template = relationship(
        "WorkflowTemplate",
        back_populates="definitions"
    )
    
    parent_version = relationship(
        "WorkflowDefinition",
        remote_side="WorkflowDefinition.id",
        backref="child_versions"
    )
    
    runs = relationship(
        "WorkflowRun",
        back_populates="definition",
        foreign_keys="WorkflowRun.definition_id"
    )
    
    # ========== Constraints & Indexes ==========
    __table_args__ = (
        UniqueConstraint('account_id', 'slug', 'version', name='uq_workflow_def_slug_version'),
        Index('idx_workflow_def_domain_category', 'domain', 'category'),
        Index('idx_workflow_def_account_status', 'account_id', 'status'),
        Index('idx_workflow_def_template', 'template_id'),
        Index('idx_workflow_def_agents', 'agents', postgresql_using='gin'),
        Index('idx_workflow_def_metadata', 'metadata', postgresql_using='gin'),
        CheckConstraint(
            "version ~ '^[0-9]+\.[0-9]+\.[0-9]+(-[a-zA-Z0-9]+)?$'",
            name='check_version_format'
        ),
    )
    
    # ========== Validation ==========
    @validates('schema_json')
    def validate_immutable_schema(self, key, value):
        """Once set, schema cannot be changed (immutability)."""
        if hasattr(self, '_schema_json') and self._schema_json is not None:
            raise ValueError("Cannot modify schema_json - workflow definitions are immutable")
        self._schema_json = value
        return value
    
    @validates('version')
    def validate_version(self, key, version):
        """Validate semantic version format."""
        pattern = r'^[0-9]+\.[0-9]+\.[0-9]+(-[a-zA-Z0-9]+)?$'
        if not re.match(pattern, version):
            raise ValueError(f"Invalid version format: {version}. Must be semver (e.g., 1.0.0)")
        return version
    
    def __repr__(self):
        return f"<WorkflowDefinition {self.slug}:{self.version} ({self.domain})>"
    
    def to_dict(self):
        """Convert to dictionary for API responses."""
        return {
            "id": str(self.id),
            "template_id": str(self.template_id) if self.template_id else None,
            "slug": self.slug,
            "version": self.version,
            "name": self.name,
            "description": self.description,
            "domain": self.domain,
            "category": self.category,
            "status": self.status,
            "schema_json": self.schema_json,
            "agents": self.agents,
            "config": self.config,
            "sla_hours": self.sla_hours,
            "metadata": self.metadata,
            "tags": self.tags,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "published_at": self.published_at.isoformat() if self.published_at else None
        }