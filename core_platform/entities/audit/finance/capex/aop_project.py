"""
Audit logs for AOP Project entities.

Tracks changes to Annual Operating Plan projects and yearly allocations.
"""

from typing import Optional
from uuid import UUID
from decimal import Decimal

from sqlalchemy import String, Integer, Index, DECIMAL, Boolean, ForeignKey
from sqlalchemy.dialects.postgresql import UUID as PG_UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from core_platform.entities.audit.base import BaseAuditLog


class AOPProjectAudit(BaseAuditLog):
    """
    Audit log for AOPProject entities.

    Critical for tracking budget planning changes and project modifications.
    """
    __tablename__ = "aop_project_audit_logs"

    # Project identification fields
    project_no: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        index=True,
        comment="Project number at time of audit"
    )

    project_name: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        comment="Project name at time of audit"
    )

    department_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("departments.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="Department that owns this project"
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

    # Playbook reference (denormalized from project for queries)
    playbook_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("playbooks.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="Playbook reference (denormalized from project)"
    )

    # Change tracking fields
    status_change: Mapped[Optional[JSONB]] = mapped_column(
        JSONB,
        nullable=True,
        comment="Status transition details (from -> to)"
    )

    priority_change: Mapped[Optional[JSONB]] = mapped_column(
        JSONB,
        nullable=True,
        comment="Priority change details"
    )

    fiscal_year: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        comment="Fiscal year being modified"
    )

    # Business impact
    affected_proposals_count: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        comment="Number of CapEx proposals affected by this change"
    )

    total_budget_impact: Mapped[Optional[JSONB]] = mapped_column(
        JSONB,
        nullable=True,
        comment="Total budget impact across all years"
    )

    __table_args__ = (
        Index("ix_aop_project_audit_entity_time", "entity_id", "performed_at"),
        Index("ix_aop_project_audit_project_no", "project_no", "performed_at"),
        Index("ix_aop_project_audit_department", "department_id", "performed_at"),
        Index("ix_aop_project_audit_workspace", "workspace_id", "performed_at"),
        Index("ix_aop_project_audit_user", "performed_by", "performed_at"),
        {"comment": "Audit trail for AOP project changes"}
    )


class AOPProjectYearAudit(BaseAuditLog):
    """
    Audit log for AOPProjectYear entities.

    Tracks yearly budget allocation changes within AOP projects.
    """
    __tablename__ = "aop_project_year_audit_logs"

    # Project reference
    project_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("aop_projects.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
        comment="Parent AOP project"
    )

    project_no: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        comment="Project number for reference"
    )

    fiscal_year: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        index=True,
        comment="Fiscal year being audited"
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

    # Budget change tracking
    planned_change: Mapped[Optional[JSONB]] = mapped_column(
        JSONB,
        nullable=True,
        comment="Changes to planned budget (old -> new with currency)"
    )

    actuals_change: Mapped[Optional[JSONB]] = mapped_column(
        JSONB,
        nullable=True,
        comment="Changes to actuals till date"
    )

    estimate_change: Mapped[Optional[JSONB]] = mapped_column(
        JSONB,
        nullable=True,
        comment="Changes to estimates"
    )

    approved_change: Mapped[Optional[JSONB]] = mapped_column(
        JSONB,
        nullable=True,
        comment="Changes to approved amount"
    )

    # Currency and conversion
    currency: Mapped[Optional[str]] = mapped_column(
        String(3),
        nullable=True,
        comment="Currency code"
    )

    exchange_rate_change: Mapped[Optional[JSONB]] = mapped_column(
        JSONB,
        nullable=True,
        comment="Exchange rate changes affecting conversions"
    )

    # Approval tracking
    approval_status: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        comment="Approval status at time of change"
    )

    approved_by_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        comment="User who approved the budget change"
    )

    # Business justification
    change_reason: Mapped[Optional[str]] = mapped_column(
        String(500),
        nullable=True,
        comment="Reason for budget modification"
    )

    change_category: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        comment="Category: reallocation, increase, decrease, correction"
    )

    __table_args__ = (
        Index("ix_aop_year_audit_entity_time", "entity_id", "performed_at"),
        Index("ix_aop_year_audit_project", "project_id", "performed_at"),
        Index("ix_aop_year_audit_fiscal_year", "fiscal_year", "performed_at"),
        Index("ix_aop_year_audit_workspace", "workspace_id", "performed_at"),
        Index("ix_aop_year_audit_user", "performed_by", "performed_at"),
        {"comment": "Audit trail for AOP project year budget changes"}
    )
