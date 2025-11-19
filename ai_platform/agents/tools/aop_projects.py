"""
AOP project tool wrappers.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from uuid import UUID

from collections import defaultdict
from datetime import datetime
from pydantic import Field

from core_platform.dynamic_components import build_dynamic_component
from core_platform.services.finance.capex.aop.aop_project_service import AOPProjectService
from .base import BaseTool, ToolContext, ToolExecutionError, ToolInput, ToolOutput
from .utils import extract_first_fiscal_year, extract_phrase_after, project_to_summary
from .utils import format_inr


class ListAOPProjectsInput(ToolInput):
    search_term: Optional[str] = None
    fiscal_year: Optional[int] = None
    department_id: Optional[UUID] = None
    limit: int = 20
    offset: int = 0


class ListAOPProjectsOutput(ToolOutput):
    items: List[Dict[str, Any]]
    total: int
    metadata: Dict[str, Any] = Field(default_factory=dict)
    applied_filters: Optional[Dict[str, Any]] = None


class ListAOPProjectsTool(BaseTool):
    """Return CapEx AOP projects."""

    name = "list_aop_projects"
    description = "List CapEx AOP projects with optional search and filters."
    required_permissions: tuple[str, ...] = ()
    input_model = ListAOPProjectsInput
    output_model = ListAOPProjectsOutput

    def __init__(self, aop_service: AOPProjectService):
        self._aop_service = aop_service

    async def run(self, payload: ListAOPProjectsInput, context: ToolContext) -> ListAOPProjectsOutput:
        result = await self._aop_service.list_projects(
            account_id=context.account_id,
            workspace_id=context.workspace_id,
            search=payload.search_term,
            fiscal_year=payload.fiscal_year,
            department_id=payload.department_id,
            limit=payload.limit,
            offset=payload.offset,
        )

        if not result.success:
            raise ToolExecutionError(
                result.message,
                code="AOP_SERVICE_ERROR",
                details={"errors": result.errors},
            )

        data = result.data or {}
        items = [project_to_summary(project) for project in data.get("items", [])]

        # Capture applied filters for UI display - only when useful for refinement
        applied_filters = {}
        filter_count = 0

        if payload.search_term:
            applied_filters["search"] = payload.search_term  # Use "search" for consistency
            filter_count += 1
        if payload.fiscal_year:
            applied_filters["fiscal_year"] = payload.fiscal_year
            filter_count += 1
        if payload.department_id:
            applied_filters["department_id"] = str(payload.department_id)
            filter_count += 1

        # Only return applied_filters if there are 2+ filters (useful for refinement)
        # or if there's a search term (users might want to clear it)
        return ListAOPProjectsOutput(
            items=items,
            total=data.get("total", len(items)),
            metadata=result.metadata or {},
            applied_filters=applied_filters if len(applied_filters) >= 2 or payload.search_term else None,
        )

    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        items = result.get("items") if isinstance(result, dict) else None
        if not items:
            return "I couldn't find any AOP projects matching that filter."

        total = result.get("total", len(items))
        lines = [f"Found {total} project{'s' if total != 1 else ''}:", ""]
        for item in items[:10]:
            name = item.get("name", "Unnamed")
            project_no = item.get("project_no", "N/A")
            fiscal_year = item.get("fiscal_year")
            display = f"• {project_no} – {name}"
            if fiscal_year:
                display += f" (FY {fiscal_year})"
            lines.append(display)

        if total > 10:
            lines.extend(["", f"…and {total - 10} more"])

        return "\n".join(lines)


class GetAOPProjectStatusSummaryInput(ToolInput):
    department_filter: Optional[str] = None
    status_filter: Optional[str] = None
    fiscal_year_filter: Optional[int] = None


class GetAOPProjectStatusSummaryOutput(ToolOutput):
    summary: Dict[str, Any]
    metadata: Dict[str, Any] = {}
    applied_filters: Optional[Dict[str, Any]] = None
    dynamic_components: List[Dict[str, Any]] = Field(default_factory=list)


class GetAOPProjectStatusSummaryTool(BaseTool):
    """Return aggregated status summary for AOP projects."""

    name = "get_aop_project_status_summary"
    description = "Summarize project counts and budgets by status for the current workspace."
    required_permissions: tuple[str, ...] = ()
    input_model = GetAOPProjectStatusSummaryInput
    output_model = GetAOPProjectStatusSummaryOutput

    def __init__(self, aop_service: AOPProjectService):
        self._aop_service = aop_service

    async def run(self, payload: GetAOPProjectStatusSummaryInput, context: ToolContext) -> GetAOPProjectStatusSummaryOutput:
        fiscal_year = payload.fiscal_year_filter or datetime.utcnow().year

        result = await self._aop_service.get_insights(
            account_id=context.account_id,
            workspace_id=context.workspace_id,
            playbook_id=context.playbook_id,
            department_filter=payload.department_filter,
            status_filter=payload.status_filter,
            fiscal_year_filter=fiscal_year,
        )

        if not result.success:
            raise ToolExecutionError(
                result.message,
                code="AOP_INSIGHTS_ERROR",
                details={"errors": result.errors},
            )

        data = result.data or {}
        summary = data

        # Build dynamic component for status summary
        dynamic_components: List[Dict[str, Any]] = []

        # Create status breakdown component
        status_breakdown = summary.get("status_breakdown", {})
        department_budgets = summary.get("department_budgets", {})

        if status_breakdown or department_budgets:
            # Prepare data for the component
            status_rows = []
            for status, info in status_breakdown.items():
                status_rows.append({
                    "status": status.title(),
                    "count": info.get("count", 0),
                    "budget": info.get("budget", 0.0),
                    "budget_display": format_inr(info.get("budget", 0.0)),
                })

            department_rows = []
            for dept_name, info in department_budgets.items():
                department_rows.append({
                    "department": dept_name,
                    "count": info.get("count", 0),
                    "budget": info.get("budget", 0.0),
                    "budget_display": format_inr(info.get("budget", 0.0)),
                    "actuals": info.get("actuals", 0.0),
                    "actuals_display": format_inr(info.get("actuals", 0.0)),
                    "balance": info.get("balance", 0.0),
                    "balance_display": format_inr(info.get("balance", 0.0)),
                })

            dynamic_components.append(
                build_dynamic_component(
                    component_type="aop-project-status-summary",
                    data={
                        "status_breakdown": status_rows,
                        "department_budgets": department_rows,
                        "totals": {
                            "total_projects": summary.get("total_projects", 0),
                            "total_budget": summary.get("total_budget", 0.0),
                            "total_budget_display": format_inr(summary.get("total_budget", 0.0)),
                            "total_actuals": summary.get("total_actuals", 0.0),
                            "total_actuals_display": format_inr(summary.get("total_actuals", 0.0)),
                            "total_balance": summary.get("total_balance", 0.0),
                            "total_balance_display": format_inr(summary.get("total_balance", 0.0)),
                            "currency": summary.get("currency", "INR"),
                        },
                    },
                )
            )

        # Capture applied filters - only when useful for refinement
        applied_filters = {}
        filter_count = 0

        if fiscal_year:
            applied_filters["fiscal_year"] = fiscal_year
            filter_count += 1
        if payload.department_filter:
            applied_filters["department_filter"] = payload.department_filter
            filter_count += 1
        if payload.status_filter:
            applied_filters["status_filter"] = payload.status_filter
            filter_count += 1

        # Only return applied_filters if there are 2+ filters (useful for refinement)
        return GetAOPProjectStatusSummaryOutput(
            summary=data,
            metadata=result.metadata or {},
            dynamic_components=dynamic_components,
            applied_filters=applied_filters if len(applied_filters) >= 2 else None,
        )

    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        summary = result.get("summary") if isinstance(result, dict) else None
        if not summary:
            return "I couldn't compute the project status summary right now."

        total_projects = summary.get("total_projects", 0)
        total_budget = summary.get("total_budget", 0.0)
        total_actuals = summary.get("total_actuals", 0.0)
        total_balance = summary.get("total_balance", 0.0)

        department_budgets = summary.get("department_budgets") or {}
        status_breakdown = summary.get("status_breakdown") or {}
        currency = summary.get("currency", "INR")

        lines = [
            "📊 Project Status Summary",
            f"• Total projects tracked: {total_projects}",
            f"• Total budget: {format_inr(total_budget)}",
            f"• Actual spend to date: {format_inr(total_actuals)}",
            f"• Remaining balance: {format_inr(total_balance)}",
            "",
        ]

        if status_breakdown:
            lines.append("Status breakdown:")
            for status, info in status_breakdown.items():
                count = info.get("count", 0)
                budget = info.get("budget", 0.0)
                lines.append(f"• {status.title()}: {count} project(s), {format_inr(budget)} budget")
            lines.append("")

        department_lines: List[str] = []
        for dept_name, info in department_budgets.items():
            count = info.get("count", 0)
            budget = info.get("budget", 0.0)
            actuals = info.get("actuals", 0.0)
            balance = info.get("balance", budget - actuals)
            department_lines.append(
                f"• {dept_name}: {count} project(s), Budget {format_inr(budget)}, Actuals {format_inr(actuals)}, Balance {format_inr(balance)}"
            )
        if department_lines:
            lines.append("Department allocation snapshot:")
            lines.extend(department_lines)

        projects = result.get("items") if isinstance(result, dict) else None
        if projects:
            top_projects = sorted(projects, key=lambda p: p.get("status", ""))[:5]
            lines.append("")
            lines.append("Sample projects:")
            for project in top_projects:
                name = project.get("name", "Unamed project")
                status = project.get("status", "unknown").replace("_", " ").title()
                available = project.get("total_available_display") or format_inr(project.get("total_available", 0))
                lines.append(f"• {name}: {status} — Available budget {available}")
            if len(projects) > 5:
                lines.append(f"…and {len(projects) - 5} more.")

        return "\n".join(lines)
