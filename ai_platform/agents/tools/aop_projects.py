"""
AOP project tool wrappers.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from uuid import UUID

from core_platform.services.finance.capex.aop.aop_project_service import AOPProjectService
from .base import BaseTool, ToolContext, ToolExecutionError, ToolInput, ToolOutput
from .utils import extract_first_fiscal_year, extract_phrase_after, project_to_summary


class ListAOPProjectsInput(ToolInput):
    search_term: Optional[str] = None
    fiscal_year: Optional[int] = None
    department_id: Optional[UUID] = None
    limit: int = 20
    offset: int = 0


class ListAOPProjectsOutput(ToolOutput):
    items: List[Dict[str, Any]]
    total: int
    metadata: Dict[str, Any] = {}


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
        return ListAOPProjectsOutput(
            items=items,
            total=data.get("total", len(items)),
            metadata=result.metadata or {},
        )

    def match_intent(self, message: str) -> Optional[Dict[str, Any]]:
        lower_message = message.lower()
        keywords = ("aop project", "capital project", "list projects")
        if not any(keyword in lower_message for keyword in keywords):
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
