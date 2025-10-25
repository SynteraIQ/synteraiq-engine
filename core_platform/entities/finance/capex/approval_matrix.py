"""
ApprovalMatrix Entity

Defines approval requirements based on amount ranges.
Each matrix can have multiple sequential approval levels.
"""

from typing import List, Optional
from uuid import UUID
from decimal import Decimal
from sqlalchemy import String, Numeric, Boolean, ForeignKey, Text, Index, CheckConstraint, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins import StandardEntityMixin


class ApprovalMatrix(BaseEntity, StandardEntityMixin):
    """
    Approval matrix defining amount-based approval requirements.

    Each matrix represents an amount range and contains multiple approval levels
    that define the sequential approval chain (e.g., GM → VP → EVP → CEO).

    Example:
        Matrix for ₹5-10L range:
        - Level 1: GM (General Manager)
        - Level 2: VP (Vice President)

    Rules at matrix level apply to the entire amount range.
    """

    __tablename__ = "approval_matrices"

    # Scoping
    account_id: Mapped[UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    workspace_id: Mapped[UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    playbook_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("playbooks.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
        comment="Optional playbook - None means applies to all playbooks in workspace"
    )

    # Amount Range
    min_amount: Mapped[Decimal] = mapped_column(
        Numeric(15, 2),
        nullable=False,
        comment="Minimum amount for this range (inclusive)"
    )

    max_amount: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(15, 2),
        nullable=True,
        comment="Maximum amount for this range (inclusive), NULL = unlimited"
    )

    # Metadata
    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        comment="Display name for this range (e.g., '₹5-10 Lacs')"
    )

    description: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Optional description"
    )

    # Approval Rules (applied at matrix/range level)
    auto_approve_below: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(15, 2),
        nullable=True,
        comment="Auto-approve if amount is below this value (within this range)"
    )

    skip_if_budgeted: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        comment="Skip all approvals if proposal is budgeted in AOP"
    )

    skip_if_recurring: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        comment="Skip all approvals if similar proposal was approved recently"
    )

    # Status
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        comment="Whether this matrix is currently active"
    )

    # Relationships
    levels: Mapped[List["ApprovalLevel"]] = relationship(
        "ApprovalLevel",
        back_populates="matrix",
        cascade="all, delete-orphan",
        order_by="ApprovalLevel.level_order",
        lazy="selectinload"
    )

    # Table constraints
    __table_args__ = (
        # No overlapping ranges within same workspace
        UniqueConstraint(
            "workspace_id", "min_amount", "max_amount",
            name="uq_approval_matrix_workspace_range"
        ),
        # Amount validations
        CheckConstraint(
            "min_amount >= 0",
            name="ck_approval_matrix_positive_min"
        ),
        CheckConstraint(
            "max_amount IS NULL OR max_amount >= min_amount",
            name="ck_approval_matrix_valid_range"
        ),
        # Auto-approve validation
        CheckConstraint(
            "auto_approve_below IS NULL OR auto_approve_below >= min_amount",
            name="ck_approval_matrix_valid_auto_approve"
        ),
        # Indexes
        Index("ix_approval_matrix_workspace_amount", "workspace_id", "min_amount", "max_amount"),
        Index("ix_approval_matrix_active", "workspace_id", "is_active"),
        Index("ix_approval_matrix_playbook", "playbook_id", "is_active"),
    )

    # Helper methods
    def applies_to_amount(self, amount: Decimal) -> bool:
        """Check if this matrix applies to the given amount."""
        if not self.is_active:
            return False

        if amount < self.min_amount:
            return False

        if self.max_amount is not None and amount > self.max_amount:
            return False

        return True

    def should_auto_approve(self, amount: Decimal, is_budgeted: bool = False, is_recurring: bool = False) -> bool:
        """Check if proposal should be auto-approved based on matrix rules."""
        # Check auto-approve amount
        if self.auto_approve_below and amount < self.auto_approve_below:
            return True

        # Check skip conditions
        if self.skip_if_budgeted and is_budgeted:
            return True

        if self.skip_if_recurring and is_recurring:
            return True

        return False

    @property
    def amount_range_display(self) -> str:
        """Human-readable amount range."""
        if self.max_amount:
            return f"₹{self.min_amount:,.0f} - ₹{self.max_amount:,.0f}"
        return f"₹{self.min_amount:,.0f}+"

    @property
    def approval_chain_display(self) -> str:
        """Display approval chain as 'GM → VP → EVP'."""
        if not self.levels:
            return "No approvers"
        return " → ".join([level.role_code.upper() for level in sorted(self.levels, key=lambda l: l.level_order)])

    def __repr__(self) -> str:
        return f"<ApprovalMatrix {self.amount_range_display}: {self.approval_chain_display}>"

