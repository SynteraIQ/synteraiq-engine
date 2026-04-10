"""
RoleMap Entity

Defines who currently holds each BusinessRole, optionally scoped to workspace, department, and playbook.
Enables workflows to dynamically route approvals and tasks.
"""

from typing import Optional
from uuid import UUID
from datetime import datetime
from sqlalchemy import String, ForeignKey, Boolean, DateTime, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins import StandardEntityMixin


class RoleMap(BaseEntity, StandardEntityMixin):
    """
    Maps BusinessRoles to Users in specific contexts.

    Examples:
    - Neha is HOD for CapEx in IT department at Airports workspace
    - John is HOD for HR in IT department at Airports workspace
    - Manish is SPG for CapEx across all workspaces

    Hierarchy of matching (most specific to least specific):
    1. account + workspace + department + playbook + role
    2. account + workspace + playbook + role
    3. account + playbook + role
    4. account + role (global)

    Product policy (typical): department-scoped roles (e.g. HOD) should set
    ``department_id`` on the RoleMap row; account-wide approvers (e.g. SPG, CEO)
    may use ``department_id`` NULL. Data reads use DepartmentMembership via
    ``resolve_department_access``; approval actions use WorkflowPermissionResolver.
    """

    __tablename__ = "role_maps"

    # Scoping
    account_id: Mapped[UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        doc="Account this mapping belongs to"
    )

    workspace_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
        doc="Optional workspace scope - None means all workspaces"
    )

    department_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("departments.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
        doc="Optional department scope - None means all departments"
    )

    playbook_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("playbooks.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
        doc="Optional playbook scope - None means all playbooks"
    )

    # Role Assignment
    business_role_id: Mapped[UUID] = mapped_column(
        ForeignKey("business_roles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        doc="BusinessRole being assigned"
    )

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        doc="User assigned to this role"
    )

    # Time Bounds
    valid_from: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        doc="When this assignment becomes effective"
    )

    valid_to: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        doc="When this assignment expires"
    )

    # Priority
    is_primary: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        doc="Primary assignment for this role (for fallback)"
    )

    # Notes
    notes: Mapped[Optional[str]] = mapped_column(
        String(500),
        doc="Additional notes about this assignment"
    )

    # Relationships
    business_role: Mapped["BusinessRole"] = relationship(
        "BusinessRole",
        lazy="selectin"
    )

    user: Mapped["User"] = relationship(
        "User",
        foreign_keys=[user_id],
        lazy="selectin"
    )

    workspace: Mapped[Optional["Workspace"]] = relationship(
        "Workspace",
        lazy="selectin"
    )

    department: Mapped[Optional["Department"]] = relationship(
        "Department",
        lazy="selectin"
    )

    playbook: Mapped[Optional["Playbook"]] = relationship(
        "Playbook",
        lazy="selectin"
    )

    # Indexes
    __table_args__ = (
        # Unique constraint: one primary mapping per context
        Index(
            "uq_role_map_primary",
            "account_id",
            "business_role_id",
            "workspace_id",
            "department_id",
            "playbook_id",
            "is_primary",
            unique=True,
            postgresql_where="is_primary = true"
        ),
        # Performance indexes for role resolution
        Index(
            "ix_role_map_resolution",
            "account_id",
            "business_role_id",
            "workspace_id",
            "department_id",
            "playbook_id",
            "is_primary"
        ),
        Index("ix_role_map_user", "user_id"),
        Index("ix_role_map_validity", "valid_from", "valid_to"),
    )

    def __repr__(self) -> str:
        return (
            f"<RoleMap("
            f"role={self.business_role_id}, "
            f"user={self.user_id}, "
            f"workspace={self.workspace_id}, "
            f"department={self.department_id}, "
            f"playbook={self.playbook_id}"
            f")>"
        )

    def is_valid_at(self, check_time: Optional[datetime] = None) -> bool:
        """Check if this assignment is valid at a given time."""
        if check_time is None:
            check_time = datetime.utcnow()

        if self.valid_from and check_time < self.valid_from:
            return False

        if self.valid_to and check_time > self.valid_to:
            return False

        return True

    def is_active(self) -> bool:
        """Check if this assignment is currently active."""
        return self.is_valid_at()

