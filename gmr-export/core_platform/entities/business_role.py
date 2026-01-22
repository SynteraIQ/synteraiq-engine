"""
BusinessRole Entity

Defines business responsibilities (e.g., HOD, SPG, CEO) at the account level.
Used by workflows, RoleMap, and ApprovalMatrix to determine who performs which step.
"""

from typing import Optional
from uuid import UUID
from sqlalchemy import String, ForeignKey, Text, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins import StandardEntityMixin


class BusinessRole(BaseEntity, StandardEntityMixin):
    """
    Represents a business responsibility or position in the organization.

    Examples:
    - HOD (Head of Department)
    - SPG (Strategic Planning Group)
    - CEO (Chief Executive Officer)
    - CFO (Chief Financial Officer)

    Can be:
    - Global (playbook_id = None) - applies to all playbooks
    - Playbook-specific (playbook_id set) - specific to one playbook
    """

    __tablename__ = "business_roles"

    # Scoping
    account_id: Mapped[UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        doc="Account this role belongs to"
    )

    playbook_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("playbooks.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
        doc="Optional playbook association - None means global role"
    )

    # Role Identification
    code: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        doc="Unique code for the role (e.g., 'HOD', 'SPG', 'CEO')"
    )

    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        doc="Display name (e.g., 'Head of Department')"
    )

    # Categorization (with defaults - hidden from UI)
    category: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        default="approval",
        doc="Category: 'approval' (for approval workflows) or 'operational'. Defaults to 'approval'."
    )

    scope: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="account",
        server_default="account",
        doc="Scope: 'account' (default), 'workspace', 'department', 'project'"
    )

    # Description
    description: Mapped[Optional[str]] = mapped_column(
        Text,
        doc="Detailed description of the role and its responsibilities"
    )

    # Relationships
    playbook: Mapped[Optional["Playbook"]] = relationship(
        "Playbook",
        lazy="selectin"
    )

    # Indexes
    __table_args__ = (
        # Unique constraint: one code per account/playbook combination
        Index(
            "uq_business_role_code",
            "account_id",
            "code",
            "playbook_id",
            unique=True
        ),
        # Performance indexes
        Index("ix_business_role_account_scope", "account_id", "scope"),
        Index("ix_business_role_playbook", "playbook_id"),
    )

    def __repr__(self) -> str:
        return (
            f"<BusinessRole("
            f"code={self.code}, "
            f"name={self.name}, "
            f"scope={self.scope}, "
            f"playbook_id={self.playbook_id}"
            f")>"
        )

    def is_global(self) -> bool:
        """Check if this is a global role (applies to all playbooks)."""
        return self.playbook_id is None

    def is_playbook_specific(self) -> bool:
        """Check if this is a playbook-specific role."""
        return self.playbook_id is not None

