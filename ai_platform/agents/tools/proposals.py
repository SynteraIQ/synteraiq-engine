"""
Proposal-related agent tools.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from uuid import UUID

from core_platform.services.finance.capex import CapExProposalService
from core_platform.dynamic_components import build_dynamic_component
from api_gateway.mappers.finance.capex.proposal import CapExProposalMapper
from pydantic import Field

from flow.tools.registry import logger
from .base import BaseTool, ToolContext, ToolExecutionError, ToolInput, ToolOutput


class ListProposalsInput(ToolInput):
    status: Optional[str] = None
    priority: Optional[str] = None
    category: Optional[str] = None
    department_id: Optional[UUID] = None
    search_term: Optional[str] = None
    created_by_me: bool = False
    limit: int = 50
    offset: int = 0


class ListProposalsOutput(ToolOutput):
    items: List[Dict[str, Any]]
    total: int
    workspace: Optional[Dict[str, Any]] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    dynamic_components: List[Dict[str, Any]] = Field(default_factory=list)


class GetProposalDetailInput(ToolInput):
    proposal_id: UUID


class GetProposalDetailOutput(ToolOutput):
    proposal: Dict[str, Any]
    metadata: Dict[str, Any] = {}


class ListProposalsTool(BaseTool):
    """Return proposals visible to the current user."""

    name = "list_proposals"
    description = "List CapEx proposals for the current workspace with status and priority filters."
    required_permissions: tuple[str, ...] = ()
    input_model = ListProposalsInput
    output_model = ListProposalsOutput

    _STATUS_KEYWORDS = {
        "pending proposals": "pending_approval",
        "pending approval": "pending_approval",
        "pending": "pending_approval",
        "waiting for approval": "pending_approval",
        "on hold": "on_hold",
        "approved": "approved",
        "rejected": "rejected",
        "draft": "draft",
    }

    _PRIORITY_KEYWORDS = {
        "high priority": "high",
        "medium priority": "medium",
        "low priority": "low",
    }

    def __init__(self, proposal_service: CapExProposalService):
        self._proposal_service = proposal_service

    async def run(self, payload: ListProposalsInput, context: ToolContext) -> ListProposalsOutput:
        result = await self._proposal_service.list_proposals(
            account_id=context.account_id,
            workspace_id=context.workspace_id,
            status=payload.status,
            priority=payload.priority,
            category=payload.category,
            department_id=payload.department_id,
            search_term=payload.search_term,
            created_by=context.user_id if payload.created_by_me else None,
            limit=payload.limit,
            offset=payload.offset,
        )
        logger.info(f"list proposal tool List proposals result: {result}")

        if not result.success:
            raise ToolExecutionError(
                result.message,
                code="PROPOSAL_SERVICE_ERROR",
                details={"errors": result.errors, "status": result.status.value},
            )

        data = result.data or {}
        raw_items = data.get("items", [])
        serialized_items = CapExProposalMapper.transform_entities_to_response_list(raw_items)
        dynamic_components: List[Dict[str, Any]] = []
        if serialized_items:
            dynamic_components.append(
                build_dynamic_component(
                    component_type="proposals-table",
                    data=serialized_items,
                )
            )
        logger.info(
            f"✅ TOOL OUTPUT: list_proposals - dynamic_components created with {len(dynamic_components)} component(s)",
            extra={
                "component_count": len(dynamic_components),
                "component_types": [dc.get("type") for dc in dynamic_components],
                "items_count": len(serialized_items),
            }
        )

        return ListProposalsOutput(
            items=serialized_items,
            total=data.get("total", len(serialized_items)),
            workspace=data.get("workspace"),
            metadata=result.metadata or {},
            dynamic_components=dynamic_components,
        )

    def match_intent(self, message: str) -> Optional[Dict[str, Any]]:
        lower_message = message.lower()
        payload: Dict[str, Any] = {}

        for phrase, status in self._STATUS_KEYWORDS.items():
            if phrase in lower_message:
                payload["status"] = status
                break

        for phrase, priority in self._PRIORITY_KEYWORDS.items():
            if phrase in lower_message:
                payload["priority"] = priority
                break

        if "my proposals" in lower_message or "proposals i created" in lower_message:
            payload["created_by_me"] = True

        if "search" in lower_message and "proposal" in lower_message:
            # crude extraction: everything after 'for'
            if "for " in lower_message:
                term = lower_message.split("for ", 1)[1].strip()
                if term:
                    payload["search_term"] = term
        elif "proposal" in lower_message or "project" in lower_message:
            tokens = lower_message.split()
            for i, token in enumerate(tokens):
                if token in {"proposal", "project"} and i + 1 < len(tokens):
                    payload["search_term"] = tokens[i + 1]
                    break

        if "list proposals" in lower_message or "proposals" in lower_message:
            return payload

        return None

    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        items = result.get("items") if isinstance(result, dict) else None
        if not items:
            return "I couldn't find any proposals matching that filter."

        total = result.get("total", len(items))
        lines = [
            f"Found {total} proposal{'s' if total != 1 else ''}:",
            "",
        ]
        for proposal in items[:10]:
            number = proposal.get("proposal_no") or proposal.get("id", "N/A")
            title = proposal.get("name", "Unnamed")
            status = proposal.get("status", "unknown").replace("_", " ")
            priority = proposal.get("priority")
            if priority:
                lines.append(f"• {number} – {title} (status: {status}, priority: {priority})")
            else:
                lines.append(f"• {number} – {title} (status: {status})")

        if total > 10:
            lines.append("")
            lines.append(f"…and {total - 10} more")

        return "\n".join(lines)


class GetProposalDetailTool(BaseTool):
    """Return enriched details for a specific proposal."""

    name = "get_proposal_detail"
    description = "Retrieve detailed information about a CapEx proposal."
    required_permissions: tuple[str, ...] = ()
    input_model = GetProposalDetailInput
    output_model = GetProposalDetailOutput

    def __init__(self, proposal_service: CapExProposalService):
        self._proposal_service = proposal_service

    async def run(self, payload: GetProposalDetailInput, context: ToolContext) -> GetProposalDetailOutput:
        result = await self._proposal_service.get_proposal_with_result(
            proposal_id=payload.proposal_id,
            workspace_id=context.workspace_id,
            account_id=context.account_id,
        )

        if not result.success or not result.data:
            raise ToolExecutionError(
                result.message or "Proposal not found",
                code="PROPOSAL_NOT_FOUND",
                details={"proposal_id": str(payload.proposal_id)},
            )

        return GetProposalDetailOutput(
            proposal=result.data,
            metadata=result.metadata or {},
        )
