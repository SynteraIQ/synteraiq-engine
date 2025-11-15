"""
AOP Project Year View Entity

This view provides aop_project_years data with computed budget fields
from budget_allocations (single source of truth).

View Schema:
- All aop_project_years columns
- reserved_amount: Computed from SUM(budget_allocations.reserved) where entity_type='CapExProposal'
- allocated_amount: Computed from SUM(budget_allocations.allocated_amount)
- available_amount: Computed as planned - allocated - reserved - actuals
- original_reserved_amount: Original value from aop_project_years table (for validation)
- original_allocated_amount: Original value from aop_project_years table (for validation)

Usage:
    # Query the view instead of aop_project_years table
    project_year = await session.execute(
        select(AOPProjectYearView)
        .where(
            AOPProjectYearView.project_id == project_id,
            AOPProjectYearView.fiscal_year == fiscal_year
        )
    )

Migration: 983538b9bdbf_add_budget_allocations_performance_indexes.py
"""

from decimal import Decimal
from uuid import UUID
from sqlalchemy import Column, Integer, String, DECIMAL, TIMESTAMP, ForeignKey
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from core_platform.db.base import Base


class AOPProjectYearView(Base):
    """
    SQLAlchemy mapping for aop_project_years_with_budget VIEW.

    This is a read-only view that computes budget fields from budget_allocations.
    DO NOT use this for INSERT/UPDATE operations - use AOPProjectYear entity instead.
    """

    __tablename__ = 'aop_project_years_with_budget'
    __table_args__ = {'info': {'is_view': True}}  # Mark as view for ORM

    # Primary Key
    id = Column(PGUUID(as_uuid=True), primary_key=True)

    # Foreign Keys
    account_id = Column(PGUUID(as_uuid=True), ForeignKey('accounts.id'), nullable=False)
    project_id = Column(PGUUID(as_uuid=True), ForeignKey('aop_projects.id'), nullable=False)

    # Fiscal Period
    fiscal_year = Column(Integer, nullable=False)

    # Budget Amounts (from aop_project_years table)
    planned = Column(DECIMAL(15, 2), nullable=False, default=0)
    approved = Column(DECIMAL(15, 2), nullable=False, default=0)
    actuals_till_date = Column(DECIMAL(15, 2), nullable=False, default=0)
    likely = Column(DECIMAL(15, 2), nullable=False, default=0)

    # Upload metadata
    upload_unit = Column(String(10), nullable=False, default='L')

    # Currency
    currency = Column(String(3), nullable=False, default='INR')
    exchange_rate = Column(DECIMAL(10, 4), nullable=False, default=1.0)

    # Audit fields
    created_at = Column(TIMESTAMP(timezone=True), nullable=False)
    updated_at = Column(TIMESTAMP(timezone=True), nullable=False)
    created_by = Column(PGUUID(as_uuid=True), ForeignKey('users.id'))
    updated_by = Column(PGUUID(as_uuid=True), ForeignKey('users.id'))

    # Original values from aop_project_years table (for backwards compatibility)
    original_reserved_amount = Column(DECIMAL(15, 2))
    original_allocated_amount = Column(DECIMAL(15, 2))

    # COMPUTED FIELDS from budget_allocations (single source of truth)
    reserved_amount = Column(DECIMAL(20, 2))  # SUM of reserved from proposals
    allocated_amount = Column(DECIMAL(20, 2))  # SUM of allocated_amount
    available_amount = Column(DECIMAL(20, 2))  # planned - allocated - reserved - actuals

    def __repr__(self) -> str:
        return (
            f"<AOPProjectYearView("
            f"id={self.id}, "
            f"project_id={self.project_id}, "
            f"fiscal_year={self.fiscal_year}, "
            f"planned={self.planned}, "
            f"reserved={self.reserved_amount}, "
            f"allocated={self.allocated_amount}, "
            f"available={self.available_amount}"
            f")>"
        )

    @property
    def is_overallocated(self) -> bool:
        """Check if project year is over-allocated (total usage > planned)."""
        total_usage = (
            Decimal(str(self.allocated_amount or 0)) +
            Decimal(str(self.reserved_amount or 0)) +
            Decimal(str(self.actuals_till_date or 0))
        )
        return total_usage > Decimal(str(self.planned or 0))

    @property
    def utilization_percentage(self) -> Decimal:
        """Calculate budget utilization percentage."""
        if not self.planned or self.planned == 0:
            return Decimal('0')

        total_usage = (
            Decimal(str(self.allocated_amount or 0)) +
            Decimal(str(self.reserved_amount or 0)) +
            Decimal(str(self.actuals_till_date or 0))
        )

        return (total_usage / Decimal(str(self.planned))) * Decimal('100')

    @property
    def has_discrepancy(self) -> bool:
        """
        Check if there's a discrepancy between computed and original values.
        Useful for validation during the transition period.
        """
        computed_reserved = Decimal(str(self.reserved_amount or 0))
        original_reserved = Decimal(str(self.original_reserved_amount or 0))

        computed_allocated = Decimal(str(self.allocated_amount or 0))
        original_allocated = Decimal(str(self.original_allocated_amount or 0))

        # Allow small floating point differences (< 0.01)
        reserved_diff = abs(computed_reserved - original_reserved)
        allocated_diff = abs(computed_allocated - original_allocated)

        return reserved_diff > Decimal('0.01') or allocated_diff > Decimal('0.01')
