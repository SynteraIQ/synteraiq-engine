"""
Approval-related agent tools.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from uuid import UUID

from core_platform.services.finance.capex.approval.approval_query_service import ApprovalQueryService
from .base import BaseTool, ToolContext, ToolExecutionError, ToolInput, ToolOutput


class ListApprovalsInput(ToolInput):
    status: Optional[str] = None
    category: Optional[str] = None
    my_approvals: bool = False
    search_term: Optional[str] = None
    limit: int = 20
    offset: int = 0


class ListApprovalsOutput(ToolOutput):
    items: List[Dict[str, Any]]
    total: int
    metadata: Dict[str, Any] = {}


class ListApprovalsTool(BaseTool):
    """Return CapEx approvals awaiting action."""

    name = "list_approvals"
    description = "List CapEx approvals with optional status, ownership, and category filters."
    required_permissions: tuple[str, ...] = ()
    input_model = ListApprovalsInput
    output_model = ListApprovalsOutput

    _STATUS_KEYWORDS = {
        "pending approval": "pending_approval",
        "pending approvals": "pending_approval",
        "awaiting approval": "pending_approval",
        "waiting for approval": "pending_approval",
        "approved": "approved",
        "rejected": "rejected",
        "on hold": "on_hold",
    }

    def __init__(self, approval_service: ApprovalQueryService):
        self._approval_service = approval_service

    async def run(self, payload: ListApprovalsInput, context: ToolContext) -> ListApprovalsOutput:
        result = await self._approval_service.list_approvals_for_user(
            user_id=context.user_id if payload.my_approvals else None,
            account_id=context.account_id,
            workspace_id=context.workspace_id,
            my_approvals=payload.my_approvals,
            status=payload.status,
            category=payload.category,
            search_term=payload.search_term,
            limit=payload.limit,
            offset=payload.offset,
        )

        if not result.success:
            raise ToolExecutionError(
                result.message,
                code="APPROVAL_SERVICE_ERROR",
                details={"errors": result.errors},
            )

        data = result.data or {}
        
        # Capture applied filters for UI display
        applied_filters = {
            k: v for k, v in {
                "status": payload.status,
                "category": payload.category,
                "my_approvals": payload.my_approvals if payload.my_approvals else None,
                "search_term": payload.search_term,
            }.items() if v is not None
        }
        
        return ListApprovalsOutput(
            items=data.get("items", []),
            total=data.get("total", 0),
            metadata=result.metadata or {},
            applied_filters=applied_filters if applied_filters else None,
        )

    def match_intent(self, message: str) -> Optional[Dict[str, Any]]:
        lower_message = message.lower()
        payload: Dict[str, Any] = {}

        # Ignore approval workflow/steps queries so other tools can handle them
        if "approval step" in lower_message or "workflow" in lower_message:
            return None

        if "approval" not in lower_message:
            return None

        for phrase, status in self._STATUS_KEYWORDS.items():
            if phrase in lower_message:
                payload["status"] = status
                break

        if "my approvals" in lower_message or "assigned to me" in lower_message:
            payload["my_approvals"] = True

        if "project" in lower_message or "proposal" in lower_message:
            tokens = lower_message.split()
            for i, token in enumerate(tokens):
                if token in {"project", "proposal"} and i + 1 < len(tokens):
                    candidate = tokens[i + 1]
                    payload["search_term"] = candidate
                    break

        return payload

    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        items = result.get("items") if isinstance(result, dict) else None
        if not items:
            return "I couldn't find any approvals matching that filter."

        total = result.get("total", len(items))
        lines = [f"Found {total} approval{'s' if total != 1 else ''}:", ""]

        for item in items[:10]:
            proposal = item.get("proposal", {})
            number = proposal.get("proposal_no") or proposal.get("id", "N/A")
            title = proposal.get("name", "Unnamed")
            status = proposal.get("status", "unknown").replace("_", " ")
            lines.append(f"• {number} – {title} (status: {status})")

        if total > 10:
            lines.extend(["", f"…and {total - 10} more"])

        return "\n".join(lines)
