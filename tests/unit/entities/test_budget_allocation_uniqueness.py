"""Entity matches migration 20260325_ba_partial_uq (partial unique indexes)."""

from sqlalchemy import Index

from core_platform.entities.finance.budget_allocation import BudgetAllocation


def test_budget_allocation_uses_partial_unique_indexes_not_single_uq():
    args = BudgetAllocation.__table_args__
    index_names = [x.name for x in args if isinstance(x, Index)]
    assert "uq_budget_allocation_aop_project_fy" in index_names
    assert "uq_budget_allocation_dept_natural" in index_names
    # Old single constraint name must not be on the mapped table
    uq_names = [x.name for x in BudgetAllocation.__table__.constraints if hasattr(x, "name")]
    assert "uq_budget_allocation" not in uq_names
