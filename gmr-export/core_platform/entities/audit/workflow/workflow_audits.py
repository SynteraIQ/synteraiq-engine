"""
Audit logs for workflow entities.

Tracks all changes to workflow definitions and instances.
"""

from typing import Optional
from uuid import UUID

from sqlalchemy import String, Integer, Index, text, ForeignKey
from sqlalchemy.dialects.postgresql import UUID as PG_UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from core_platform.entities.audit.base import BaseAuditLog


class WorkflowDefinitionAuditLog(BaseAuditLog):
    """
    Audit log for WorkflowDefinition entities.
    
    Critical for tracking workflow configuration changes that affect business processes.
    """
    __tablename__ = "workflow_definition_audit_logs"
    
    # Workflow-specific fields
    workflow_name: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        comment="Workflow name at time of audit"
    )
    
    workflow_type: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        index=True,
        comment="Type of workflow (capex_approval, purchase_order, etc.)"
    )
    
    version: Mapped[Optional[str]] = mapped_column(
        String(20),
        nullable=True,
        comment="Workflow version"
    )
    
    workspace_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
        comment="Workspace where workflow is defined"
    )
    
    account_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("accounts.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
        comment="Account context"
    )
    
    status_change: Mapped[Optional[JSONB]] = mapped_column(
        JSONB,
        nullable=True,
        comment="Status transition details (from -> to)"
    )
    
    steps_modified: Mapped[Optional[JSONB]] = mapped_column(
        JSONB,
        nullable=True,
        comment="Details of workflow steps that were modified"
    )
    
    approval_matrix_change: Mapped[Optional[JSONB]] = mapped_column(
        JSONB,
        nullable=True,
        comment="Changes to approval matrix configuration"
    )
    
    affected_instances_count: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        comment="Number of running instances affected by this change"
    )
    
    __table_args__ = (
        Index("ix_workflow_def_audit_entity_time", "entity_id", "performed_at"),
        Index("ix_workflow_def_audit_workspace", "workspace_id", "performed_at"),
        Index("ix_workflow_def_audit_type", "workflow_type", "performed_at"),
        Index("ix_workflow_def_audit_user", "performed_by", "performed_at"),
        {"comment": "Audit trail for workflow definition changes"}
    )


class WorkflowInstanceAuditLog(BaseAuditLog):
    """
    Audit log for WorkflowInstance entities.
    
    Tracks runtime execution changes and state transitions.
    """
    __tablename__ = "workflow_instance_audit_logs"
    
    # Instance-specific fields
    workflow_definition_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workflow_definitions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="The workflow definition being executed"
    )
    
    entity_type: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        index=True,
        comment="Type of business entity (capex_proposal, etc.)"
    )
    
    entity_ref_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,
        index=True,
        comment="ID of the business entity"
    )
    
    workspace_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
        comment="Workspace context"
    )
    
    account_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("accounts.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
        comment="Account context"
    )
    
    status_transition: Mapped[Optional[JSONB]] = mapped_column(
        JSONB,
        nullable=True,
        comment="Status change details (pending -> running -> completed)"
    )
    
    step_transition: Mapped[Optional[JSONB]] = mapped_column(
        JSONB,
        nullable=True,
        comment="Step progression details"
    )
    
    current_step: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        comment="Current step number at time of audit"
    )
    
    error_details: Mapped[Optional[JSONB]] = mapped_column(
        JSONB,
        nullable=True,
        comment="Error information if workflow failed"
    )
    
    duration_ms: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        comment="Execution duration in milliseconds"
    )
    
    retry_attempt: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        comment="Retry attempt number if applicable"
    )
    
    __table_args__ = (
        Index("ix_workflow_inst_audit_entity_time", "entity_id", "performed_at"),
        Index("ix_workflow_inst_audit_definition", "workflow_definition_id", "performed_at"),
        Index("ix_workflow_inst_audit_business_entity", "entity_type", "entity_ref_id"),
        Index("ix_workflow_inst_audit_workspace", "workspace_id", "performed_at"),
        {"comment": "Audit trail for workflow instance execution"}
    )