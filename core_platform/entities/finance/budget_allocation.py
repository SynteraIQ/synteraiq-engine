"""
Budget Allocation Entity

Manages budget allocations by department, category, and fiscal year.
"""

from typing import Optional
from uuid import UUID
from decimal import Decimal
from datetime import datetime
from sqlalchemy import String, Numeric, ForeignKey, Index, Boolean, Text, Integer, text
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins import StandardEntityMixin


class BudgetAllocation(BaseEntity, StandardEntityMixin):
    """
    Budget allocation entity for tracking operational budget usage.

    **ARCHITECTURE (Phase 2 - Single Source of Truth)**:
    - **AOPProjectYear** = Source of truth for budgeted projects (from Excel/manual)
      - Contains: planned, allocated_amount, reserved_amount (all from Excel/manual)
      - Real-time data for current fiscal year comes from AOPProjectYear
    - **BudgetAllocation** = For unbudgeted proposals, playbook-level budgets, reserved funds
      - NOT a mirror of AOPProjectYear
      - Tracks: unbudgeted proposals (no aop_project_id), department/workspace-level budgets,
        cross-utilization, reserved funds not yet allocated to projects
    - **BudgetMovements** = Read-only audit trail (immutable)

    **Purpose**:
    - Track unbudgeted proposals (proposals without AOP projects)
    - Track playbook-level/department-level budgets (not tied to specific AOP projects)
    - Track cross-utilization between projects/departments
    - Track reserved funds that are not yet allocated to projects
    - Provide operational tracking for budget mutations (reserve, allocate, transfer)

    **Budget States**:
    - Total: Budget from AOP (for project-linked) or other source (for unbudgeted/playbook-level)
    - Allocated: Used by approved proposals
    - Reserved: Locked by pending proposals/cross-util
    - Available: Total - Allocated - Reserved (free to use)
    - Committed: Contracts signed
    - Spent: Actually spent
    """

    __tablename__ = "budget_allocations"

    # Foreign Keys
    workspace_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=True  # Nullable for account-level budget allocations
    )
    department_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("departments.id", ondelete="SET NULL"),
        nullable=True
    )

    # Fiscal Period
    fiscal_year: Mapped[int] = mapped_column(Integer, nullable=False)  # e.g., 2024, 2025

    # Budget Classification
    budget_type: Mapped[str] = mapped_column(String(20), default="capex")  # capex, opex
    category: Mapped[Optional[str]] = mapped_column(String(100))  # IT, Infrastructure, etc.
    cost_center: Mapped[Optional[str]] = mapped_column(String(50))

    # Polymorphic Entity Reference (NEW - for cross-utilization)
    entity_type: Mapped[Optional[str]] = mapped_column(
        String(50),
        doc="Type of entity this budget is for: 'Department', 'AOPProject', 'Workspace', 'CapExProposal'"
    )
    entity_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        doc="ID of the entity this budget is for"
    )

    # AOP Project Link (for budget allocations from AOP)
    aop_project_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("aop_projects.id", ondelete="SET NULL"),
        nullable=True,
        comment="Link to AOP project if this budget comes from AOP"
    )

    # Legacy fields (keep for backward compatibility)
    project_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        doc="DEPRECATED: Use entity_type='AOPProject' and entity_id instead"
    )

    # Budget Amounts (in account's default currency unit - NOT absolute rupees)
    # Uses Decimal for precision, stored in account currency (e.g., Lacs, Crores)
    total_budget: Mapped[Decimal] = mapped_column(
        Numeric(20, 2),
        nullable=False,
        default=Decimal("0.00"),
        comment="Total budget allocated from AOP or other source (in account currency unit)"
    )
    allocated_amount: Mapped[Decimal] = mapped_column(
        Numeric(20, 2),
        default=Decimal("0.00"),
        comment="Amount confirmed allocated (approved proposals) in account currency unit"
    )
    reserved: Mapped[Decimal] = mapped_column(
        Numeric(20, 2),
        default=Decimal("0.00"),
        nullable=False,
        comment="Amount reserved by pending proposals/cross-util requests in account currency unit"
    )
    committed_amount: Mapped[Decimal] = mapped_column(
        Numeric(20, 2),
        default=Decimal("0.00"),
        comment="Amount committed (contracts signed) in account currency unit"
    )
    spent_amount: Mapped[Decimal] = mapped_column(
        Numeric(20, 2),
        default=Decimal("0.00"),
        comment="Amount actually spent in account currency unit"
    )

    # Currency (account's default currency unit, e.g., "LACS", "CRORES", "INR", "USD")
    currency: Mapped[str] = mapped_column(String(10), default="INR")

    # Status and Control
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_locked: Mapped[bool] = mapped_column(Boolean, default=False)  # Prevent modifications
    approval_required_above: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(20, 2)  # Amount above which approval is required
    )

    # Notes and Metadata
    description: Mapped[Optional[str]] = mapped_column(Text)
    notes: Mapped[Optional[str]] = mapped_column(Text)

    # Relationships
    workspace: Mapped["Workspace"] = relationship()
    department: Mapped[Optional["Department"]] = relationship()
    aop_project: Mapped[Optional["AOPProject"]] = relationship(
        foreign_keys=[aop_project_id],
        viewonly=True
    )

    # Indexes: partial uniques match Alembic 20260325_ba_partial_uq (project vs dept-level)
    __table_args__ = (
        Index(
            "uq_budget_allocation_aop_project_fy",
            "aop_project_id",
            "fiscal_year",
            unique=True,
            postgresql_where=text("aop_project_id IS NOT NULL"),
        ),
        Index(
            "uq_budget_allocation_dept_natural",
            "account_id",
            "workspace_id",
            "fiscal_year",
            "department_id",
            "category",
            "budget_type",
            unique=True,
            postgresql_where=text("aop_project_id IS NULL"),
        ),
        Index("ix_budget_fiscal", "account_id", "workspace_id", "fiscal_year"),
        Index("ix_budget_dept", "department_id", "fiscal_year"),
        Index("ix_budget_active", "is_active", "fiscal_year"),
    )

    @property
    def available_budget(self) -> Decimal:
        """
        Calculate available budget.

        Formula: Available = Total - Allocated - Reserved

        - Total: Budget from AOP or other source
        - Allocated: Used by approved proposals
        - Reserved: Locked by pending proposals/cross-util
        - Available: Free to use
        """
        return self.total_budget - self.allocated_amount - self.reserved

    @property
    def uncommitted_budget(self) -> Decimal:
        """Calculate uncommitted budget."""
        return self.allocated_amount - self.committed_amount

    @property
    def unspent_budget(self) -> Decimal:
        """Calculate unspent budget."""
        return self.committed_amount - self.spent_amount

    @property
    def utilization_percentage(self) -> float:
        """Calculate budget utilization percentage."""
        if self.total_budget == 0:
            return 0.0
        return float((self.spent_amount / self.total_budget) * 100)

    @property
    def commitment_percentage(self) -> float:
        """Calculate commitment percentage."""
        if self.total_budget == 0:
            return 0.0
        return float((self.committed_amount / self.total_budget) * 100)

    def __repr__(self) -> str:
        return (
            f"<BudgetAllocation("
            f"fiscal_year={self.fiscal_year}, "
            f"department_id={self.department_id}, "
            f"category={self.category}, "
            f"total={self.total_budget}"
            f")>"
        )
