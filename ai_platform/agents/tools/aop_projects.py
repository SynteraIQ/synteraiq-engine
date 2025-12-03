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
from core_platform.services.core.department_service import DepartmentService
from core_platform.services.finance.capex.aop.aop_project_service import AOPProjectService
from .base import BaseTool, ToolContext, ToolExecutionError, ToolInput, ToolOutput
from .utils import extract_first_fiscal_year, extract_phrase_after, get_current_fiscal_year, project_to_summary
from .utils import format_inr


class ListAOPProjectsInput(ToolInput):
    search_term: Optional[str] = Field(
        None,
        description="Search term to filter projects by name or description"
    )
    fiscal_year: Optional[int] = Field(
        None,
        description="Filter projects by fiscal year (e.g., 2026 for FY2026)"
    )
    department_id: Optional[UUID] = Field(
        None,
        description="Department UUID (use department_name instead if you only have the name)"
    )
    department_name: Optional[str] = Field(
        None,
        description="Department name to filter by (e.g., 'TOPS', 'HR', 'IT'). Use this when user specifies department."
    )
    limit: int = Field(20, description="Maximum number of projects to return")
    offset: int = Field(0, description="Number of projects to skip (for pagination)")


class ListAOPProjectsOutput(ToolOutput):
    items: List[Dict[str, Any]]
    total: int
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ListAOPProjectsTool(BaseTool):
    """Return CapEx AOP projects."""

    name = "list_aop_projects"
    description = (
        "List CapEx AOP projects with optional filters. "
        "IMPORTANT: When user mentions a department name (e.g., 'projects in TOPS', 'TOPS department', 'for HR'), "
        "you MUST set department_name parameter. "
        "Examples: "
        "- 'list projects in TOPS' -> set department_name='TOPS' "
        "- 'show me HR projects' -> set department_name='HR' "
        "- 'projects for IT department' -> set department_name='IT'"
    )
    required_permissions: tuple[str, ...] = ()
    input_model = ListAOPProjectsInput
    output_model = ListAOPProjectsOutput

    def __init__(self, aop_service: AOPProjectService, department_service: DepartmentService):
        self._aop_service = aop_service
        self._department_service = department_service

    async def run(self, payload: ListAOPProjectsInput, context: ToolContext) -> ListAOPProjectsOutput:
        from core_platform.utils.logging import get_logger
        logger = get_logger(__name__)

        logger.info(f"🎯 Tool called with: department_name={payload.department_name}, department_id={payload.department_id}, search={payload.search_term}, fiscal_year={payload.fiscal_year}")

        department_id = payload.department_id

        # Resolve department_name to department_id if needed
        if department_id is None and payload.department_name:
            logger.info(f"🔍 Resolving department name: '{payload.department_name}'")
            logger.info(f"   Using account_id={context.account_id}, workspace_id={context.workspace_id}")
            dept_result = await self._department_service.list_departments_with_result(
                account_id=context.account_id,
                workspace_id=context.workspace_id,
                search_term=payload.department_name,
            )
            logger.info(f"   Department search result: success={dept_result.success}, data={dept_result.data}")
            if dept_result.success and dept_result.data:
                dept_name_lower = payload.department_name.lower()
                departments = dept_result.data.get("departments", [])  # Changed from "items" to "departments"
                logger.info(f"📋 Found {len(departments)} departments: {[d.get('name') for d in departments]}")
                for dept in departments:
                    dept_name = dept.get("name", "")
                    if dept_name.lower() == dept_name_lower or dept_name_lower in dept_name.lower():
                        department_id = UUID(dept.get("id"))
                        logger.info(f"✅ Matched department '{dept_name}' with ID: {department_id}")
                        break
                if not department_id:
                    logger.warning(f"❌ No department matched for '{payload.department_name}'")

        logger.info(f"🔧 Calling list_projects with department_id={department_id}, search={payload.search_term}, fiscal_year={payload.fiscal_year}")

        result = await self._aop_service.list_projects(
            account_id=context.account_id,
            workspace_id=context.workspace_id,
            search=payload.search_term,
            fiscal_year=payload.fiscal_year,
            department_id=department_id,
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

        return ListAOPProjectsOutput(
            items=items,
            total=data.get("total", len(items)),
            metadata=result.metadata or {},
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
        fiscal_year = payload.fiscal_year_filter or get_current_fiscal_year()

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

        return GetAOPProjectStatusSummaryOutput(
            summary=data,
            metadata=result.metadata or {},
            dynamic_components=dynamic_components,
        )

    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        # If dynamic components exist, return minimal intro text
        if result.get("dynamic_components"):
            return "Here's the AOP project status summary:"

        # Fallback: full text for clients without component support
        summary = result.get("summary") if isinstance(result, dict) else None
        if not summary:
            return "I couldn't compute the project status summary right now."

        total_projects = summary.get("total_projects", 0)
        total_budget = summary.get("total_budget", 0.0)
        total_actuals = summary.get("total_actuals", 0.0)
        total_balance = summary.get("total_balance", 0.0)

        department_budgets = summary.get("department_budgets") or {}
        status_breakdown = summary.get("status_breakdown") or {}

        lines = [
            "Project Status Summary",
            f"Total projects tracked: {total_projects}",
            f"Total budget: {format_inr(total_budget)}",
            f"Actual spend to date: {format_inr(total_actuals)}",
            f"Remaining balance: {format_inr(total_balance)}",
            "",
        ]

        if status_breakdown:
            lines.append("Status breakdown:")
            for status, info in status_breakdown.items():
                count = info.get("count", 0)
                budget = info.get("budget", 0.0)
                lines.append(f"  {status.title()}: {count} project(s), {format_inr(budget)} budget")
            lines.append("")

        department_lines: List[str] = []
        for dept_name, info in department_budgets.items():
            count = info.get("count", 0)
            budget = info.get("budget", 0.0)
            actuals = info.get("actuals", 0.0)
            balance = info.get("balance", budget - actuals)
            department_lines.append(
                f"  {dept_name}: {count} project(s), Budget {format_inr(budget)}, Actuals {format_inr(actuals)}, Balance {format_inr(balance)}"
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
                lines.append(f"  {name}: {status} - Available budget {available}")
            if len(projects) > 5:
                lines.append(f"  ...and {len(projects) - 5} more.")

        return "\n".join(lines)
