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

    def __init__(self, approval_service: ApprovalQueryService):
        self._approval_service = approval_service

    async def run(self, payload: ListApprovalsInput, context: ToolContext) -> ListApprovalsOutput:
        # For "pending approvals assigned to me", the LLM should set my_approvals=true
        # The service handles the workflow status filtering internally
        # Only pass status if explicitly provided and not for pending approvals
        status_to_use = None
        if payload.status and not payload.my_approvals:
            # Only use status filter if not filtering by my_approvals
            # Normalize common terms
            status_lower = payload.status.lower()
            if status_lower in ("pending", "pending approval", "pending approvals", "awaiting approval"):
                status_to_use = "running"  # Workflow runs with pending steps are "running"
            elif status_lower in ("approved", "completed"):
                status_to_use = "completed"
            elif status_lower in ("rejected", "failed"):
                status_to_use = "failed"
            else:
                status_to_use = payload.status

        result = await self._approval_service.list_approvals_for_user(
            user_id=context.user_id if payload.my_approvals else None,
            account_id=context.account_id,
            workspace_id=context.workspace_id,
            my_approvals=payload.my_approvals,
            status=status_to_use,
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

        # Capture applied filters for UI display - only when useful for refinement
        # Don't show filters for simple queries (e.g., "my pending approvals" = just my_approvals)
        # Only show when there are multiple filters or when it adds value
        applied_filters = {}
        filter_count = 0

        if payload.category:
            applied_filters["category"] = payload.category
            filter_count += 1
        if payload.search_term:
            applied_filters["search"] = payload.search_term
            filter_count += 1
        # Only include status if it's user-friendly and not redundant with my_approvals
        if payload.status and not payload.my_approvals:
            # Map internal status back to user-friendly terms
            status_lower = payload.status.lower()
            if status_lower == "running":
                applied_filters["status"] = "pending"
            elif status_lower in ("completed", "approved"):
                applied_filters["status"] = "approved"
            elif status_lower in ("failed", "rejected"):
                applied_filters["status"] = "rejected"
            else:
                applied_filters["status"] = payload.status
            filter_count += 1

        # Only include my_approvals if there are other filters (otherwise it's obvious from context)
        if payload.my_approvals and filter_count > 0:
            applied_filters["my_approvals"] = True

        # Only return applied_filters if there are 2+ filters (useful for refinement)
        # or if there's a search term (users might want to clear it)
        return ListApprovalsOutput(
            items=items,
            total=data.get("total", 0),
            metadata=result.metadata or {},
            dynamic_components=dynamic_components,
            applied_filters=applied_filters if len(applied_filters) >= 2 or payload.search_term else None,
        )

    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        items = result.get("items") if isinstance(result, dict) else None

        if not items:
            # Simple, helpful message without mentioning filters
            return "I couldn't find any approvals matching your request. There may be no pending approvals assigned to you, or no active approval workflows in this workspace."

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
