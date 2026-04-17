"""
Approval Matrix Entity

Simplified approval system - stores everything in one table with JSON.

IMPORTANT: All amounts are stored in the account's default currency unit (NOT absolute rupees).
The currency unit is determined by account settings (typically Lacs, Crores, etc.).

Example (for account with currency unit = Lacs):
    {
        "name": "5-10L Budgeted",
        "conditions": {"amount_min": 5, "amount_max": 10},  // In account currency unit (5-10 Lacs)
        "approval_levels": [
            {"level": 1, "business_role_code": "GM", "sla_hours": 24},
            {"level": 2, "business_role_code": "VP", "sla_hours": 48}
        ]
    }
"""

from typing import Optional, List, Dict, Any, TypedDict, Literal
from uuid import UUID
from sqlalchemy import String, Integer, Boolean, Text, ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.dialects.postgresql import UUID as PG_UUID, JSONB

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins import StandardEntityMixin


# ========== Type Definitions ==========

class ApprovalConditions(TypedDict, total=False):
    """
    Type definition for approval matrix conditions.

    Only fields present are checked - flexible matching.

    Common fields:
    - amount_min, amount_max: Amount range matching (whole numbers in account's default currency unit, NOT absolute rupees).
      Matching uses amount_min inclusive and amount_max exclusive, so adjacent bands can use the same integer at the boundary
      (e.g. [0, 10) then [10, 20): a proposal amount of 10 matches only the second band).
    - is_budgeted: Budgeted vs unbudgeted proposals
    - category: Proposal category filter
    - department_id: Department filter
    - priority: Priority filter
    - workflow_type: Type of workflow ("cross_utilization" or "proposal")

    IMPORTANT: All amounts are stored in the account's default currency unit for consistency.
    The currency unit is determined by account settings (typically Lacs, Crores, etc.).

    Examples (for account with currency unit = Lacs):
    - 5 Lacs = 5.0 (NOT 500000)
    - 10 Lacs = 10.0 (NOT 1000000)
    - 1 Crore = 100.0 Lacs (NOT 10000000)
    """
    # Amount Matching (whole units in account's currency unit; amount_max exclusive when matching)
    amount_min: float  # Minimum amount threshold (inclusive)
    amount_max: Optional[float]  # Upper bound (exclusive); omit or null = unlimited

    # Proposal Filters
    category: Literal["budgeted", "unbudgeted"]  # Proposal category filter
    requires_cross_util: bool  # True -> only when cross-utilization enabled, False -> only when not enabled
    cross_util_type: Literal["internal", "external"]  # Optional subtype for cross-util flows
    department_id: str  # Department filter (UUID as string)
    priority: str  # Priority filter


class ApprovalLevel(TypedDict, total=False):
    """
    Type definition for a single approval level.

    Required fields:
    - level: Sequence number (1, 2, 3...)
    - business_role_code: Role code (HOD, VP, EVP, CEO, etc.)

    Optional fields:
    - name: Human-readable step name (e.g., "Source HOD Review")
    - sla_hours: SLA for this approval
    - can_delegate: Can this approver delegate?
    - applies_to: Which approvals this level applies to
    - cross_util_min_amount: Different threshold for cross-util
    - cross_util_max_amount: Different threshold for cross-util

    Data-Driven Workflow Fields (NEW):
    - resolver: Approver resolution strategy ("source", "donors", "strategic")
    - when: Execution condition ("always", "shortfall_exists", "request.type == 'external'")
    - approval_requirement: How many approvers needed ("any" or "all")
    - strategy: Parallel execution config ({"mode": "parallel", "for_each": "...", "require": "all"})
    - description: Step description (shown to users)
    - note: Additional note (for conditional/dynamic steps)
    """
    # Required
    level: int
    business_role_code: str
    business_role_id: str  # UUID reference for the business role

    # Display & Metadata
    name: str  # Step name (e.g., "Source HOD Review", "SPG Allocation")
    description: str  # Step description shown to users

    # SLA & Delegation
    sla_hours: int
    can_delegate: bool
    requires_comments: bool

    # Approver Resolution
    resolver: str  # "source", "donors", "strategic"
    approval_requirement: Literal["any", "all"]  # For multiple users with same role

    # Conditional Execution
    when: str  # "always", "shortfall_exists", "request.type == 'external'"

    # Parallel Execution Strategy
    strategy: Dict[str, Any]  # {"mode": "parallel", "for_each": "donors", "require": "all"}


class ApprovalMatrix(BaseEntity, StandardEntityMixin):
    """
    Defines approval rules: WHEN to apply (conditions) and WHO approves (levels).

    Everything stored as JSON for simplicity - no separate tables needed.

    IMPORTANT: All amounts in conditions are stored in the account's default currency unit (NOT absolute rupees).
    The currency unit is determined by account settings.

    Example (for account with currency unit = Lacs):
        Matrix "5-10L Budgeted":
        - conditions: {amount_min: 5, amount_max: 10, is_budgeted: true}  // In account currency unit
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
        comment="Condition matching rules - amounts in account currency unit (see ApprovalConditions TypedDict)"
    )

    # ========== Approval Sequence (JSON) ==========
    approval_levels: Mapped[List[Dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=False,
        comment="Array of approval levels (see ApprovalLevel TypedDict for structure)"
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
