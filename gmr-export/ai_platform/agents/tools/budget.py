"""
Budget-related agent tools.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence
from uuid import UUID

from core_platform.dynamic_components import build_dynamic_component
from core_platform.services.finance.capex import BudgetQueryService
from core_platform.services.finance.capex.budget.analytics_service import BudgetAnalyticsService
from core_platform.services.finance.capex.aop.aop_project_service import AOPProjectService
from core_platform.services.finance.capex.aop.aop_upload_service import AOPUploadService
from pydantic import Field

from .base import BaseTool, ToolContext, ToolExecutionError, ToolInput, ToolOutput
from .utils import (
    extract_first_fiscal_year,
    extract_phrase_after,
    format_inr,
    get_current_fiscal_year,
    project_to_summary,
    summarize_upload_history,
)
PROJECT_BUDGET_PATTERNS: Sequence[str] = (
    "project budget",
    "budget for project",
    "budget for the project",
    "project budget details",
    "project's budget",
)



class GetBudgetSummaryInput(ToolInput):
    fiscal_year: Optional[int] = None
    department_id: Optional[UUID] = None
    budget_type: str = "capex"
    page: int = 1
    page_size: int = 50


class GetBudgetSummaryOutput(ToolOutput):
    departments: List[Dict[str, Any]]
    totals: Dict[str, Any]
    department_count: int
    metadata: Dict[str, Any] = {}
    dynamic_components: List[Dict[str, Any]] = Field(default_factory=list)
    suggestions: List[str] = Field(default_factory=list)


class GetBudgetSummaryTool(BaseTool):
    """Return budget allocations and summary for a given fiscal year."""

    name = "get_budget_summary"
    description = "Fetch CapEx budget allocations and summary for the selected fiscal year."
    required_permissions: tuple[str, ...] = ()
    input_model = GetBudgetSummaryInput
    output_model = GetBudgetSummaryOutput

    def __init__(self, analytics_service: BudgetAnalyticsService):
        self._analytics_service = analytics_service

    async def run(self, payload: GetBudgetSummaryInput, context: ToolContext) -> GetBudgetSummaryOutput:
        # Default fiscal_year to current year if not provided
        fiscal_year = payload.fiscal_year or get_current_fiscal_year()

        # Call SAME service as API endpoint
        result = await self._analytics_service.get_department_breakdown(
            account_id=context.account_id,
            fiscal_year=fiscal_year,
            workspace_id=context.workspace_id,
            sort_by="total_budget",
            sort_order="desc",
            limit=payload.page_size,
        )

        if not result.success:
            raise ToolExecutionError(
                result.message,
                code="BUDGET_ANALYTICS_ERROR",
                details={"errors": result.errors},
            )

        data = result.data or {}
        departments = data.get("departments", [])
        totals = data.get("totals", {})
        department_count = data.get("department_count", 0)

        # Calculate health metrics
        total_budget = totals.get("total_budget", 0)
        allocated = totals.get("allocated", 0)
        reserved = totals.get("reserved", 0)
        available = totals.get("available", 0)

        utilization_pct = (allocated / total_budget * 100) if total_budget > 0 else 0
        reserved_pct = (reserved / total_budget * 100) if total_budget > 0 else 0
        available_pct = (available / total_budget * 100) if total_budget > 0 else 0

        # Determine health status
        health_score, health_status, health_label = self._calculate_health(utilization_pct)

        # Generate insights based on data
        insights = self._generate_insights(departments, totals, utilization_pct)

        # Generate contextual suggestions
        suggestions = self._generate_suggestions(departments, totals, fiscal_year)

        # Build dynamic component using existing budget-health-dashboard type
        dynamic_components: List[Dict[str, Any]] = []
        if departments or totals:
            # Map insights to alert format expected by budget-health-dashboard
            alerts = []
            for insight in insights:
                alert_type = "info"
                if insight.get("type") == "warning":
                    alert_type = "warning"
                elif insight.get("type") == "critical":
                    alert_type = "critical"
                alerts.append({
                    "type": alert_type,
                    "message": insight.get("message", ""),
                    "detail": "",
                })

            dynamic_components.append(
                build_dynamic_component(
                    component_type="budget-health-dashboard",
                    fiscal_year=fiscal_year,
                    title=f"CapEx Budget Summary - FY{fiscal_year}",
                    status={
                        "total_budget": total_budget,
                        "total_budget_display": totals.get("total_budget_display", format_inr(total_budget)),
                        "allocated": allocated,
                        "allocated_display": totals.get("allocated_display", format_inr(allocated)),
                        "allocated_percentage": round(utilization_pct, 1),
                        "reserved": reserved,
                        "reserved_display": totals.get("reserved_display", format_inr(reserved)),
                        "reserved_percentage": round(reserved_pct, 1),
                        "available": available,
                        "available_display": totals.get("available_display", format_inr(available)),
                        "available_percentage": round(available_pct, 1),
                    },
                    health_score=health_score,
                    health_grade=health_label,
                    alerts=alerts,
                    recommendations=suggestions,
                )
            )

        return GetBudgetSummaryOutput(
            departments=departments,
            totals=totals,
            department_count=department_count,
            metadata=result.metadata or {},
            dynamic_components=dynamic_components,
            suggestions=suggestions,
        )

    def _calculate_health(self, utilization_pct: float) -> tuple:
        """Calculate health score, status and label based on utilization.

        Returns: (health_score, health_status, health_grade)
        health_grade must be: Excellent, Good, Fair, or Poor (for UI component)
        """
        if utilization_pct > 100:
            return (0, "exceeded", "Poor")
        elif utilization_pct > 90:
            return (int(100 - utilization_pct) * 5, "critical", "Poor")
        elif utilization_pct > 70:
            return (int(80 - (utilization_pct - 70) * 2), "warning", "Fair")
        elif utilization_pct > 40:
            return (int(75 + (utilization_pct - 40) * 0.5), "healthy", "Good")
        else:
            return (int(50 + utilization_pct), "low", "Excellent")

    def _generate_insights(
        self, departments: List[Dict], totals: Dict, utilization_pct: float
    ) -> List[Dict[str, Any]]:
        """Generate actionable insights based on budget data."""
        insights = []

        # Overall utilization insight
        if utilization_pct > 90:
            insights.append({
                "type": "warning",
                "icon": "alert-triangle",
                "message": f"Budget utilization is at {utilization_pct:.0f}%, approaching capacity",
            })
        elif utilization_pct > 70:
            insights.append({
                "type": "info",
                "icon": "trending-up",
                "message": f"Budget utilization is at {utilization_pct:.0f}%, on track for the fiscal year",
            })
        elif utilization_pct < 30:
            insights.append({
                "type": "info",
                "icon": "info",
                "message": f"Budget utilization is at {utilization_pct:.0f}%, consider accelerating project approvals",
            })

        # Department-specific insights
        high_util_depts = [d for d in departments if d.get("utilization_percentage", 0) > 85]
        if high_util_depts:
            dept_names = ", ".join([d.get("department_name", "") for d in high_util_depts[:2]])
            insights.append({
                "type": "warning",
                "icon": "alert-circle",
                "message": f"{dept_names} {'is' if len(high_util_depts) == 1 else 'are'} at high utilization",
            })

        # Low utilization departments
        low_util_depts = [d for d in departments if d.get("utilization_percentage", 0) < 20 and d.get("total_budget", 0) > 0]
        if low_util_depts:
            insights.append({
                "type": "info",
                "icon": "info",
                "message": f"{len(low_util_depts)} department{'s' if len(low_util_depts) > 1 else ''} with low budget utilization",
            })

        return insights[:4]  # Limit to 4 insights

    def _generate_suggestions(self, departments: List[Dict], totals: Dict, fiscal_year: int) -> List[str]:
        """Generate contextual follow-up suggestions."""
        suggestions = []

        if departments:
            top_dept = departments[0].get("department_name", "")
            if top_dept:
                suggestions.append(f"Show detailed budget for {top_dept}")

        total_budget = totals.get("total_budget", 0)
        total_allocated = totals.get("total_allocated", 0)
        if total_budget > 0:
            utilization = (total_allocated / total_budget) * 100
            if utilization > 80:
                suggestions.append("Show proposals pending approval")
            elif utilization < 40:
                suggestions.append(f"Why is budget utilization low in FY{fiscal_year}?")

        suggestions.append("Compare with previous fiscal year")
        suggestions.append(f"Show top budget consumers in FY{fiscal_year}")
        return suggestions[:4]

    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        # If dynamic components exist, return minimal intro text
        if result.get("dynamic_components"):
            return "Here's the CapEx budget summary:"

        # Fallback: full text for clients without component support
        totals = result.get("totals") if isinstance(result, dict) else None
        if not totals:
            return "I couldn't gather the budget summary for that request."

        total_budget = totals.get("total_budget_display") or format_inr(totals.get("total_budget", 0))
        total_allocated = totals.get("allocated_display") or totals.get("total_allocated_display") or format_inr(totals.get("total_allocated", 0))
        total_reserved = totals.get("reserved_display") or totals.get("total_reserved_display") or format_inr(totals.get("total_reserved", 0))
        total_available = totals.get("available_display") or totals.get("total_available_display") or format_inr(totals.get("total_available", 0))
        department_count = result.get("department_count", 0)

        # Calculate utilization for insight
        budget_val = totals.get("total_budget", 0)
        allocated_val = totals.get("allocated", totals.get("total_allocated", 0))
        utilization_pct = (allocated_val / budget_val * 100) if budget_val > 0 else 0

        # Determine health indicator
        if utilization_pct > 90:
            status_note = "Near capacity"
        elif utilization_pct > 70:
            status_note = "Healthy utilization"
        else:
            status_note = "Room for growth"

        lines = [
            "CapEx Budget Summary",
            "",
            f"Total Budget: {total_budget}",
            f"Allocated: {total_allocated} ({utilization_pct:.1f}% utilized) - {status_note}",
            f"Reserved: {total_reserved}",
            f"Available: {total_available}",
            "",
            f"Across {department_count} departments",
        ]

        # Add top departments if available
        departments = result.get("departments", [])
        if departments and len(departments) > 0:
            lines.append("")
            lines.append("Top Departments by Budget:")
            for dept in departments[:3]:
                dept_name = dept.get("department_name", "Unknown")
                dept_budget = dept.get("total_budget_display", format_inr(dept.get("total_budget", 0)))
                lines.append(f"  {dept_name}: {dept_budget}")

        # Add suggestions
        suggestions = result.get("suggestions", [])
        if suggestions:
            lines.append("")
            lines.append("You might also want to:")
            for suggestion in suggestions[:3]:
                lines.append(f"  {suggestion}")

        return "\n".join(lines)


class GetProjectBudgetInput(ToolInput):
    project_name: str
    status: Optional[str] = None
    fiscal_year: Optional[int] = None
    workspace_id: Optional[UUID] = None
    limit: int = 50


class GetProjectBudgetOutput(ToolOutput):
    primary_project: Optional[Dict[str, Any]]
    candidates: List[Dict[str, Any]]
    total_matches: int
    query: str
    metadata: Dict[str, Any] = {}


class GetProjectBudgetTool(BaseTool):
    """Return budget details for a specific AOP project."""

    name = "get_project_budget"
    description = "Look up budget, spend, and remaining amounts for an AOP project."
    required_permissions: Sequence[str] = ()
    input_model = GetProjectBudgetInput
    output_model = GetProjectBudgetOutput

    def __init__(self, aop_service: AOPProjectService):
        self._aop_service = aop_service

    async def run(self, payload: GetProjectBudgetInput, context: ToolContext) -> GetProjectBudgetOutput:
        workspace_scope = payload.workspace_id or context.workspace_id
        result = await self._aop_service.list_projects(
            account_id=context.account_id,
            workspace_id=workspace_scope,
            search=payload.project_name,
            status=payload.status,
            fiscal_year=payload.fiscal_year,
            limit=payload.limit,
            offset=0,
        )

        if not result.success:
            raise ToolExecutionError(
                result.message,
                code="AOP_SERVICE_ERROR",
                details={"errors": result.errors},
            )

        projects = result.data.get("items", []) if result.data else []
        query_lower = payload.project_name.lower()

        def matches(project: Any) -> bool:
            name = getattr(project, "name", "") or ""
            project_no = getattr(project, "project_no", "") or ""
            return query_lower in name.lower() or query_lower in project_no.lower()

        matched_projects = [project_to_summary(p) for p in projects if matches(p)]
        primary_project = matched_projects[0] if matched_projects else (project_to_summary(projects[0]) if projects else None)

        return GetProjectBudgetOutput(
            primary_project=primary_project,
            candidates=matched_projects[:10],
            total_matches=len(matched_projects) if matched_projects else len(projects),
            query=payload.project_name,
            metadata=result.metadata or {},
        )

    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        project = result.get("primary_project") if isinstance(result, dict) else None
        if not project:
            return "I couldn't find a project that matches that name. Please try another identifier."

        lines = [
            f"Project {project.get('project_no') or ''} – {project.get('name')}",
            f"Status: {project.get('status') or 'Unknown'}",
            f"Department: {project.get('department_name') or 'Unknown'}",
            f"Total budget: {project.get('total_budget_display')}",
            f"Spent so far: {project.get('total_actuals_display')}",
            f"Available: {project.get('total_available_display')}",
        ]

        allocations = project.get("year_allocations") or []
        if allocations:
            lines.append("")
            lines.append("Year allocations:")
            for allocation in allocations[:5]:
                fy = allocation.get("fiscal_year")
                lines.append(
                    f"• FY{fy}: Planned {allocation.get('planned_display')} | "
                    f"Approved {allocation.get('approved_display')} | "
                    f"Available {allocation.get('available_display')}"
                )
            if len(allocations) > 5:
                lines.append(f"...and {len(allocations) - 5} more years.")

        total_matches = result.get("total_matches", 0)
        if total_matches > 1:
            lines.append("")
            lines.append(f"⚠️ Found {total_matches} matching projects. You might refine the project name or number.")

        return "\n".join(lines)


class GetDepartmentBudgetInput(ToolInput):
    department_name: str
    workspace_id: Optional[UUID] = None
    fiscal_year: Optional[int] = None
    limit: int = 200


class GetDepartmentBudgetOutput(ToolOutput):
    department_name: str
    department_id: Optional[str] = None
    totals: Dict[str, Any]
    dynamic_components: List[Dict[str, Any]] = Field(default_factory=list)
    metadata: Dict[str, Any] = {}


class GetDepartmentBudgetTool(BaseTool):
    """Get budget details for a specific department."""

    name = "get_department_budget"
    description = "Get detailed CapEx budget allocation for a specific department by name."
    required_permissions: Sequence[str] = ()
    input_model = GetDepartmentBudgetInput
    output_model = GetDepartmentBudgetOutput

    def __init__(self, analytics_service: BudgetAnalyticsService):
        self._analytics_service = analytics_service

    async def run(self, payload: GetDepartmentBudgetInput, context: ToolContext) -> GetDepartmentBudgetOutput:
        fiscal_year = payload.fiscal_year or get_current_fiscal_year()

        # Get department breakdown from analytics service
        result = await self._analytics_service.get_department_breakdown(
            account_id=context.account_id,
            fiscal_year=fiscal_year,
            workspace_id=context.workspace_id,
            limit=200,
        )

        if not result.success:
            raise ToolExecutionError(
                result.message,
                code="BUDGET_ANALYTICS_ERROR",
                details={"errors": result.errors},
            )

        data = result.data or {}
        departments = data.get("departments", [])
        dept_lower = payload.department_name.lower()

        # Find the matching department (case-insensitive partial match)
        matched_dept = None
        for dept in departments:
            dept_name = dept.get("department_name", "")
            if dept_lower in dept_name.lower() or dept_name.lower() in dept_lower:
                matched_dept = dept
                break

        if not matched_dept:
            # Return empty result with message
            return GetDepartmentBudgetOutput(
                department_name=payload.department_name,
                department_id=None,
                totals={
                    "total_budget": 0,
                    "total_budget_display": format_inr(0),
                    "allocated": 0,
                    "allocated_display": format_inr(0),
                    "reserved": 0,
                    "reserved_display": format_inr(0),
                    "available": 0,
                    "available_display": format_inr(0),
                    "utilization_percentage": 0,
                },
                metadata={"message": f"No budget allocation found for department '{payload.department_name}'"},
            )

        # Extract department budget data
        total_budget = matched_dept.get("total_budget", 0)
        allocated = matched_dept.get("allocated_amount", 0)
        reserved = matched_dept.get("reserved", 0)
        available = matched_dept.get("available_budget", 0)
        utilization = matched_dept.get("utilization_percentage", 0)

        totals = {
            "total_budget": total_budget,
            "total_budget_display": matched_dept.get("total_budget_display", format_inr(total_budget)),
            "allocated": allocated,
            "allocated_display": matched_dept.get("allocated_display", format_inr(allocated)),
            "reserved": reserved,
            "reserved_display": matched_dept.get("reserved_display", format_inr(reserved)),
            "available": available,
            "available_display": matched_dept.get("available_display", format_inr(available)),
            "utilization_percentage": utilization,
        }

        # Calculate health metrics
        health_score, _, health_label = self._calculate_health(utilization)

        # Build dynamic component for department budget
        dynamic_components: List[Dict[str, Any]] = []
        dynamic_components.append(
            build_dynamic_component(
                component_type="budget-health-dashboard",
                fiscal_year=fiscal_year,
                title=f"{matched_dept.get('department_name', payload.department_name)} Budget - FY{fiscal_year}",
                status={
                    "total_budget": total_budget,
                    "total_budget_display": totals["total_budget_display"],
                    "allocated": allocated,
                    "allocated_display": totals["allocated_display"],
                    "allocated_percentage": round(utilization, 1),
                    "reserved": reserved,
                    "reserved_display": totals["reserved_display"],
                    "reserved_percentage": round((reserved / total_budget * 100) if total_budget > 0 else 0, 1),
                    "available": available,
                    "available_display": totals["available_display"],
                    "available_percentage": round((available / total_budget * 100) if total_budget > 0 else 0, 1),
                },
                health_score=health_score,
                health_grade=health_label,
                alerts=[],
                recommendations=[
                    f"View projects in {matched_dept.get('department_name', payload.department_name)} department",
                    f"Compare {matched_dept.get('department_name', payload.department_name)} department with other departments",
                    f"Show budget trends for {matched_dept.get('department_name', payload.department_name)} department",
                ],
            )
        )

        return GetDepartmentBudgetOutput(
            department_name=matched_dept.get("department_name", payload.department_name),
            department_id=matched_dept.get("department_id"),
            totals=totals,
            dynamic_components=dynamic_components,
            metadata=result.metadata or {},
        )

    def _calculate_health(self, utilization_pct: float) -> tuple:
        """Calculate health score, status and label based on utilization."""
        if utilization_pct > 100:
            return (0, "exceeded", "Poor")
        elif utilization_pct > 90:
            return (int(100 - utilization_pct) * 5, "critical", "Poor")
        elif utilization_pct > 70:
            return (int(80 - (utilization_pct - 70) * 2), "warning", "Fair")
        elif utilization_pct > 40:
            return (int(75 + (utilization_pct - 40) * 0.5), "Good", "Good")
        else:
            return (int(50 + utilization_pct), "low", "Excellent")

    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        # If dynamic components exist, return minimal intro text
        if result.get("dynamic_components"):
            department_name = result.get("department_name", "the department")
            return f"Here's the budget summary for {department_name}:"

        # Fallback: full text for clients without component support
        totals = result.get("totals") if isinstance(result, dict) else None
        if totals is None:
            return "I couldn't retrieve the department budget information."

        department_name = result.get("department_name", "Unknown")

        # Check if department was found
        if totals.get("total_budget", 0) == 0:
            metadata = result.get("metadata", {})
            message = metadata.get("message", f"No budget allocation found for department '{department_name}'")
            return message

        utilization = totals.get("utilization_percentage", 0)

        # Health indicator
        if utilization > 90:
            status_note = "Near capacity"
        elif utilization > 70:
            status_note = "Good utilization"
        else:
            status_note = "Room for growth"

        lines = [
            f"{department_name} Budget",
            "",
            f"Total Budget: {totals.get('total_budget_display')}",
            f"Allocated: {totals.get('allocated_display')} ({utilization:.1f}% utilized) - {status_note}",
            f"Reserved: {totals.get('reserved_display')}",
            f"Available: {totals.get('available_display')}",
        ]

        return "\n".join(lines)


class ListWorkspaceProjectsInput(ToolInput):
    workspace_id: Optional[UUID] = None
    status: Optional[str] = None
    department_id: Optional[UUID] = None
    fiscal_year: Optional[int] = None
    search_term: Optional[str] = None
    limit: int = 50
    offset: int = 0


class ListWorkspaceProjectsOutput(ToolOutput):
    projects: List[Dict[str, Any]]
    total: int
    metadata: Dict[str, Any] = {}


class ListWorkspaceProjectsTool(BaseTool):
    """List CapEx projects within a workspace with budget context."""

    name = "list_workspace_projects"
    description = "List all AOP projects in a workspace with their budget overview."
    required_permissions: Sequence[str] = ()
    input_model = ListWorkspaceProjectsInput
    output_model = ListWorkspaceProjectsOutput

    def __init__(self, aop_service: AOPProjectService):
        self._aop_service = aop_service

    async def run(self, payload: ListWorkspaceProjectsInput, context: ToolContext) -> ListWorkspaceProjectsOutput:
        workspace_scope = payload.workspace_id or context.workspace_id
        result = await self._aop_service.list_projects(
            account_id=context.account_id,
            workspace_id=workspace_scope,
            status=payload.status,
            department_id=payload.department_id,
            fiscal_year=payload.fiscal_year,
            search=payload.search_term,
            limit=payload.limit,
            offset=payload.offset,
        )

        if not result.success:
            raise ToolExecutionError(
                result.message,
                code="AOP_SERVICE_ERROR",
                details={"errors": result.errors},
            )

        projects = result.data.get("items", []) if result.data else []
        serialized = [project_to_summary(project) for project in projects]

        return ListWorkspaceProjectsOutput(
            projects=serialized,
            total=result.data.get("total", len(serialized)) if result.data else len(serialized),
            metadata=result.metadata or {},
        )

    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        projects = result.get("projects") if isinstance(result, dict) else None
        if not projects:
            return "I couldn't find any projects for that workspace."

        lines = [f"Found {result.get('total', len(projects))} projects:", ""]
        for project in projects[:10]:
            lines.append(
                f"• {project.get('project_no')} – {project.get('name')} "
                f"(Budget {project.get('total_budget_display')}, "
                f"Available {project.get('total_available_display')})"
            )
        if len(projects) > 10:
            lines.append(f"...and {len(projects) - 10} more projects.")

        return "\n".join(lines)


class GetWorkspaceBudgetSummaryInput(ToolInput):
    workspace_id: Optional[UUID] = None
    department_filter: Optional[str] = None
    status_filter: Optional[str] = None
    fiscal_year_filter: Optional[int] = None


class GetWorkspaceBudgetSummaryOutput(ToolOutput):
    summary: Dict[str, Any]
    metadata: Dict[str, Any] = {}


class GetWorkspaceBudgetSummaryTool(BaseTool):
    """Aggregate workspace-level budget insights across projects."""

    name = "get_workspace_budget_summary"
    description = "Provide total budget, spend, and balance for the workspace along with status breakdowns."
    required_permissions: Sequence[str] = ()
    input_model = GetWorkspaceBudgetSummaryInput
    output_model = GetWorkspaceBudgetSummaryOutput

    def __init__(self, aop_service: AOPProjectService):
        self._aop_service = aop_service

    async def run(self, payload: GetWorkspaceBudgetSummaryInput, context: ToolContext) -> GetWorkspaceBudgetSummaryOutput:
        workspace_scope = payload.workspace_id or context.workspace_id
        fiscal_year = payload.fiscal_year_filter or get_current_fiscal_year()

        result = await self._aop_service.get_insights(
            account_id=context.account_id,
            workspace_id=workspace_scope,
            department_filter=payload.department_filter,
            status_filter=payload.status_filter,
            fiscal_year_filter=fiscal_year,
        )

        if not result.success:
            raise ToolExecutionError(
                result.message,
                code="AOP_SERVICE_ERROR",
                details={"errors": result.errors},
            )

        return GetWorkspaceBudgetSummaryOutput(
            summary=result.data or {},
            metadata=result.metadata or {},
        )

    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        summary = result.get("summary") if isinstance(result, dict) else None
        if not summary:
            return "I couldn't calculate the workspace budget summary."

        budget = format_inr(summary.get("total_budget"))
        actuals = format_inr(summary.get("total_actuals"))
        balance = format_inr(summary.get("total_balance"))
        total_projects = summary.get("total_projects", 0)

        lines = [
            "Workspace budget overview:",
            f"• Total budget: {budget}",
            f"• Actual spend: {actuals}",
            f"• Remaining budget: {balance}",
            f"• Projects in scope: {total_projects}",
        ]

        status_breakdown = summary.get("status_breakdown") or {}
        if status_breakdown:
            lines.append("")
            lines.append("Status breakdown:")
            for status, stats in status_breakdown.items():
                status_budget = format_inr(stats.get("budget"))
                lines.append(f"• {status.title()}: {stats.get('count', 0)} projects, {status_budget}")

        return "\n".join(lines)


class GetAOPUploadHistoryInput(ToolInput):
    workspace_id: Optional[UUID] = None
    fiscal_year: Optional[int] = None
    status: Optional[str] = None
    search_term: Optional[str] = None
    sort_by: str = "uploaded_at"
    sort_order: str = "desc"
    page: int = 1
    page_size: int = 20


class GetAOPUploadHistoryOutput(ToolOutput):
    history: List[Dict[str, Any]]
    total_count: int
    pagination: Dict[str, Any]
    metadata: Dict[str, Any] = {}


class GetAOPUploadHistoryTool(BaseTool):
    """Return the upload history for AOP budget files."""

    name = "get_aop_upload_history"
    description = "List recent AOP budget upload files with status, uploader, and record counts."
    required_permissions: Sequence[str] = ()
    input_model = GetAOPUploadHistoryInput
    output_model = GetAOPUploadHistoryOutput

    def __init__(self, upload_service: AOPUploadService):
        self._upload_service = upload_service

    async def run(self, payload: GetAOPUploadHistoryInput, context: ToolContext) -> GetAOPUploadHistoryOutput:
        workspace_scope = payload.workspace_id or context.workspace_id
        result = await self._upload_service.search_upload_history(
            account_id=context.account_id,
            workspace_id=workspace_scope,
            fiscal_year=payload.fiscal_year,
            status=payload.status,
            search_term=payload.search_term,
            sort_by=payload.sort_by,
            sort_order=payload.sort_order,
            page=payload.page,
            page_size=payload.page_size,
        )

        if not result.success:
            raise ToolExecutionError(
                result.message,
                code="AOP_UPLOAD_HISTORY_ERROR",
                details={"errors": result.errors},
            )

        data = result.data or {}
        pagination = data.get("pagination", {})

        return GetAOPUploadHistoryOutput(
            history=data.get("items", []),
            total_count=data.get("total_count", 0),
            pagination=pagination,
            metadata=result.metadata or {},
        )

    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        history = result.get("history") if isinstance(result, dict) else None
        if history is None:
            return "I couldn't retrieve the AOP upload history."
        return summarize_upload_history(history)
