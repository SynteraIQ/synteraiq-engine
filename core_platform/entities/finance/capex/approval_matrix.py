"""
Approval Matrix Entity

Simplified approval system - stores everything in one table with JSON.

Example:
    {
        "name": "5-10L Budgeted",
        "conditions": {"amount_min": 500001, "amount_max": 1000000},
        "approval_levels": [
            {"level": 1, "business_role_code": "GM", "sla_hours": 24},
            {"level": 2, "business_role_code": "VP", "sla_hours": 48}
        ]
    }
"""

from typing import Optional, List, Dict, Any
from uuid import UUID
from sqlalchemy import String, Integer, Boolean, Text, ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.dialects.postgresql import UUID as PG_UUID, JSONB

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins import StandardEntityMixin


class ApprovalMatrix(BaseEntity, StandardEntityMixin):
    """
    Defines approval rules: WHEN to apply (conditions) and WHO approves (levels).

    Everything stored as JSON for simplicity - no separate tables needed.

    Example:
        Matrix "5-10L Budgeted":
        - conditions: {amount_min: 500001, amount_max: 1000000, is_budgeted: true}
        - approval_levels: [{level: 1, role: "GM"}, {level: 2, role: "VP"}]
    """

    __tablename__ = "approval_matrices"

    # ========== Scoping ==========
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
        comment="Human-readable name (e.g., '5-10L Budgeted')"
    )

    description: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Description of when this matrix applies"
    )

    # ========== Matching Conditions (JSON) ==========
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

        Only fields present in JSON are checked.
        """
    )

    # ========== Approval Sequence (JSON) ==========
    approval_levels: Mapped[List[Dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=False,
        comment="""
        Store approval sequence directly as JSON array:
        [
          {
            level: 1, 
            business_role_code: "GM", 
            sla_hours: 24, 
            can_delegate: false,
            applies_to: "both",  # "both", "proposal_only", "cross_util_only"
            cross_util_min_amount: null,  # Optional: different threshold for cross-util
            cross_util_max_amount: null
          },
          {
            level: 2, 
            business_role_code: "VP", 
            sla_hours: 48, 
            can_delegate: true,
            applies_to: "proposal_only"  # VP only for proposals, not cross-util
          }
        ]

        New fields for cross-utilization:
        - applies_to: Which approvals this level applies to
        - cross_util_min_amount: Optional different threshold for cross-util
        - cross_util_max_amount: Optional different threshold for cross-util
        """
    )

    # ========== Priority ==========
    priority: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=50,
        comment="Higher priority = check first (1-100)"
    )

    # ========== Status ==========
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True
    )

    # ========== Table Constraints ==========
    __table_args__ = (
        Index("ix_approval_matrix_priority", "priority"),
        Index("ix_approval_matrix_active", "is_active"),
        Index("ix_approval_matrix_workspace_active", "workspace_id", "is_active"),
        Index("ix_approval_matrix_playbook", "playbook_id"),
        Index("ix_approval_matrix_conditions", "conditions", postgresql_using="gin"),
    )

    def __repr__(self) -> str:
        return f"<ApprovalMatrix {self.name}: priority={self.priority}, levels={len(self.approval_levels or [])}>"
