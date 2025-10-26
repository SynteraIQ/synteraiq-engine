"""
Approval Matrix and Approval Chain Entities

Generic, flexible approval system that works for any customer.

Design:
- ApprovalMatrix: WHEN to apply (conditions + routing)
- ApprovalChain: WHO approves (reusable approval sequences)
- ApprovalLevel: Individual approver in a chain
"""

from typing import Optional, List, Dict, Any
from uuid import UUID
from decimal import Decimal
from sqlalchemy import String, Integer, Boolean, DECIMAL, Text, ForeignKey, Index, UniqueConstraint, CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID as PG_UUID, JSONB

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins import StandardEntityMixin


class ApprovalMatrix(BaseEntity, StandardEntityMixin):
    """
    Defines WHEN an approval chain applies based on conditions.

    Matches proposal attributes to determine which approval chain to use.
    Uses JSON conditions for maximum flexibility.

    Example:
        Matrix 1: ₹5-10L, budgeted → "GM Only" chain
        Matrix 2: ₹5-10L, unbudgeted → "GM + VP" chain
    """

    __tablename__ = "approval_matrices"

    # ========== Scoping ==========
    account_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    workspace_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
        comment="NULL = account-level (applies to all workspaces)"
    )

    playbook_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("playbooks.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
        comment="NULL = applies to all playbooks"
    )

    # ========== Identification ==========
    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        comment="Human-readable name (e.g., 'Budgeted ₹5-10L')"
    )

    description: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Description of when this matrix applies"
    )

    # ========== Matching Conditions (Flexible JSON) ==========
    conditions: Mapped[Dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        comment="""
        Flexible condition matching. Common fields:
        - amount_min: Decimal
        - amount_max: Decimal (null = unlimited)
        - is_budgeted: bool
        - category: str (optional)
        - department_id: UUID (optional)
        - urgency: str (optional)
        - proposal_type: str (optional)

        Only fields present in JSON are checked.
        """
    )

    # ========== Priority ==========
    priority: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=50,
        comment="Higher priority = check first (1-100)"
    )

    # ========== Target Approval Chain ==========
    approval_chain_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("approval_chains.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    # ========== Status ==========
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True
    )

    # ========== Relationships ==========
    chain: Mapped["ApprovalChain"] = relationship(
        "ApprovalChain",
        back_populates="matrices",
        lazy="selectin"
    )

    # ========== Table Constraints ==========
    __table_args__ = (
        Index("ix_approval_matrix_priority", "priority"),
        Index("ix_approval_matrix_active", "is_active"),
        Index("ix_approval_matrix_workspace_active", "workspace_id", "is_active"),
        Index("ix_approval_matrix_conditions", "conditions", postgresql_using="gin"),  # GIN index for JSON queries
    )

    def __repr__(self) -> str:
        return f"<ApprovalMatrix {self.name}: priority={self.priority}>"


class ApprovalChain(BaseEntity, StandardEntityMixin):
    """
    Defines WHO approves (reusable approval sequence).

    A chain is a sequence of approval levels.
    Can be reused across multiple matrices.

    Example:
        Chain "GM + VP":
          - Level 1: GM
          - Level 2: VP
    """

    __tablename__ = "approval_chains"

    # ========== Scoping ==========
    account_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    # ========== Identification ==========
    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        comment="Human-readable name (e.g., 'GM + VP Chain')"
    )

    description: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True
    )

    # ========== Status ==========
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True
    )

    # ========== Relationships ==========
    levels: Mapped[List["ApprovalLevel"]] = relationship(
        "ApprovalLevel",
        back_populates="chain",
        cascade="all, delete-orphan",
        order_by="ApprovalLevel.level_order",
        lazy="selectin"
    )

    matrices: Mapped[List["ApprovalMatrix"]] = relationship(
        "ApprovalMatrix",
        back_populates="chain"
    )

    # ========== Table Constraints ==========
    __table_args__ = (
        UniqueConstraint("account_id", "name", name="uq_approval_chain_name"),
        Index("ix_approval_chain_active", "is_active"),
    )

    def __repr__(self) -> str:
        level_count = len(self.levels) if self.levels else 0
        return f"<ApprovalChain {self.name}: {level_count} levels>"


class ApprovalLevel(BaseEntity, StandardEntityMixin):
    """
    Individual approver within an approval chain.

    Represents one step in a sequential approval process.
    Links to BusinessRole for dynamic user resolution via role mappings.

    Architecture:
        ApprovalLevel → BusinessRole → RoleMap → User

    Example:
        Level 1: business_role_id = GM (resolves to Marketing GM)
        Level 2: business_role_id = VP (resolves to Marketing VP)
    """

    __tablename__ = "approval_levels"

    # ========== Parent Chain ==========
    chain_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("approval_chains.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    # ========== Level Configuration ==========
    level_order: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        comment="Sequential order (1=first, 2=second, etc.)"
    )

    # ========== Business Role Reference (NEW) ==========
    business_role_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("business_roles.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="FK to BusinessRole (GM, VP, EVP, CEO, etc.)"
    )

    # ========== Optional: Level Behavior ==========
    sla_hours: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        comment="SLA for this approval level in hours"
    )

    can_delegate: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        comment="Whether approver can delegate to others"
    )

    is_parallel: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        comment="Future: Allow parallel approval at this level"
    )

    # ========== Relationships ==========
    chain: Mapped["ApprovalChain"] = relationship(
        "ApprovalChain",
        back_populates="levels"
    )

    business_role: Mapped["BusinessRole"] = relationship(
        "BusinessRole",
        foreign_keys=[business_role_id]
    )

    # ========== Table Constraints ==========
    __table_args__ = (
        # Unique level_order per chain
        UniqueConstraint("chain_id", "level_order", name="uq_approval_level_order"),
        # Unique role per chain (can't have GM twice)
        UniqueConstraint("chain_id", "business_role_id", name="uq_approval_level_role"),
        # Valid level order
        CheckConstraint("level_order >= 1 AND level_order <= 20", name="ck_valid_level_order"),
        # Indexes
        Index("ix_approval_level_chain", "chain_id"),
        Index("ix_approval_level_order", "chain_id", "level_order"),
        Index("ix_approval_level_business_role", "business_role_id"),
    )

    def __repr__(self) -> str:
        role_display = self.business_role.code if hasattr(self, 'business_role') and self.business_role else 'unknown'
        return f"<ApprovalLevel L{self.level_order}: {role_display}>"
