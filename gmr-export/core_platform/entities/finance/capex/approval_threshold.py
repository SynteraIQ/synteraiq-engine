"""
⚠️ DEPRECATED: Approval Threshold Entity

THIS ENTITY IS DEPRECATED AND SHOULD NOT BE USED IN NEW CODE.
Use ApprovalMatrix instead (core_platform.entities.finance.capex.approval_matrix).

Kept for database migration history and backward compatibility only.
The approval_thresholds table still exists in the database but is no longer
actively used by the application.

Legacy Description:
Configures amount-based approval routing for CapEx proposals.
Each workspace can define thresholds that determine approval requirements.
"""

from decimal import Decimal
from typing import Any, Optional
from sqlalchemy import (
    Column, String, DECIMAL, Integer, Boolean,
    Index, CheckConstraint, UniqueConstraint, ForeignKey
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import validates, relationship

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins import WorkspaceEntityMixin


class ApprovalThreshold(BaseEntity, WorkspaceEntityMixin):
    """
    ⚠️ DEPRECATED: Use ApprovalMatrix instead.

    This entity is kept for database migration history only.
    DO NOT use in new code.

    Replacement: core_platform.entities.finance.capex.approval_matrix.ApprovalMatrix

    Legacy Description:
    Configures approval requirements based on proposal amounts.
    Each workspace (department) can define approval thresholds that determine
    which roles need to approve proposals based on amount ranges.
    """

    __tablename__ = "approval_thresholds"
    __table_args__ = (
        # Ensure no overlapping ranges within same workspace
        UniqueConstraint("workspace_id", "min_amount", "max_amount",
                        name="uq_threshold_workspace_range"),
        # Ensure approval_level is unique per workspace (no duplicate levels)
        UniqueConstraint("workspace_id", "approval_level",
                        name="uq_threshold_workspace_level"),
        # Data integrity constraints
        CheckConstraint("min_amount >= 0",
                       name="ck_threshold_positive_min"),
        CheckConstraint("max_amount IS NULL OR max_amount >= min_amount",
                       name="ck_threshold_valid_range"),
        CheckConstraint("approval_level > 0 AND approval_level <= 10",
                       name="ck_threshold_valid_level"),
        # Indexes for performance
        Index("ix_threshold_workspace_amount", "workspace_id", "min_amount", "max_amount"),
        Index("ix_threshold_active", "is_active"),
        Index("ix_threshold_workspace_active", "workspace_id", "is_active"),
    )

    # ========== Playbook Reference (Optional) ==========
    playbook_id = Column(
        UUID(as_uuid=True),
        ForeignKey('playbooks.id', ondelete='CASCADE'),
        nullable=True,
        comment="Optional playbook - None means applies to all playbooks in workspace"
    )

    # ========== Amount Range Configuration ==========
    min_amount = Column(
        DECIMAL(15, 2),
        nullable=False,
        comment="Minimum amount for this threshold (inclusive)"
    )

    max_amount = Column(
        DECIMAL(15, 2),
        nullable=True,  # NULL means no upper limit
        comment="Maximum amount for this threshold (inclusive), NULL = unlimited"
    )

    # ========== Approval Requirements ==========
    approval_role = Column(
        String(50),
        nullable=False,
        comment="Role required for approval: manager, director, vp, cfo, board"
    )

    approval_level = Column(
        Integer,
        nullable=False,
        comment="Sequence order for approvals (1=first, 2=second, etc.)"
    )

    approval_title = Column(
        String(100),
        nullable=False,
        comment="Display title for approval step (e.g., 'Department Manager Approval')"
    )


    # ========== Auto-Approval Rules ==========
    auto_approve_below = Column(
        DECIMAL(15, 2),
        nullable=True,
        comment="Auto-approve if amount is below this value"
    )

    skip_if_budgeted = Column(
        Boolean,
        nullable=False,
        default=False,
        comment="Skip this approval if proposal is budgeted in AOP"
    )

    skip_if_recurring = Column(
        Boolean,
        nullable=False,
        default=False,
        comment="Skip if similar proposal was approved recently"
    )


    # ========== Status ==========
    is_active = Column(
        Boolean,
        nullable=False,
        default=True,
        comment="Whether this threshold is currently active"
    )


    # ========== Metadata ==========
    description = Column(
        String(500),
        nullable=True,
        comment="Description of this approval level"
    )

    # ========== Validations ==========
    @validates('approval_role')
    def validate_approval_role(self, key, value) -> Any:
        """Validate approval role is from allowed set"""
        allowed_roles = [
            'manager', 'director', 'vp', 'cfo', 'ceo',
            'board', 'finance', 'controller', 'legal',
            'procurement', 'it_head', 'custom'
        ]
        if value and value.lower() not in allowed_roles:
            # Allow custom roles but log warning
            import logging
            logging.warning(f"Non-standard approval role: {value}")
        return value.lower() if value else value

    @validates('min_amount', 'max_amount', 'auto_approve_below')
    def validate_amounts(self, key, value) -> Any:
        """Ensure amounts are non-negative"""
        if value is not None and value < 0:
            raise ValueError(f"{key} must be non-negative")
        return value


    @validates('approval_level')
    def validate_level(self, key, value) -> Any:
        """Ensure approval level is within valid range"""
        if value < 1 or value > 10:
            raise ValueError("Approval level must be between 1 and 10")
        return value

    # ========== Helper Methods ==========
    def applies_to_amount(self, amount: Decimal) -> bool:
        """
        Check if this threshold applies to the given amount.

        Args:
            amount: The proposal amount to check

        Returns:
            True if amount falls within this threshold's range
        """
        if not self.is_active:
            return False

        min_amount = Decimal(str(self.min_amount or 0))
        if amount < min_amount:
            return False

        if self.max_amount is not None:
            max_amount = Decimal(str(self.max_amount))
            if amount > max_amount:
                return False

        return True

    def should_auto_approve(self, amount: Decimal, is_budgeted: bool, is_recurring: bool = False) -> bool:
        """
        Check if this threshold should auto-approve based on conditions.

        Args:
            amount: The proposal amount
            is_budgeted: Whether proposal is in AOP
            is_recurring: Whether this is a recurring expense

        Returns:
            True if should auto-approve
        """
        # Check auto-approve amount threshold
        if self.auto_approve_below:
            auto_approve_limit = Decimal(str(self.auto_approve_below))
            if amount < auto_approve_limit:
                return True

        # Check skip conditions
        if self.skip_if_budgeted and is_budgeted:
            return True

        if self.skip_if_recurring and is_recurring:
            return True

        return False


    @property
    def amount_range_display(self) -> str:
        """Get human-readable amount range"""
        if self.max_amount:
            return f"${self.min_amount:,.2f} - ${self.max_amount:,.2f}"
        return f"${self.min_amount:,.2f}+"

    @property
    def is_final_approval(self) -> bool:
        """Check if this is typically the final approval level"""
        return self.approval_role in ['board', 'ceo'] or self.approval_level >= 5

    def __repr__(self) -> Any:
        range_str = self.amount_range_display
        return f"<ApprovalThreshold {range_str}: {self.approval_role} (level {self.approval_level})>"
