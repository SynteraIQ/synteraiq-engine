"""
AOP Project Entities

Annual Operating Plan (AOP) project entities for CapEx planning.
"""

from decimal import Decimal
from typing import Any, List, Optional
from sqlalchemy import (
    Column, String, Text, ForeignKey,
    Boolean, DECIMAL, Integer, UniqueConstraint, Index, CheckConstraint
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship, validates

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins import StandardEntityMixin, WorkspaceEntityMixin
from core_platform.constants import (
    PROPOSAL_PRIORITY_LOW,
    PROPOSAL_PRIORITY_MEDIUM,
    PROPOSAL_PRIORITY_HIGH,
    PROPOSAL_PRIORITY_CRITICAL,
    ProposalPriority,
    validate_value
)


class AOPProject(BaseEntity, WorkspaceEntityMixin):
    """
    AOP Project entity - represents a budgeted project line item.

    Contains metadata about a CapEx project and links to multi-year allocations.
    Belongs to a workspace (department/organization).

    Production Features:
    - Multi-tenant with workspace scoping
    - Soft delete support via WorkspaceEntityMixin
    - Audit trail via BaseEntity (created_by/updated_by)
    - Unique project numbers within account/workspace
    - Multi-year budget allocations
    - Department hierarchical structure support
    - Data validation with check constraints
    """

    # Fields to track in audit log

    __tablename__ = "aop_projects"
    __table_args__ = (
        UniqueConstraint("account_id", "workspace_id", "project_no", name="uq_aop_project_tenant_workspace_no"),
        Index("ix_aop_project_status", "status"),
        Index("ix_aop_projects_project_no", "project_no"),
        Index("ix_aop_projects_account_workspace", "account_id", "workspace_id"),
        Index("ix_aop_projects_department", "department_id"),
        Index("ix_aop_projects_fiscal_year", "fiscal_year"),
        CheckConstraint("fiscal_year IS NULL OR fiscal_year >= 2020", name="ck_aop_project_valid_fiscal_year"),
        CheckConstraint("budget_type IN ('budgeted', 'unbudgeted')", name="ck_aop_project_budget_type"),
    )

    # Department Association
    department_id = Column(
        UUID(as_uuid=True),
        ForeignKey('departments.id', ondelete='SET NULL'),
        nullable=False,
        comment="Link to Department entity"
    )

    # Playbook reference (which playbook's budget rules to use)
    playbook_id = Column(
        UUID(as_uuid=True),
        ForeignKey('playbooks.id', ondelete='CASCADE'),
        nullable=False,
        comment="Playbook that defines budget and approval rules"
    )

    # Project Identification
    project_no = Column(String(50), nullable=False)  # Unique project number
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)

    # Project Classification - Free text fields from Excel
    type = Column(String(100), nullable=False, default="")  # Free text from Excel
    nature = Column(String(100), nullable=False, default="")  # Free text from Excel
    priority = Column(String(50), nullable=False, default=PROPOSAL_PRIORITY_MEDIUM)
    category = Column(String(100), nullable=True)  # Custom category
    location = Column(String(200), nullable=True)  # Project location/site

    # WBS Information
    io_wbs_issued = Column(Boolean, default=False, nullable=False)
    wbs_number = Column(String(100), nullable=True)

    # Planning Information
    covered_in_mytp = Column(Boolean, default=False, nullable=False)  # Multi-Year Technology Plan

    # Status - Free text field from Excel
    status = Column(String(100), nullable=False, default="draft")  # Free text, defaults to 'draft'

    # Fiscal Year for the project
    fiscal_year = Column(Integer, nullable=True)

    # Currency for budget amounts
    currency = Column(String(3), nullable=False, default="INR", comment="Currency code (ISO 4217)")

    # Project Cost (from Excel, optional, for reference only)
    project_cost = Column(
        DECIMAL(15, 2),
        nullable=True,
        comment="Original project cost from Excel (optional, for reference only). Total budget is always calculated from sum of planned amounts in year allocations."
    )

    # Total Budget (persistent field - sum of all years.planned, auto-updated when years change)
    total_budget = Column(
        DECIMAL(15, 2),
        nullable=False,
        default=0,
        server_default='0',
        comment="Total budget across all years (sum of planned amounts). Auto-calculated when years change, but can be manually updated. Stored for performance (avoids computing sum on every query)."
    )

    # Budget type: budgeted (AOP-planned) or unbudgeted (for unbudgeted proposals; per-FY planned is not forced to zero)
    budget_type = Column(
        String(20),
        nullable=False,
        default="budgeted",
        server_default="budgeted",
        comment="Budgeted or Unbudgeted project"
    )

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
    def validate_project_no(self, key, value) -> Any:
        """Ensure project number is not empty and properly formatted"""
        if not value or not value.strip():
            raise ValueError("Project number cannot be empty")
        return value.strip().upper()

    @validates('priority')
    def validate_priority(self, key, value) -> Any:
        """Validate priority is within allowed values"""
        # ProposalPriority is a Literal type, get valid values using get_args
        from typing import get_args
        valid_priorities = get_args(ProposalPriority) if ProposalPriority else []

        if value and valid_priorities and value not in valid_priorities:
            # Allow custom priorities but log warning
            import logging
            logging.warning(f"Non-standard priority value: {value}")
        return value

    @validates('fiscal_year')
    def validate_fiscal_year(self, key, value) -> Any:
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

    def _calculate_total_budget_from_years(self) -> Decimal:
        """Calculate total budget from years (used internally to update persistent field)"""
        if self.years:
            return sum(Decimal(str(year.planned or 0)) for year in self.years)
        return Decimal('0')

    @property
    def total_budget_property(self) -> Decimal:
        """
        Get total budget - returns persistent field if available, otherwise calculates from years.

        NOTE: This property is kept for backward compatibility. The persistent `total_budget`
        column should be used for queries. This property ensures consistency if the persistent
        field is not yet updated.
        """
        # If persistent field exists and is set, use it (faster)
        if hasattr(self, 'total_budget') and self.total_budget is not None:
            return Decimal(str(self.total_budget))
        # Fallback: calculate from years (for backward compatibility)
        return self._calculate_total_budget_from_years()

    @property
    def total_actuals(self) -> Decimal:
        """Calculate total actuals across all years"""
        if self.years:
            return sum(Decimal(str(year.actuals_till_date or 0)) for year in self.years)
        return Decimal('0')

    @property
    def budget_utilization(self) -> float:
        """Calculate budget utilization percentage"""
        total_budget_value = self.total_budget_property
        if total_budget_value > 0:
            return float(self.total_actuals / total_budget_value * 100)
        return 0.0

    def get_year_allocation(self, fiscal_year: int) -> Optional['AOPProjectYear']:
        """Get allocation for a specific fiscal year"""
        if self.years:
            for year in self.years:
                if year.fiscal_year == fiscal_year:
                    return year
        return None

    def __repr__(self) -> Any:
        return f"<AOPProject(project_no={self.project_no}, name={self.name}, status={self.status})>"


