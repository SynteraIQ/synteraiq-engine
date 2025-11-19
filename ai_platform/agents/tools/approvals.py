"""
Approval-related agent tools.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from uuid import UUID
from pydantic import Field

from core_platform.dynamic_components import build_dynamic_component
from core_platform.services.finance.capex.approval.approval_query_service import ApprovalQueryService
from .base import BaseTool, ToolContext, ToolExecutionError, ToolInput, ToolOutput


class ListApprovalsInput(ToolInput):
    status: Optional[str] = Field(
        default=None,
        description=(
            "Workflow status filter. Use 'running' for pending approvals (workflows with active steps), "
            "'completed' for approved workflows, 'failed' for rejected. "
            "For pending approvals assigned to user, set my_approvals=true instead."
        )
    )
    category: Optional[str] = Field(default=None, description="Proposal category filter")
    my_approvals: bool = Field(
        default=False,
        description=(
            "If true, return only approvals assigned to the current user (pending approvals they need to act on). "
            "This is the primary way to get 'my pending approvals'."
        )
    )
    search_term: Optional[str] = Field(default=None, description="Search term for proposal name or number")
    limit: int = Field(default=20, description="Maximum number of results to return")
    offset: int = Field(default=0, description="Offset for pagination")


class ListApprovalsOutput(ToolOutput):
    items: List[Dict[str, Any]]
    total: int
    metadata: Dict[str, Any] = {}
    dynamic_components: List[Dict[str, Any]] = Field(default_factory=list)
    applied_filters: Optional[Dict[str, Any]] = None


class ListApprovalsTool(BaseTool):
    """Return CapEx approvals awaiting action."""

    name = "list_approvals"
    description = (
        "List CapEx approvals (proposals with active workflows). "
        "Use my_approvals=true to get approvals assigned to the current user. "
        "For pending approvals, set my_approvals=true (status filter is handled automatically). "
        "The tool returns enriched proposal data with workflow information."
    )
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
        # Normalize status value - map common terms to workflow status values
        normalized_status = payload.status
        if normalized_status:
            normalized_status_lower = normalized_status.lower()
            # Map proposal status terms to workflow status
            if normalized_status_lower in ("pending", "pending approval", "pending approvals", "awaiting approval"):
                normalized_status = "running"  # Workflow runs with pending steps are "running"
            elif normalized_status_lower in ("approved", "completed"):
                normalized_status = "completed"
            elif normalized_status_lower in ("rejected", "failed"):
                normalized_status = "failed"

        result = await self._approval_service.list_approvals_for_user(
            user_id=context.user_id if payload.my_approvals else None,
            account_id=context.account_id,
            workspace_id=context.workspace_id,
            my_approvals=payload.my_approvals,
            status=normalized_status,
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
        items = data.get("items", [])

        # Build dynamic component if we have items
        dynamic_components: List[Dict[str, Any]] = []
        if items:
            # Use proposals-table component for approvals (they're enriched proposals)
            from api_gateway.mappers.finance.capex.proposal import CapExProposalMapper
            serialized_items = [CapExProposalMapper.transform_entity_to_response_dict(item) if isinstance(item, dict) and "proposal" in item else item for item in items]

            dynamic_components.append(
                build_dynamic_component(
                    component_type="proposals-table",
                    data=serialized_items,
                    actions=['details', 'approval']
                )
            )

        # Capture applied filters for UI display
        applied_filters = {
            k: v for k, v in {
                "status": payload.status,  # Show original status, not normalized
                "category": payload.category,
                "my_approvals": payload.my_approvals if payload.my_approvals else None,
                "search_term": payload.search_term,
            }.items() if v is not None
        }

        return ListApprovalsOutput(
            items=items,
            total=data.get("total", 0),
            metadata=result.metadata or {},
            dynamic_components=dynamic_components,
            applied_filters=applied_filters if applied_filters else None,
        )

    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        items = result.get("items") if isinstance(result, dict) else None
        applied_filters = result.get("applied_filters", {})

        if not items:
            # More helpful empty state message
            filter_parts = []
            if applied_filters.get("my_approvals"):
                filter_parts.append("assigned to you")
            if applied_filters.get("status"):
                status = applied_filters["status"]
                filter_parts.append(f"with status '{status}'")

            if filter_parts:
                return f"I couldn't find any approvals {' '.join(filter_parts)}. Try removing filters or checking a different status."
            else:
                return "I couldn't find any approvals. There may be no active approval workflows in this workspace."

        total = result.get("total", len(items))
        lines = [f"Found {total} approval{'s' if total != 1 else ''}:", ""]

        for item in items[:10]:
            # Handle both enriched proposal format and direct proposal format
            proposal = item.get("proposal") if isinstance(item.get("proposal"), dict) else item
            number = proposal.get("proposal_no") or proposal.get("id", "N/A")
            title = proposal.get("name", "Unnamed")
            status = proposal.get("status", "unknown").replace("_", " ")
            amount = proposal.get("total_cost") or proposal.get("amount")
            if amount:
                lines.append(f"• {number} – {title} (₹{amount:,.0f}, status: {status})")
            else:
                lines.append(f"• {number} – {title} (status: {status})")

        if total > 10:
            lines.extend(["", f"…and {total - 10} more"])

        return "\n".join(lines)
