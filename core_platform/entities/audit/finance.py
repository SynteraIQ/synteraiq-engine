"""
Audit logs for financial and workflow entities.

Enhanced tracking for financial compliance and approval workflows.
"""

from typing import Optional, Dict, Any
from uuid import UUID

from sqlalchemy import String, Integer, Index, text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from core_platform.entities.audit.base import BaseAuditLog


class FinanceAuditLog(BaseAuditLog):
    """
    Audit log for financial entities (CapEx proposals, invoices, etc.).
    
    Enhanced tracking for financial compliance and approval workflows.
    """
    __tablename__ = "finance_audit_logs"
    
    # Finance-specific fields
    entity_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
        comment="Type: capex_proposal, invoice, purchase_order, etc."
    )
    
    account_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,
        index=True,
        comment="Account for this financial record"
    )
    
    workflow_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,
        index=True,
        comment="Associated workflow if any"
    )
    
    amount_before: Mapped[Optional[float]] = mapped_column(
        nullable=True,
        comment="Amount before change"
    )
    
    amount_after: Mapped[Optional[float]] = mapped_column(
        nullable=True,
        comment="Amount after change"
    )
    
    currency: Mapped[Optional[str]] = mapped_column(
        String(3),
        nullable=True,
        comment="Currency code"
    )
    
    approval_status: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        index=True,
        comment="Approval status at time of action"
    )
    
    approver_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,
        index=True,
        comment="User who approved/rejected"
    )
    
    compliance_flags: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=True,
        comment="Compliance-related flags and checks"
    )
    
    __table_args__ = (
        Index("ix_finance_audit_entity_timestamp", "entity_id", "timestamp"),
        Index("ix_finance_audit_type_timestamp", "entity_type", "timestamp"),
        Index("ix_finance_audit_account", "account_id", "timestamp"),
        Index("ix_finance_audit_workflow", "workflow_id", "timestamp"),
        Index("ix_finance_audit_approval", "approval_status", "timestamp"),
        Index("ix_finance_audit_approver", "approver_id", "timestamp"),
        
        # Keep finance audits longer (1 year in hot storage)
        Index(
            "ix_finance_audit_recent",
            "timestamp",
            postgresql_where=text("timestamp > CURRENT_TIMESTAMP - INTERVAL '365 days'")
        ),
    )


class WorkflowAuditLog(BaseAuditLog):
    """
    Audit log for workflow executions.
    
    Tracks workflow state changes and step executions.
    """
    __tablename__ = "workflow_audit_logs"
    
    # Workflow-specific fields
    workflow_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,
        index=True,
        comment="Workflow instance ID"
    )
    
    workflow_type: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        index=True,
        comment="Type of workflow"
    )
    
    step_name: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        index=True,
        comment="Current step name"
    )
    
    from_status: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        comment="Previous status"
    )
    
    to_status: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        index=True,
        comment="New status"
    )
    
    execution_time_ms: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        comment="Step execution time in milliseconds"
    )
    
    error_message: Mapped[Optional[str]] = mapped_column(
        String(1000),
        nullable=True,
        comment="Error message if step failed"
    )
    
    __table_args__ = (
        Index("ix_workflow_audit_entity_timestamp", "entity_id", "timestamp"),
        Index("ix_workflow_audit_workflow", "workflow_id", "timestamp"),
        Index("ix_workflow_audit_type", "workflow_type", "timestamp"),
        Index("ix_workflow_audit_step", "step_name", "timestamp"),
        Index("ix_workflow_audit_status", "to_status", "timestamp"),
        Index(
            "ix_workflow_audit_recent",
            "timestamp",
            postgresql_where=text("timestamp > CURRENT_TIMESTAMP - INTERVAL '30 days'")
        ),
        Index(
            "ix_workflow_audit_errors",
            "workflow_id", "timestamp",
            postgresql_where=text("error_message IS NOT NULL")
        ),
    )