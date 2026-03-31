"""Budget allocation summary: AOP-linked vs non-project split sums to grand total."""

import asyncio
from decimal import Decimal
from types import SimpleNamespace
from typing import Optional
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from core_platform.services.finance.capex.budget.query_service import BudgetQueryService


def _alloc(
    *,
    aop_project_id,
    fy: int,
    budget: str,
    allocated: str = "0",
    reserved: str = "0",
    available: str = "0",
    project_no: Optional[str] = "P1",
    project_name: str = "Proj",
):
    dept = SimpleNamespace(name="Dept")
    proj = (
        SimpleNamespace(project_no=project_no, name=project_name, department_entity=None)
        if aop_project_id
        else None
    )
    return SimpleNamespace(
        id=uuid4(),
        aop_project_id=aop_project_id,
        total_budget=Decimal(budget),
        allocated_amount=Decimal(allocated),
        reserved=Decimal(reserved),
        available_budget=Decimal(available),
        fiscal_year=fy,
        aop_project=proj,
        department=dept,
        department_id=uuid4(),
        budget_type="capex",
        currency="INR",
    )


@pytest.mark.unit
def test_aggregate_summary_aop_and_non_project_sum_to_grand_total():
    async def _run():
        svc = BudgetQueryService(MagicMock())
        pid = uuid4()
        allocations = [
            _alloc(aop_project_id=pid, fy=2025, budget="100", allocated="10", reserved="5", available="85"),
            _alloc(aop_project_id=pid, fy=2026, budget="50"),
            _alloc(aop_project_id=None, fy=2025, budget="20", available="20", project_no=None),
        ]
        return await svc._aggregate_allocations_by_project(
            allocations, page=1, page_size=10, sort_by="project_no", sort_order="asc"
        )

    result = asyncio.run(_run())
    assert result.success
    summary = result.data["summary"]
    assert summary["amount_unit"] == "LACS"
    assert summary["total_budget_aop_projects"] == pytest.approx(150.0)
    assert summary["total_budget_non_project"] == pytest.approx(20.0)
    assert summary["total_budget"] == pytest.approx(170.0)
    assert (
        summary["total_budget_aop_projects"] + summary["total_budget_non_project"]
        == pytest.approx(summary["total_budget"])
    )
    by_fy = summary["by_fiscal_year"]
    assert by_fy[2025]["total_budget_aop_projects"] == pytest.approx(100.0)
    assert by_fy[2025]["total_budget_non_project"] == pytest.approx(20.0)
    assert by_fy[2026]["total_budget_aop_projects"] == pytest.approx(50.0)
    assert by_fy[2026]["total_budget_non_project"] == pytest.approx(0.0)
