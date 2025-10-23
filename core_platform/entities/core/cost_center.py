"""
Cost Center Entity

A cost center is a sub-division of a department for more granular budget tracking.
Cost centers allow organizations to track spending at a finer level than departments.

Example:
    Engineering Department
    ├── CC-ENG-001: Hardware Development
    ├── CC-ENG-002: Software Development
    └── CC-ENG-003: QA & Testing
"""

from datetime import datetime
from typing import Optional
from uuid import UUID, uuid4

from sqlalchemy import String, ForeignKey, Integer, Boolean, Index, UniqueConstraint, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core_platform.entities.base import BaseEntity


class CostCenter(BaseEntity):
    """
    Cost Center for granular budget tracking within departments.

    A cost center is a logical subdivision of a department that helps track
    budgets and spending at a more detailed level.

    Attributes:
        code: Unique identifier code (e.g., CC-ENG-001, CC-MFG-002)
        name: Display name (e.g., "Hardware Development", "Cloud Infrastructure")
        description: Detailed description of cost center purpose
        department_id: Parent department (required)
        parent_cost_center_id: Parent cost center for hierarchical structures
        is_active: Whether cost center is currently active
        is_shared: Whether this cost center is shared across departments
        fiscal_year: Fiscal year this cost center is active for (optional)
        sort_order: Display order for UI lists
    """

    __tablename__ = "cost_centers"

    # Identification
    code: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
        comment="Unique cost center code (e.g., CC-ENG-001)"
    )

    name: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
        comment="Display name of the cost center"
    )

    description: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Detailed description of cost center purpose"
    )

    # Relationships
    department_id: Mapped[UUID] = mapped_column(
        ForeignKey("departments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Parent department"
    )

    parent_cost_center_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("cost_centers.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="Parent cost center for hierarchical structures"
    )

    # Configuration
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
        index=True,
        comment="Whether cost center is currently active"
    )

    is_shared: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
        comment="Whether this cost center is shared across departments"
    )

    fiscal_year: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        index=True,
        comment="Fiscal year this cost center is active for (optional)"
    )

    sort_order: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
        comment="Display order for UI lists"
    )

    # Relationships (SQLAlchemy ORM)
    department: Mapped["Department"] = relationship(
        "Department",
        back_populates="cost_centers",
        foreign_keys=[department_id]
    )

    parent_cost_center: Mapped[Optional["CostCenter"]] = relationship(
        "CostCenter",
        remote_side="CostCenter.id",
        back_populates="child_cost_centers",
        foreign_keys=[parent_cost_center_id]
    )

    child_cost_centers: Mapped[list["CostCenter"]] = relationship(
        "CostCenter",
        back_populates="parent_cost_center",
        foreign_keys=[parent_cost_center_id],
        cascade="all, delete-orphan"
    )

    budget_allocations: Mapped[list["BudgetAllocation"]] = relationship(
        "BudgetAllocation",
        back_populates="cost_center_entity",
        foreign_keys="BudgetAllocation.cost_center_id"
    )

    # Table configuration
    __table_args__ = (
        # Unique constraint: code must be unique per account
        UniqueConstraint(
            "account_id",
            "code",
            name="uq_cost_center_code_per_account"
        ),
        # Index for active cost centers by department
        Index(
            "ix_cost_center_active_department",
            "department_id",
            "is_active"
        ),
        # Index for fiscal year filtering
        Index(
            "ix_cost_center_fiscal_year",
            "fiscal_year",
            "is_active"
        ),
        # Index for hierarchy queries
        Index(
            "ix_cost_center_parent",
            "parent_cost_center_id",
            "is_active"
        ),
        {
            "comment": "Cost centers for granular budget tracking within departments"
        }
    )

    def __repr__(self) -> str:
        return f"<CostCenter(code='{self.code}', name='{self.name}', department_id={self.department_id})>"

    @property
    def full_name(self) -> str:
        """Get full display name with code."""
        return f"{self.code} - {self.name}"

    @property
    def hierarchy_path(self) -> str:
        """
        Get hierarchical path (if has parent).

        Returns:
            String like "Parent / Child" or just "Name" if no parent
        """
        if self.parent_cost_center:
            return f"{self.parent_cost_center.name} / {self.name}"
        return self.name

    def is_child_of(self, cost_center_id: UUID) -> bool:
        """Check if this cost center is a child of another."""
        if not self.parent_cost_center_id:
            return False
        if self.parent_cost_center_id == cost_center_id:
            return True
        # Check recursive parent
        if self.parent_cost_center:
            return self.parent_cost_center.is_child_of(cost_center_id)
        return False
