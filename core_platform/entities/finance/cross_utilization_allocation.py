"""
CrossUtilizationAllocation Entity

Links cross-utilization requests to actual budget sources.
Tracks which budgets (projects, departments, workspaces) are donating funds.
"""

from typing import Optional
from uuid import UUID
from decimal import Decimal
from datetime import datetime
from sqlalchemy import String, Numeric, ForeignKey, Index, Integer, Boolean, Text
from sqlalchemy.dialects.postgresql import JSONB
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

    # Donor Department (explicit for querying and grouping)
    donor_department_id: Mapped[UUID] = mapped_column(
        ForeignKey("departments.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        doc="Department providing the budget (explicit for easy querying)"
    )

    # Donor AOP Project (if budget comes from AOP project)
    donor_project_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("aop_projects.id", ondelete="SET NULL"),
        nullable=True,
        doc="AOP Project providing the budget (if applicable)"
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

    # Allocation Actor
    allocated_by: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"),
        nullable=False,
        doc="User who created/modified this allocation (Initiator/HOD/SPG)"
    )

    allocated_by_role: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="spg",
        doc="Role of allocator: 'initiator', 'hod', 'spg'"
    )

    # Versioning (for tracking changes by HOD/SPG)
    version: Mapped[int] = mapped_column(
        Integer,
        default=1,
        nullable=False,
        doc="Version number (increments when allocation is modified)"
    )

    superseded_by: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("cross_utilization_allocations.id", ondelete="SET NULL"),
        nullable=True,
        doc="If this allocation was replaced, points to newer allocation"
    )

    is_current: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
        doc="True if this is the current active allocation (not superseded)"
    )

    modification_reason: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        doc="Reason for creating/modifying this allocation"
    )

    # Donor HOD Approval
    approved_by_donor_hod: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        doc="User who approved this transfer (typically donor department HOD)"
    )

    approved_by_donor_hod_role: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        doc="Business role of approver at time of approval: 'HOD', 'ACTING_HOD', 'DELEGATED'"
    )

    approved_by_donor_hod_at: Mapped[Optional[datetime]] = mapped_column(
        nullable=True,
        doc="When donor HOD approved"
    )

    donor_hod_notes: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        doc="Notes from donor HOD"
    )
    
    donor_hod_context: Mapped[Optional[dict]] = mapped_column(
        JSONB,
        nullable=True,
        doc="Additional approval context (delegation, conditions, IP address, etc.)"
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
        foreign_keys=[donor_budget_id],
        lazy="selectin"
    )

    donor_department: Mapped["Department"] = relationship(
        "Department",
        foreign_keys=[donor_department_id],
        lazy="selectin"
    )

    donor_project: Mapped[Optional["AOPProject"]] = relationship(
        "AOPProject",
        foreign_keys=[donor_project_id],
        lazy="selectin"
    )

    allocator: Mapped["User"] = relationship(
        "User",
        foreign_keys=[allocated_by],
        lazy="selectin"
    )

    donor_hod: Mapped[Optional["User"]] = relationship(
        "User",
        foreign_keys=[approved_by_donor_hod],
        lazy="selectin"
    )

    # Indexes
    __table_args__ = (
        # Performance indexes
        Index("ix_cross_util_alloc_request", "request_id", "status"),
        Index("ix_cross_util_alloc_donor_budget", "donor_budget_id"),
        Index("ix_cross_util_alloc_donor_dept", "donor_department_id"),
        Index("ix_cross_util_alloc_donor_project", "donor_project_id"),
        Index("ix_cross_util_alloc_allocator", "allocated_by"),
        Index("ix_cross_util_alloc_donor_hod", "approved_by_donor_hod"),
        Index("ix_cross_util_alloc_current", "request_id", "is_current"),
        Index("ix_cross_util_alloc_version", "request_id", "version"),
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

