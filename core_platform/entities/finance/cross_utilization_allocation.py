"""
CrossUtilizationAllocation Entity

Links cross-utilization requests to actual budget sources.
Tracks which budgets (projects, departments, workspaces) are donating funds.
"""

from typing import Optional
from uuid import UUID
from decimal import Decimal
from sqlalchemy import String, Numeric, ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins import StandardEntityMixin


class CrossUtilizationAllocation(BaseEntity, StandardEntityMixin):
    """
    Links a cross-utilization request to actual budget sources.

    Represents one allocation from a budget source (donor) to the request.
    Multiple allocations can be combined to fulfill a single request.

    Example:
    - Request for ₹20L
    - Allocation 1: ₹8L from Project A
    - Allocation 2: ₹5L from Project B
    - Allocation 3: ₹7L from Workspace Pool
    - Total: ₹20L ✅
    """

    __tablename__ = "cross_utilization_allocations"

    # Request Reference
    request_id: Mapped[UUID] = mapped_column(
        ForeignKey("cross_utilization_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        doc="CrossUtilizationRequest this allocation belongs to"
    )

    # Budget Source (donor)
    donor_budget_id: Mapped[UUID] = mapped_column(
        ForeignKey("budget_allocations.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        doc="BudgetAllocation entity being used as source"
    )

    # Allocation Details
    allocated_amount: Mapped[Decimal] = mapped_column(
        Numeric(20, 2),
        nullable=False,
        doc="Amount allocated from this source"
    )

    # Status
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="pending",
        doc="'pending', 'approved', 'transferred', 'cancelled'"
    )

    # Audit
    allocated_by: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"),
        nullable=False,
        doc="User who created this allocation"
    )

    # Denormalized fields for display (snapshot at allocation time)
    donor_name: Mapped[Optional[str]] = mapped_column(
        String(200),
        doc="Name of the donor (project/dept/workspace name)"
    )

    donor_code: Mapped[Optional[str]] = mapped_column(
        String(100),
        doc="Code of the donor (project/dept/workspace code)"
    )

    donor_available_budget: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(20, 2),
        doc="Donor's available budget at allocation time"
    )

    # Relationships
    request: Mapped["CrossUtilizationRequest"] = relationship(
        "CrossUtilizationRequest",
        back_populates="allocations"
    )

    donor_budget: Mapped["BudgetAllocation"] = relationship(
        "BudgetAllocation",
        lazy="selectin"
    )

    allocator: Mapped["User"] = relationship(
        "User",
        foreign_keys=[allocated_by],
        lazy="selectin"
    )

    # Indexes
    __table_args__ = (
        # Performance indexes
        Index("ix_cross_util_alloc_request", "request_id", "status"),
        Index("ix_cross_util_alloc_donor", "donor_budget_id"),
        Index("ix_cross_util_alloc_allocator", "allocated_by"),
    )

    def __repr__(self) -> str:
        return (
            f"<CrossUtilizationAllocation("
            f"request_id={self.request_id}, "
            f"amount={self.allocated_amount}, "
            f"status={self.status}"
            f")>"
        )

    def is_pending(self) -> bool:
        """Check if allocation is pending approval."""
        return self.status == "pending"

    def is_transferred(self) -> bool:
        """Check if budget has been transferred."""
        return self.status == "transferred"

