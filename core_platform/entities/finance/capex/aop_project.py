"""
AOP Project Entities

Annual Operating Plan (AOP) project entities for CapEx planning.
"""

import enum
from typing import Optional
from decimal import Decimal
from sqlalchemy import (
    Column, String, Text, ForeignKey, 
    Boolean, DECIMAL, Integer, UniqueConstraint, Index
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from core_platform.entities.core.base import BaseEntity
from core_platform.entities.core.mixins import TenantScopedMixin, WorkspaceScopedMixin, SoftDeleteMixin, VersionedEntityMixin


# Note: ProjectType, ProjectNature, and ProjectStatus are now free text fields
# They accept any string value from Excel uploads without validation
# Common values might include:
# - Type: Any text describing the project type
# - Nature: Any text describing the project nature
# - Status: Any text describing the project status

class ProjectPriority(str, enum.Enum):
    """Project priority levels"""
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class AOPProject(BaseEntity, TenantScopedMixin, WorkspaceScopedMixin, SoftDeleteMixin, VersionedEntityMixin):
    """
    AOP Project entity with Versioning - represents a budgeted project line item.
    
    Versioning:
    - Tracks all budget changes and approvals
    - Each modification creates a new immutable version
    - Maintains complete audit trail of budget adjustments
    
    Contains metadata about a CapEx project and links to multi-year allocations.
    Belongs to a workspace (department/organization).
    """
    __tablename__ = "aop_projects"
    __version_unique_with__ = ['project_no']  # Project number identifies the entity across versions
    __table_args_orig__ = (  # Original constraints, will be merged with version constraints
        # Note: Unique constraint now handled by versioning mixin with version field
        Index("ix_aop_project_status", "status"),
    )
    
    # workspace_id from WorkspaceScopedMixin for organizational hierarchy
    # department field stores the department name as text for display/reporting
    
    # Department Association
    department = Column(String(100), nullable=False)  # Department name as text (kept for backward compatibility)
    department_id = Column(
        UUID(as_uuid=True), 
        ForeignKey('departments.id', ondelete='SET NULL'),
        nullable=True,
        comment="Link to Department entity"
    )
    
    # Project Identification
    project_no = Column(String(50), nullable=False)  # Unique project number
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    
    # Project Classification - Free text fields from Excel
    type = Column(String(100), nullable=False, default="")  # Free text from Excel
    nature = Column(String(100), nullable=False, default="")  # Free text from Excel
    priority = Column(String(50), nullable=False, default=ProjectPriority.MEDIUM.value)
    category = Column(String(100), nullable=True)  # Custom category
    
    # WBS Information
    io_wbs_issued = Column(Boolean, default=False, nullable=False)
    wbs_number = Column(String(100), nullable=True)
    
    # Planning Information
    covered_in_mytp = Column(Boolean, default=False, nullable=False)  # Multi-Year Technology Plan
    
    # Status - Free text field from Excel
    status = Column(String(100), nullable=False, default="draft")  # Free text, defaults to 'draft' for new projects
    
    # Version tracking for uploads (incremental versioning)
    version = Column(Integer, default=1, nullable=False)
    
    # Relationships
    years = relationship(
        "AOPProjectYear",
        back_populates="project",
        cascade="all, delete-orphan",
        order_by="AOPProjectYear.fiscal_year"
    )
    
    capex_proposals = relationship(
        "CapExProposal",
        back_populates="aop_project",
        cascade="all, delete-orphan"
    )
    
    department_entity = relationship(
        "Department",
        foreign_keys=[department_id],
        backref="aop_projects"
    )


class AOPProjectYear(BaseEntity, TenantScopedMixin, SoftDeleteMixin):
    """
    AOP Project Year - represents financial allocation for a specific fiscal year.
    
    Contains planned, actual, and estimated amounts for a project in a given year.
    """
    __tablename__ = "aop_project_years"
    __table_args__ = (
        UniqueConstraint("project_id", "fiscal_year", name="uq_project_year"),
        Index("ix_project_year_fiscal", "fiscal_year"),
    )
    
    # Link to project
    project_id = Column(UUID(as_uuid=True), ForeignKey("aop_projects.id"), nullable=False)
    
    # Fiscal Year
    fiscal_year = Column(Integer, nullable=False)  # e.g., 2025, 2026
    
    # Currency Information
    currency = Column(String(3), nullable=False, default="USD")  # Original currency code
    exchange_rate = Column(DECIMAL(10, 6), nullable=False, default=1.0)  # Rate to base currency
    
    # Amounts in Original Currency
    amount_in_currency = Column(DECIMAL(15, 2), nullable=True)  # Raw amount in original currency
    
    # Amounts in Base Currency (converted)
    amount_in_base = Column(DECIMAL(15, 2), nullable=True)  # Converted to account base currency
    
    # Financial Planning Fields
    planned = Column(DECIMAL(15, 2), nullable=False, default=0)  # Planned budget
    actuals_till_date = Column(DECIMAL(15, 2), nullable=False, default=0)  # Actual spend
    estimate = Column(DECIMAL(15, 2), nullable=False, default=0)  # Estimated remaining
    likely = Column(DECIMAL(15, 2), nullable=False, default=0)  # Likely total
    approved = Column(DECIMAL(15, 2), nullable=False, default=0)  # Approved amount
    
    # Relationships
    project = relationship("AOPProject", back_populates="years")
    
    @property
    def balance(self) -> Decimal:
        """Calculate remaining balance: planned - actuals - estimate"""
        return Decimal(str(self.planned or 0)) - Decimal(str(self.actuals_till_date or 0)) - Decimal(str(self.estimate or 0))
    
    @property
    def computed_base_amount(self) -> Decimal:
        """Compute base amount from currency amount and exchange rate."""
        if self.amount_in_currency and self.exchange_rate:
            return Decimal(str(self.amount_in_currency)) * Decimal(str(self.exchange_rate))
        return Decimal('0')
    
    def validate_currency_conversion(self) -> bool:
        """Validate that currency conversion is properly set."""
        if self.amount_in_currency and not self.exchange_rate:
            raise ValueError("Exchange rate required when amount_in_currency is provided")
        if self.amount_in_currency and self.exchange_rate:
            computed = self.computed_base_amount
            if self.amount_in_base and abs(computed - Decimal(str(self.amount_in_base))) > Decimal('0.01'):
                raise ValueError(f"Amount mismatch: computed {computed} != stored {self.amount_in_base}")
        return True