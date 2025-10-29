"""
Budget Reservation Entity

Tracks budget reservations for pending proposals and cross-utilization requests.
Ensures budget is locked during approval process to prevent over-allocation.
"""

from typing import Optional
from uuid import UUID
from decimal import Decimal
from datetime import datetime
from sqlalchemy import String, Numeric, ForeignKey, Index, Text, CheckConstraint
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins import StandardEntityMixin


class BudgetReservation(BaseEntity, StandardEntityMixin):
    """
    Budget reservation entity for tracking reserved budget.
    
    Purpose:
    - Lock budget for pending proposals
    - Prevent over-allocation from concurrent proposals
    - Track reserved budget separately from allocated
    
    Lifecycle:
    1. ACTIVE: Budget reserved when proposal submitted
    2. CONVERTED: Reservation converted to allocation when proposal approved
    3. RELEASED: Reservation released when proposal rejected
    
    Example:
    - Proposal submitted for ₹50L → Create reservation (status=active)
    - BudgetAllocation.reserved += 50L
    - If approved → Convert to allocation (status=converted)
    - If rejected → Release reservation (status=released)
    """

    __tablename__ = "budget_reservations"

    # Budget Allocation Reference
    budget_allocation_id: Mapped[UUID] = mapped_column(
        ForeignKey("budget_allocations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Which budget allocation this reservation is from"
    )

    # Reservation Type
    reservation_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
        comment="Type of reservation: 'proposal' or 'cross_util_allocation'"
    )

    # Entity Being Reserved For
    entity_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
        comment="Entity type: 'CapExProposal' or 'CrossUtilizationAllocation'"
    )

    entity_id: Mapped[UUID] = mapped_column(
        nullable=False,
        index=True,
        comment="ID of the entity this reservation is for"
    )

    # Amount
    amount: Mapped[Decimal] = mapped_column(
        Numeric(20, 2),
        nullable=False,
        comment="Amount reserved"
    )

    # Status
    status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="active",
        index=True,
        comment="'active', 'released', 'converted'"
    )

    # Timestamps
    reserved_at: Mapped[datetime] = mapped_column(
        default=datetime.now,
        nullable=False,
        comment="When budget was reserved"
    )

    released_at: Mapped[Optional[datetime]] = mapped_column(
        nullable=True,
        comment="When reservation was released or converted"
    )

    expires_at: Mapped[Optional[datetime]] = mapped_column(
        nullable=True,
        comment="Auto-release after this time (for stalled proposals)"
    )

    # Audit
    reserved_by: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=False,
        comment="User who created the reservation"
    )

    notes: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Reason for reservation or release"
    )

    # Relationships
    budget_allocation: Mapped["BudgetAllocation"] = relationship(
        "BudgetAllocation",
        foreign_keys=[budget_allocation_id],
        lazy="selectin"
    )

    reserver: Mapped["User"] = relationship(
        "User",
        foreign_keys=[reserved_by],
        lazy="selectin"
    )

    # Indexes and Constraints
    __table_args__ = (
        # Performance indexes
        Index("ix_budget_reservations_budget", "budget_allocation_id", "status"),
        Index("ix_budget_reservations_entity", "entity_type", "entity_id"),
        Index("ix_budget_reservations_status", "status", "reserved_at"),
        Index("ix_budget_reservations_expires", "expires_at", postgresql_where="expires_at IS NOT NULL"),
        
        # Check constraints
        CheckConstraint(
            "reservation_type IN ('proposal', 'cross_util_allocation')",
            name="chk_reservation_type"
        ),
        CheckConstraint(
            "status IN ('active', 'released', 'converted')",
            name="chk_reservation_status"
        ),
        CheckConstraint(
            "amount > 0",
            name="chk_reservation_positive_amount"
        ),
    )

    def __repr__(self) -> str:
        return (
            f"<BudgetReservation("
            f"type={self.reservation_type}, "
            f"amount={self.amount}, "
            f"status={self.status}"
            f")>"
        )

    def is_active(self) -> bool:
        """Check if reservation is currently active"""
        return self.status == "active"

    def is_expired(self) -> bool:
        """Check if reservation has expired"""
        if self.expires_at and self.status == "active":
            return datetime.now() > self.expires_at
        return False

