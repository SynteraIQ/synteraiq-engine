"""
Department Entity

Represents organizational departments within an account.
Departments are used to organize workspaces and projects.
"""

from sqlalchemy import (
    Column, String, Text, ForeignKey,
    Boolean, Index, UniqueConstraint
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from ..base import BaseEntity
from ..mixins import StandardEntityMixin, AuditMixin
from typing import Any


class Department(BaseEntity, StandardEntityMixin, AuditMixin):
    """
    Department Entity

    Represents a department or organizational unit within an account.
    Used for organizing projects, budgets, and approvals.
    """

    __tablename__ = "departments"
    __table_args__ = (
        UniqueConstraint("account_id", "code", name="uq_department_account_code"),
        Index("ix_department_account_id", "account_id"),
        Index("ix_department_is_active", "is_active"),
        Index("ix_department_parent", "parent_id"),
        Index("ix_department_workspace", "workspace_id"),
    )

    # Department Identification
    code = Column(
        String(50),
        nullable=False,
        comment="Unique department code within account"
    )

    name = Column(
        String(255),
        nullable=False,
        comment="Department name"
    )

    description = Column(
        Text,
        nullable=True,
        comment="Department description"
    )

    # Hierarchical Structure
    parent_id = Column(
        UUID(as_uuid=True),
        ForeignKey('departments.id', ondelete='SET NULL'),
        nullable=True,
        comment="Parent department for hierarchical structure"
    )

    # Organization/Workspace (for data isolation)
    workspace_id = Column(
        UUID(as_uuid=True),
        ForeignKey('workspaces.id', ondelete='SET NULL'),
        nullable=True,
        comment="Optional workspace/organization for data isolation"
    )

    # Department Head/Manager
    manager_id = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'),
        nullable=True,
        comment="Department manager/head"
    )

    # Cost Center Information
    cost_center = Column(
        String(50),
        nullable=True,
        comment="Cost center code for financial tracking"
    )

    # Budget Information
    annual_budget = Column(
        String(50),
        nullable=True,
        comment="Annual budget allocation (stored as string for flexibility)"
    )

    currency = Column(
        String(3),
        nullable=False,
        default="USD",
        comment="Default currency for department"
    )

    # Status
    is_active = Column(
        Boolean,
        nullable=False,
        default=True,
        comment="Whether department is active"
    )

    # Contact Information
    email = Column(
        String(255),
        nullable=True,
        comment="Department contact email"
    )

    phone = Column(
        String(50),
        nullable=True,
        comment="Department contact phone"
    )

    # Location
    location = Column(
        String(255),
        nullable=True,
        comment="Physical location of department"
    )

    # Additional Info
    meta_data = Column(
        "metadata",
        Text,
        nullable=True,
        comment="Additional department metadata in JSON format"
    )

    # Relationships
    parent = relationship(
        "Department",
        remote_side="Department.id",
        backref="children"
    )

    workspace = relationship(
        "Workspace",
        foreign_keys=[workspace_id]
    )

    manager = relationship(
        "User",
        foreign_keys=[manager_id]
    )

    # Many-to-many relationship with users through DepartmentMembership
    memberships = relationship(
        "DepartmentMembership",
        back_populates="department",
        cascade="all, delete-orphan",
        foreign_keys="DepartmentMembership.department_id"
    )

    @property
    def full_path(self) -> str:
        """Get full hierarchical path of department"""
        if self.parent:
            return f"{self.parent.full_path} > {self.name}"
        return self.name

    @property
    def level(self) -> int:
        """Get hierarchical level of department (0 for root)"""
        if self.parent:
            return self.parent.level + 1
        return 0

    def __repr__(self) -> Any:
        return f"<Department(code={self.code}, name={self.name})>"
