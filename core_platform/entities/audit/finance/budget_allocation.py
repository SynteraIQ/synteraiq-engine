"""
Audit logs for Budget Allocation entities.

Tracks creation and updates to budget allocations (department, project, playbook).
"""

from typing import Optional
from uuid import UUID
from decimal import Decimal

from sqlalchemy import String, Integer, Index, Numeric
from sqlalchemy.dialects.postgresql import UUID as PG_UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from core_platform.entities.audit.base import BaseAuditLog


class BudgetAllocationAudit(BaseAuditLog):
    """
    Audit log for BudgetAllocation entities.

    Tracks budget allocation create/update for Version History.
    """
    __tablename__ = "budget_allocation_audit_logs"

    # Denormalized fields for display and filtering
    account_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,
        index=True,
        comment="Account context"
    )
    fiscal_year: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        index=True,
        comment="Fiscal year at time of audit"
    )
    entity_type: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        index=True,
        comment="Entity type (Department, AOPProject, etc.)"
    )
    total_budget: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(20, 2),
        nullable=True,
        comment="Total budget at time of audit"
    )
    budget_display: Mapped[Optional[str]] = mapped_column(
        String(120),
        nullable=True,
        comment="Display string for Version History (e.g. FY2025 Department ₹10L)"
    )

    __table_args__ = (
        Index("ix_budget_allocation_audit_entity_time", "entity_id", "performed_at"),
        Index("ix_budget_allocation_audit_account_fy", "account_id", "fiscal_year", "performed_at"),
        {"comment": "Audit trail for budget allocation changes"},
    )
