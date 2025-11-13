"""
Budget-related agent tools.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from uuid import UUID

from core_platform.services.finance.capex import BudgetQueryService
from .base import BaseTool, ToolContext, ToolExecutionError, ToolInput, ToolOutput


class GetBudgetSummaryInput(ToolInput):
    fiscal_year: int
    department_id: Optional[UUID] = None
    budget_type: str = "capex"
    page: int = 1
    page_size: int = 50


class GetBudgetSummaryOutput(ToolOutput):
    allocations: List[Dict[str, Any]]
    summary: Dict[str, Any]
    total_count: int
    metadata: Dict[str, Any] = {}


class GetBudgetSummaryTool(BaseTool):
    """Return budget allocations and summary for a given fiscal year."""

    name = "get_budget_summary"
    description = "Fetch CapEx budget allocations and summary for the selected fiscal year."
    required_permissions: tuple[str, ...] = ()
    input_model = GetBudgetSummaryInput
    output_model = GetBudgetSummaryOutput

    def __init__(self, budget_service: BudgetQueryService):
        self._budget_service = budget_service

    async def run(self, payload: GetBudgetSummaryInput, context: ToolContext) -> GetBudgetSummaryOutput:
        result = await self._budget_service.list_budget_allocations(
            account_id=context.account_id,
            fiscal_year=payload.fiscal_year,
            department_id=payload.department_id,
            budget_type=payload.budget_type,
            page=payload.page,
            page_size=payload.page_size,
        )

        if not result.success:
            raise ToolExecutionError(
                result.message,
                code="BUDGET_SERVICE_ERROR",
                details={"errors": result.errors, "status": result.status.value},
            )

        data = result.data or {}
        allocations = data.get("allocations", [])
        summary = data.get("summary", {})
        total_count = data.get("total_count", len(allocations))

        return GetBudgetSummaryOutput(
            allocations=allocations,
            summary=summary,
            total_count=total_count,
            metadata=result.metadata or {},
        )
