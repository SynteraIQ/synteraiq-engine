"""
AOP Project Entities

Annual Operating Plan (AOP) project entities for CapEx planning.
"""

import enum
from decimal import Decimal
from typing import Optional, List
from sqlalchemy import (
    Column, String, Text, ForeignKey, 
    Boolean, DECIMAL, Integer, UniqueConstraint, Index, CheckConstraint
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship, validates

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins import StandardEntityMixin, WorkspaceEntityMixin, AuditMixin


class ProjectPriority(str, enum.Enum):
    """Project priority levels"""
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class AOPProject(BaseEntity, WorkspaceEntityMixin, AuditMixin):
    """
    AOP Project entity - represents a budgeted project line item.
    
    Contains metadata about a CapEx project and links to multi-year allocations.
    Belongs to a workspace (department/organization).
    
    Production Features:
    - Multi-tenant with workspace scoping
    - Soft delete support via WorkspaceEntityMixin
    - Audit trail via BaseEntity (created_by/updated_by)
    - Unique project numbers within account/workspace
    - Currency-agnostic with multi-year allocations
    - Department hierarchical structure support
    - Data validation with check constraints
    """
    
    # Fields to track in audit log
    __audit_fields__ = ['name', 'status', 'priority', 'department', 'wbs_number', 'fiscal_year']
    
    __tablename__ = "aop_projects"
    __table_args__ = (
        UniqueConstraint("account_id", "workspace_id", "project_no", name="uq_aop_project_tenant_workspace_no"),
        Index("ix_aop_project_status", "status"),
        Index("ix_aop_projects_project_no", "project_no"),
        Index("ix_aop_projects_account_workspace", "account_id", "workspace_id"),
        Index("ix_aop_projects_department", "department_id"),
        Index("ix_aop_projects_fiscal_year", "fiscal_year"),
        CheckConstraint("fiscal_year IS NULL OR fiscal_year >= 2020", name="ck_aop_project_valid_fiscal_year"),
    )
    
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
    status = Column(String(100), nullable=False, default="draft")  # Free text, defaults to 'draft'
    
    # Fiscal Year for the project
    fiscal_year = Column(Integer, nullable=True)
    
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
    
    # ========== Validations ==========
    @validates('project_no')
    def validate_project_no(self, key, value):
        """Ensure project number is not empty and properly formatted"""
        if not value or not value.strip():
            raise ValueError("Project number cannot be empty")
        return value.strip().upper()
    
    @validates('priority')
    def validate_priority(self, key, value):
        """Validate priority is within allowed values"""
        if value and value not in [p.value for p in ProjectPriority]:
            # Allow custom priorities but log warning
            import logging
            logging.warning(f"Non-standard priority value: {value}")
        return value
    
    @validates('fiscal_year')
    def validate_fiscal_year(self, key, value):
        """Validate fiscal year is reasonable"""
        if value is not None:
            if value < 2020 or value > 2100:
                raise ValueError(f"Invalid fiscal year: {value}")
        return value
    
    # ========== Properties ==========
    @property
    def is_active(self) -> bool:
        """Check if project is active based on status"""
        return self.status not in ['cancelled', 'completed', 'archived']
    
    @property
    def has_wbs(self) -> bool:
        """Check if project has WBS number assigned"""
        return bool(self.io_wbs_issued and self.wbs_number)
    
    @property
    def total_budget(self) -> Decimal:
        """Calculate total budget across all years"""
        if self.years:
            return sum(Decimal(str(year.planned or 0)) for year in self.years)
        return Decimal('0')
    
    @property
    def total_actuals(self) -> Decimal:
        """Calculate total actuals across all years"""
        if self.years:
            return sum(Decimal(str(year.actuals_till_date or 0)) for year in self.years)
        return Decimal('0')
    
    @property
    def budget_utilization(self) -> float:
        """Calculate budget utilization percentage"""
        if self.total_budget > 0:
            return float(self.total_actuals / self.total_budget * 100)
        return 0.0
    
    def get_year_allocation(self, fiscal_year: int) -> Optional['AOPProjectYear']:
        """Get allocation for a specific fiscal year"""
        if self.years:
            for year in self.years:
                if year.fiscal_year == fiscal_year:
                    return year
        return None
    
    def __repr__(self):
        return f"<AOPProject(project_no={self.project_no}, name={self.name}, status={self.status})>"


class AOPProjectYear(BaseEntity, StandardEntityMixin, AuditMixin):
    """
    AOP Project Year - represents financial allocation for a specific fiscal year.
    
    Contains planned, actual, and estimated amounts for a project in a given year.
    
    Production Features:
    - Multi-currency support with exchange rates
    - Automatic currency conversion validation
    - Financial planning fields with balance calculation
    - Audit trail for budget changes
    - Data integrity with check constraints
    """
    
    # Fields to track in audit log
    __audit_fields__ = ['planned', 'actuals_till_date', 'estimate', 'approved', 'currency', 'exchange_rate']
    
    __tablename__ = "aop_project_years"
    __table_args__ = (
        UniqueConstraint("project_id", "fiscal_year", name="uq_project_year"),
        Index("ix_project_year_fiscal", "fiscal_year"),
        Index("ix_project_year_project", "project_id"),
        Index("ix_project_year_currency", "currency"),
        CheckConstraint("fiscal_year >= 2020 AND fiscal_year <= 2100", name="ck_project_year_valid_fiscal"),
        CheckConstraint("exchange_rate > 0", name="ck_project_year_positive_exchange_rate"),
        CheckConstraint("planned >= 0", name="ck_project_year_non_negative_planned"),
        CheckConstraint("actuals_till_date >= 0", name="ck_project_year_non_negative_actuals"),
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
    
    # ========== Validations ==========
    @validates('fiscal_year')
    def validate_fiscal_year(self, key, value):
        """Validate fiscal year is reasonable"""
        if value < 2020 or value > 2100:
            raise ValueError(f"Invalid fiscal year: {value}")
        return value
    
    @validates('currency')
    def validate_currency(self, key, value):
        """Validate currency code is 3 characters"""
        if value and len(value) != 3:
            raise ValueError(f"Currency code must be 3 characters: {value}")
        return value.upper() if value else value
    
    @validates('exchange_rate')
    def validate_exchange_rate(self, key, value):
        """Ensure exchange rate is positive"""
        if value is not None and value <= 0:
            raise ValueError("Exchange rate must be positive")
        return value
    
    @validates('planned', 'actuals_till_date', 'estimate', 'likely', 'approved')
    def validate_amounts(self, key, value):
        """Ensure amounts are non-negative"""
        if value is not None and value < 0:
            raise ValueError(f"{key} cannot be negative")
        return value
    
    # ========== Properties ==========
    @property
    def variance(self) -> Decimal:
        """Calculate variance between planned and actuals"""
        return Decimal(str(self.planned or 0)) - Decimal(str(self.actuals_till_date or 0))
    
    @property
    def variance_percentage(self) -> float:
        """Calculate variance percentage"""
        if self.planned and self.planned > 0:
            return float(self.variance / Decimal(str(self.planned)) * 100)
        return 0.0
    
    @property
    def is_over_budget(self) -> bool:
        """Check if actuals exceed planned budget"""
        return self.actuals_till_date > self.planned if self.planned else False
    
    def __repr__(self):
        return f"<AOPProjectYear(fiscal_year={self.fiscal_year}, planned={self.planned}, currency={self.currency})>"