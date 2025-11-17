"""
AOP project tool wrappers.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from uuid import UUID

from collections import defaultdict
from datetime import datetime
from pydantic import Field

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

        # Capture applied filters for UI display
        applied_filters = {
            k: v for k, v in {
                "search_term": payload.search_term,
                "fiscal_year": payload.fiscal_year,
                "department_id": str(payload.department_id) if payload.department_id else None,
            }.items() if v is not None
        }

        return ListAOPProjectsOutput(
            items=items,
            total=data.get("total", len(items)),
            metadata=result.metadata or {},
            applied_filters=applied_filters if applied_filters else None,
        )

    def match_intent(self, message: str) -> Optional[Dict[str, Any]]:
        lower_message = message.lower()
        action_words = ("list", "show", "view", "display", "see", "find")
        if (
            "project" not in lower_message
            and "aop" not in lower_message
        ) or not any(word in lower_message for word in action_words):
            return None

        payload: Dict[str, Any] = {}
        fiscal_year = extract_first_fiscal_year(lower_message)
        if fiscal_year:
            payload["fiscal_year"] = fiscal_year

        search_term = extract_phrase_after(
            message,
            "projects",
            stop_words={"for", "in", "from", "with", "status", "budget"},
        )
        if not search_term:
            search_term = extract_phrase_after(
                message,
                "for",
                stop_words={"projects", "project", "in", "status", "budget"},
            )
        if search_term:
            payload["search_term"] = search_term

        return payload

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
        return GetAOPProjectStatusSummaryOutput(summary=data, metadata=result.metadata or {})

    def match_intent(self, message: str, context: Optional[ToolContext] = None) -> Optional[Dict[str, Any]]:
        lower = message.lower()

        # Use context to disambiguate: if we're on proposals page, prioritize proposals
        # Use standardized module type checking
        if context:
            # Check if we're on proposal module using standardized helper
            if self._is_module_type(context, "proposal"):
                # Only match if explicitly about AOP projects (not proposals)
                if "proposal" in lower and "aop" not in lower:
                    return None

            # Additional checks for page signals
            if context.row_context:
                context_type = context.row_context.get("context_type", "").lower()
                agent_type = context.row_context.get("agent_type", "").lower()
                current_page = context.row_context.get("current_page", "").lower()
                page_type = context.row_context.get("page_type", "").lower()

                # If agent_type is NOT "aop" and context indicates proposals page, be more careful
                # agent_type="aop" is a strong signal we're on AOP page, so don't exclude
                is_proposal_page = (
                    agent_type != "aop" and  # Not on AOP page
                    (
                        ("proposal" in context_type and "project" not in context_type) or
                        "/proposal" in current_page or
                        "proposal" in page_type or
                        "proposal_list" in page_type
                    )
                )
                if is_proposal_page:
                    # Only match if explicitly about AOP projects (not proposals)
                    if "proposal" in lower and "aop" not in lower:
                        return None

            # If agent_type is "aop", we're definitely on AOP page - always match if message is about projects
            if context.row_context:
                agent_type = context.row_context.get("agent_type", "").lower()
                if agent_type == "aop" and "project" in lower:
                    # On AOP page, project queries should match this tool
                    pass  # Continue to match

            # If we're on AOP module, definitely match project queries
            if self._is_module_type(context, "aop") and "project" in lower:
                pass  # Continue to match

        # Don't match if explicitly about proposals (not AOP projects)
        # If user says "proposal status" or "proposal summary", they mean proposals
        if "proposal" in lower and ("status" in lower or "summary" in lower) and "aop" not in lower:
            return None

        # Must have "project" and status/summary/health keywords
        if "project" not in lower or not any(
            keyword in lower for keyword in ("status", "summary", "health", "overview", "portfolio")
        ):
            return None

        payload: Dict[str, Any] = {}

        fiscal_year = extract_first_fiscal_year(lower)
        if fiscal_year:
            payload["fiscal_year_filter"] = fiscal_year

        department = extract_phrase_after(
            message,
            "department",
            stop_words={"status", "summary", "projects", "for", "in", "overview"},
        )
        if department:
            payload["department_filter"] = department

        status_term = extract_phrase_after(
            message,
            "status",
            stop_words={"summary", "overview", "for", "of", "in"},
        )
        if status_term:
            payload["status_filter"] = status_term.split()[0]

        return payload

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
