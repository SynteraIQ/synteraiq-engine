"""
CapEx Budget Movement Entity

Tracks all budget movements for CapEx proposals with complete audit trail.
Provides AOP-level visibility of budget flows.
"""

from typing import Optional
from uuid import UUID
from decimal import Decimal
from datetime import datetime
from sqlalchemy import String, Numeric, ForeignKey, Index, Text, Integer, CheckConstraint
from sqlalchemy.dialects.postgresql import UUID as PGUUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core_platform.entities.base import BaseEntity


class CapExBudgetMovement(BaseEntity):
    """
    Detailed tracking of budget movements for CapEx proposals.

    Tracks every budget operation:
    - Create: Proposal created (lifecycle tracking)
    - Submit: Proposal submitted for approval (lifecycle tracking)
    - Reserve: Lock budget for pending proposal
    - Release: Free budget from rejected proposal
    - Allocate: Confirm budget for approved proposal
    - Transfer Out: Donor department gives budget (cross-util)
    - Transfer In: Recipient department receives budget (cross-util)
    - Adjust: Manual adjustments
    - Spend: Actual spending recorded

    Provides complete AOP-level budget visibility.
    """

    __tablename__ = "capex_budget_movements"

    # Tenant Scoping
    account_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("accounts.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="Tenant/Account owner"
    )

    # Core References
    proposal_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("capex_proposals.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
        comment="CapEx proposal this movement relates to (optional for non-proposal movements)"
    )

    # Movement Type
    movement_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
        comment="Type of budget movement"
    )
    # Values: 'create', 'submit', 'reserve', 'release', 'allocate', 'transfer_out', 'transfer_in', 'adjust', 'spend'

    # From/To Entities (Polymorphic)
    from_entity_type: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        comment="Source entity type: 'BudgetAllocation', 'Department', 'AOPProject'"
    )

    from_entity_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        nullable=True,
        comment="Source entity ID"
    )

    from_entity_name: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        comment="Source entity name (denormalized for display)"
    )

    to_entity_type: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        comment="Target entity type: 'BudgetAllocation', 'Department', 'CapExProposal'"
    )

    to_entity_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        nullable=True,
        comment="Target entity ID"
    )

    to_entity_name: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        comment="Target entity name (denormalized for display)"
    )

    # Amount
    amount: Mapped[Decimal] = mapped_column(
        Numeric(20, 2),
        nullable=False,
        comment="Amount moved"
    )

    currency: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
        default="Lacs",
        comment="Currency for amount"
    )

    # Budget Allocation Context
    budget_allocation_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("budget_allocations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="Budget allocation affected by this movement"
    )

    # AOP Project Year Context
    aop_project_year_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("aop_project_years.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="AOP project year affected by this movement"
    )

    aop_project_year = relationship("AOPProjectYear", lazy="joined")

    # Before/After State (for audit)
    before_allocated: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(20, 2),
        nullable=True,
        comment="Allocated amount before this movement"
    )

    after_allocated: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(20, 2),
        nullable=True,
        comment="Allocated amount after this movement"
    )

    before_reserved: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(20, 2),
        nullable=True,
        comment="Reserved amount before this movement"
    )

    after_reserved: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(20, 2),
        nullable=True,
        comment="Reserved amount after this movement"
    )

    before_available: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(20, 2),
        nullable=True,
        comment="Available amount before this movement"
    )

    after_available: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(20, 2),
        nullable=True,
        comment="Available amount after this movement"
    )

    # Cross-Utilization Context
    cross_util_request_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("cross_utilization_requests.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="Cross-util request if this is a cross-util movement"
    )

    cross_util_allocation_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("cross_utilization_allocations.id", ondelete="SET NULL"),
        nullable=True,
        comment="Specific allocation if this is a cross-util movement"
    )

    # Fiscal Year (for AOP reporting)
    fiscal_year: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        index=True,
        comment="Fiscal year for this movement"
    )

    # Who & When
    performed_by: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=False,
        index=True,
        comment="User who performed this budget movement"
    )

    performed_at: Mapped[datetime] = mapped_column(
        default=datetime.now,
        nullable=False,
        index=True,
        comment="When this movement occurred"
    )

    # Reason & Context
    reason: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Reason for this budget movement"
    )

    context: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        comment="Additional context and metadata"
    )

    # Relationships
    proposal: Mapped["CapExProposal"] = relationship(
        "CapExProposal",
        foreign_keys=[proposal_id],
        viewonly=True
    )

    budget_allocation: Mapped[Optional["BudgetAllocation"]] = relationship(
        "BudgetAllocation",
        foreign_keys=[budget_allocation_id],
        viewonly=True
    )

    cross_util_request: Mapped[Optional["CrossUtilizationRequest"]] = relationship(
        "CrossUtilizationRequest",
        foreign_keys=[cross_util_request_id],
        viewonly=True
    )

    performer: Mapped["User"] = relationship(
        "User",
        foreign_keys=[performed_by],
        viewonly=True
    )

    # Indexes and Constraints
    __table_args__ = (
        # Performance indexes for common queries
        Index("ix_capex_budget_mov_proposal", "proposal_id", "performed_at"),
        Index("ix_capex_budget_mov_budget", "budget_allocation_id", "performed_at"),
        Index("ix_capex_budget_mov_type", "movement_type", "fiscal_year"),
        Index("ix_capex_budget_mov_fiscal", "fiscal_year", "performed_at"),
        Index("ix_capex_budget_mov_cross_util", "cross_util_request_id", "performed_at"),
        Index("ix_capex_budget_mov_performer", "performed_by", "performed_at"),

        # Composite index for AOP reporting
        Index("ix_capex_budget_mov_aop_report", "fiscal_year", "movement_type", "amount"),

        # Check constraints
        CheckConstraint(
            "movement_type IN ('create', 'submit', 'reserve', 'release', 'allocate', 'transfer_out', 'transfer_in', 'adjust', 'spend')",
            name="chk_budget_movement_type"
        ),
        CheckConstraint(
            "amount > 0",
            name="chk_budget_movement_positive_amount"
        ),
    )

    def __repr__(self) -> str:
        return (
            f"<CapExBudgetMovement("
            f"movement_type={self.movement_type}, amount={self.amount}, fiscal_year={self.fiscal_year}, "
            f"aop_project_year_id={self.aop_project_year_id})>"
        )

    @property
    def is_cross_util_movement(self) -> bool:
        """Check if this is a cross-utilization movement"""
        return self.cross_util_request_id is not None

    @property
    def net_budget_change(self) -> Optional[Decimal]:
        """Calculate net change in available budget"""
        if self.before_available is not None and self.after_available is not None:
            return self.after_available - self.before_available
        return None

