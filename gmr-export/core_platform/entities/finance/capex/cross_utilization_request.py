"""
CrossUtilizationRequest Entity

Tracks budget reallocation requests (cross-utilization) across departments, projects, or workspaces.
This is a workflow activity entity - approvals are tracked via workflow system.
"""

from typing import Optional
from uuid import UUID
from decimal import Decimal
from datetime import datetime
from sqlalchemy import String, Numeric, ForeignKey, Text, Index, Integer
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins import StandardEntityMixin


class CrossUtilizationRequest(BaseEntity, StandardEntityMixin):
    """
    Budget reallocation request entity.

    Part of a larger workflow (e.g., CapEx Proposal workflow).
    Approvals are tracked via workflow_runs.approval_requests.
    This entity just tracks the allocation data.

    Fully polymorphic design:
    - Triggering entity: What initiated the request (Proposal, HiringRequest, etc.)
    - Requesting entity: Who needs the budget (Department, Workspace, User, Project)
    """

    __tablename__ = "cross_utilization_requests"

    # Scoping
    account_id: Mapped[UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    workspace_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
        doc="Workspace ID (null for account-level requests)"
    )

    # Playbook Configuration
    playbook_id: Mapped[UUID] = mapped_column(
        ForeignKey("playbooks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        doc="Playbook that defines workflow and rules"
    )

    # Polymorphic Triggering Entity (what initiated this request)
    triggering_entity_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
        doc="Type: 'CapExProposal', 'HiringRequest', etc."
    )

    triggering_entity_id: Mapped[UUID] = mapped_column(
        nullable=False,
        index=True,
        doc="ID of the triggering entity"
    )

    # Polymorphic Requesting Entity (who needs the budget)
    requesting_entity_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
        doc="Type: 'Department', 'Workspace', 'User', 'Project', 'Account'"
    )

    requesting_entity_id: Mapped[UUID] = mapped_column(
        nullable=False,
        index=True,
        doc="ID of the requesting entity"
    )

    # Department Context (for HOD resolution)
    requesting_department_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("departments.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        doc="Department of the requesting entity (for HOD resolution in cross-util workflow)"
    )

    # Fiscal Year (for budget tracking)
    fiscal_year: Mapped[int] = mapped_column(
        nullable=False,
        index=True,
        doc="Fiscal year for this cross-utilization request"
    )

    # Request Type
    type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        doc="'internal' (within entity) or 'external' (across entities)"
    )

    # Budget Details
    requested_amount: Mapped[Decimal] = mapped_column(
        Numeric(20, 2),
        nullable=False,
        doc="Total amount requested (shortfall amount)"
    )

    total_allocated: Mapped[Decimal] = mapped_column(
        Numeric(20, 2),
        nullable=False,
        default=Decimal("0.00"),
        doc="Sum of allocations from CrossUtilizationAllocation"
    )

    total_reserved: Mapped[Decimal] = mapped_column(
        Numeric(20, 2),
        nullable=False,
        default=Decimal("0.00"),
        doc="Amount reserved (pending donor HOD approval)"
    )

    # Justification
    justification: Mapped[Optional[str]] = mapped_column(
        Text,
        doc="Why this budget reallocation is needed"
    )

    # Simple Status (workflow tracks approvals)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="draft",
        doc="'draft', 'submitted', 'allocated', 'approved', 'rejected', 'transferred'"
    )

    # Initiator
    initiated_by: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"),
        nullable=False,
        doc="User who created the request"
    )

    # Initiator HOD Approval (for external cross-util)
    approved_by_initiator_hod: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        doc="User who approved the cross-util request (typically initiator's HOD)"
    )

    approved_by_initiator_hod_role: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        doc="Business role of approver at time of approval: 'HOD', 'ACTING_HOD', 'DELEGATED'"
    )

    approved_by_initiator_hod_at: Mapped[Optional[datetime]] = mapped_column(
        nullable=True,
        doc="When initiator HOD approved"
    )

    initiator_hod_notes: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        doc="Notes from initiator HOD"
    )
    
    initiator_hod_context: Mapped[Optional[dict]] = mapped_column(
        JSONB,
        nullable=True,
        doc="Additional approval context (delegation, conditions, metadata)"
    )

    # Selection Tracking (Single Source of Truth)
    current_selections: Mapped[Optional[dict]] = mapped_column(
        JSONB,
        nullable=True,
        doc="Current project selections state (updated by each step - single source of truth)"
    )

    selection_history: Mapped[Optional[list]] = mapped_column(
        JSONB,
        nullable=True,
        doc="History of selection changes with timestamps, actors, and resolver types"
    )

    selections_updated_by: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        doc="Last user who updated selections"
    )

    selections_updated_at: Mapped[Optional[datetime]] = mapped_column(
        nullable=True,
        doc="Last update timestamp for selections"
    )

    selections_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        doc="Version number for selection changes (increments on each update)"
    )

    # Relationships
    playbook: Mapped["Playbook"] = relationship("Playbook", lazy="selectin")
    workspace: Mapped["Workspace"] = relationship("Workspace", lazy="selectin")
    initiator: Mapped["User"] = relationship(
        "User",
        foreign_keys=[initiated_by],
        lazy="selectin"
    )
    initiator_hod: Mapped[Optional["User"]] = relationship(
        "User",
        foreign_keys=[approved_by_initiator_hod],
        lazy="selectin"
    )

    allocations: Mapped[list["CrossUtilizationAllocation"]] = relationship(
        "CrossUtilizationAllocation",
        back_populates="request",
        cascade="all, delete-orphan",
        lazy="selectin"
    )

    # Indexes
    __table_args__ = (
        # Performance indexes
        Index(
            "ix_cross_util_request_trigger",
            "triggering_entity_type",
            "triggering_entity_id"
        ),
        Index(
            "ix_cross_util_request_requester",
            "requesting_entity_type",
            "requesting_entity_id"
        ),
        Index("ix_cross_util_request_status", "status"),
        Index("ix_cross_util_request_playbook", "playbook_id", "status"),
    )

    def __repr__(self) -> str:
        return (
            f"<CrossUtilizationRequest("
            f"type={self.type}, "
            f"requesting={self.requesting_entity_type}, "
            f"amount={self.requested_amount}, "
            f"status={self.status}"
            f")>"
        )

    def is_fully_allocated(self) -> bool:
        """Check if request is fully allocated."""
        return self.total_allocated == self.requested_amount

    def has_shortfall(self) -> bool:
        """Check if there's a shortfall in allocation."""
        return self.total_allocated < self.requested_amount

    def has_excess(self) -> bool:
        """Check if there's excess allocation."""
        return self.total_allocated > self.requested_amount

    @property
    def allocation_shortfall(self) -> Decimal:
        """Calculate shortfall amount."""
        return max(Decimal("0"), self.requested_amount - self.total_allocated)

    @property
    def allocation_excess(self) -> Decimal:
        """Calculate excess amount."""
        return max(Decimal("0"), self.total_allocated - self.requested_amount)