class AOPProjectYear(BaseEntity, StandardEntityMixin):
    """
    AOP Project Year - represents financial allocation for a specific fiscal year.

    Contains planned, actual, and estimated amounts for a project in a given year.

    Production Features:
    - Financial planning fields with balance calculation
    - Audit trail for budget changes
    - Data integrity with check constraints
    - Multi-year budget tracking
    """

    # Fields to track in audit log

    __tablename__ = "aop_project_years"
    __table_args__ = (
        UniqueConstraint("project_id", "fiscal_year", name="uq_project_year"),
        Index("ix_project_year_fiscal", "fiscal_year"),
        Index("ix_project_year_project", "project_id"),
        CheckConstraint("fiscal_year >= 2020 AND fiscal_year <= 2100", name="ck_project_year_valid_fiscal"),
        CheckConstraint("planned >= 0", name="ck_project_year_non_negative_planned"),
        CheckConstraint("actuals_till_date >= 0", name="ck_project_year_non_negative_actuals"),
    )

    # Link to project
    project_id = Column(UUID(as_uuid=True), ForeignKey("aop_projects.id"), nullable=False)

    # Fiscal Year
    fiscal_year = Column(Integer, nullable=False)  # e.g., 2025, 2026

    # Financial Planning Fields (stored as absolute values in base currency)
    # Upload unit: Lakhs (L) - converted to absolute on upload
    # Display: Backend provides in L/Cr via properties
    planned = Column(DECIMAL(15, 2), nullable=False, default=0, comment="Planned budget (absolute value in ₹)")
    actuals_till_date = Column(DECIMAL(15, 2), nullable=False, default=0, comment="Actual spend (absolute value in ₹)")
    estimate = Column(DECIMAL(15, 2), nullable=False, default=0, comment="Estimated remaining (absolute value in ₹)")
    likely = Column(DECIMAL(15, 2), nullable=False, default=0, comment="Likely total (absolute value in ₹)")
    approved = Column(DECIMAL(15, 2), nullable=False, default=0, comment="Approved amount for HISTORICAL YEARS ONLY (FY ≤ 2025). For current/future years, use 'planned'. (absolute value in ₹)")

    # Budget Tracking Fields - SOURCE OF TRUTH
    # These values are updated directly by BudgetMutationService when proposals are submitted/approved/rejected
    # Initial values may come from Excel upload (e.g., "Previously Approved Value for FY...")
    # Workflow updates: reserved_amount increases on submit, converts to allocated_amount on approval
    allocated_amount = Column(DECIMAL(15, 2), nullable=False, default=0, comment="Amount allocated to approved proposals. SOURCE OF TRUTH - updated by workflow when proposals are approved.")
    reserved_amount = Column(DECIMAL(15, 2), nullable=False, default=0, comment="Amount reserved by pending proposals. SOURCE OF TRUTH - updated by workflow when proposals are submitted/rejected.")

    # Upload metadata
    upload_unit = Column(String(10), nullable=False, default='L', comment="Unit used during upload: lakhs/crores (INR) or absolute (USD/EUR/GBP) - derived from account currency")

    # Relationships
    project = relationship("AOPProject", back_populates="years")

    @property
    def balance(self) -> Decimal:
        """Calculate remaining balance: planned - actuals - estimate"""
        return Decimal(str(self.planned or 0)) - Decimal(str(self.actuals_till_date or 0)) - Decimal(str(self.estimate or 0))

    @property
    def available_amount(self) -> Decimal:
        """Calculate available budget for new proposals: planned - allocated - reserved.

        Note: actuals_till_date is excluded - actual spending does not block new allocations.
        Actuals are tracked separately for reporting purposes.
        """
        return (
            Decimal(str(self.planned or 0))
            - Decimal(str(self.allocated_amount or 0))
            - Decimal(str(self.reserved_amount or 0))
        )

    # ========== Validations ==========
    @validates('fiscal_year')
    def validate_fiscal_year(self, key, value) -> Any:
        """Validate fiscal year is reasonable"""
        if value < 2020 or value > 2100:
            raise ValueError(f"Invalid fiscal year: {value}")
        return value

    @validates('planned', 'actuals_till_date', 'estimate', 'likely', 'approved')
    def validate_amounts(self, key, value) -> Any:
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
        planned_value = Decimal(str(self.planned or 0))
        if planned_value > 0:
            return float((self.variance / planned_value) * 100)
        return 0.0

    @property
    def is_over_budget(self) -> bool:
        """Check if actuals exceed planned budget"""
        actuals = Decimal(str(self.actuals_till_date or 0))
        planned = Decimal(str(self.planned or 0))
        return actuals > planned

    def __repr__(self) -> Any:
        return f"<AOPProjectYear(fiscal_year={self.fiscal_year}, planned={self.planned})>"
