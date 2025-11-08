import pytest
from datetime import datetime
from decimal import Decimal
from uuid import uuid4

from core_platform.repositories.finance.budget_allocation_repository import BudgetAllocationRepository
from core_platform.entities.finance.budget_allocation import BudgetAllocation


@pytest.mark.asyncio
async def test_department_allocations_include_reserved(
    async_session,
    test_account,
    test_workspace,
    test_department,
):
    repo = BudgetAllocationRepository(async_session)

    fiscal_year = datetime.now().year

    allocation = BudgetAllocation(
        id=uuid4(),
        account_id=test_account.id,
        workspace_id=test_workspace.id,
        department_id=test_department.id,
        fiscal_year=fiscal_year,
        budget_type="capex",
        category="budgeted",
        total_budget=Decimal("10000000"),  # ₹1 Cr
        allocated_amount=Decimal("2000000"),
        reserved=Decimal("3000000"),
        committed_amount=Decimal("0"),
        spent_amount=Decimal("0"),
        currency="INR",
        is_active=True,
    )

    async_session.add(allocation)
    await async_session.flush()

    departments = await repo.get_department_allocations(
        account_id=test_account.id,
        workspace_id=test_workspace.id,
        fiscal_year=fiscal_year,
    )

    assert len(departments) == 1
    dept = departments[0]

    assert dept["total_budget"] == pytest.approx(10_000_000)
    assert dept["allocated_amount"] == pytest.approx(2_000_000)
    assert dept["reserved_amount"] == pytest.approx(3_000_000)
    # available = total - allocated - reserved
    assert dept["available"] == pytest.approx(5_000_000)
