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
    suggestions: List[str] = Field(default_factory=list)


class ListApprovalsTool(BaseTool):
    """Return CapEx approvals awaiting action."""

    name = "list_approvals"
    description = (
        "List approval tasks assigned to the user (items in their approval queue). "
        "Use this for 'my approvals', 'my pending approvals', 'what needs my approval', 'approval queue'. "
        "Set my_approvals=true to get approvals assigned to the current user. "
        "NOTE: This is different from list_proposals. Use list_proposals for 'show proposals' or 'pending proposals'."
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

        # Generate contextual suggestions
        suggestions = self._generate_suggestions(items, payload)

        return ListApprovalsOutput(
            items=items,
            total=data.get("total", 0),
            metadata=result.metadata or {},
            dynamic_components=dynamic_components,
            suggestions=suggestions,
        )

    def _generate_suggestions(self, items: List[Dict], payload: ListApprovalsInput) -> List[str]:
        """Generate contextual follow-up suggestions."""
        suggestions = []

        if items:
            # Suggest viewing first approval's details
            first_item = items[0]
            proposal = first_item.get("proposal") if isinstance(first_item.get("proposal"), dict) else first_item
            first_no = proposal.get("proposal_no") or proposal.get("name", "")
            if first_no:
                suggestions.append(f"View approval steps for {first_no}")

        if payload.my_approvals:
            suggestions.append("Show all pending proposals")
        else:
            suggestions.append("Show my pending approvals")

        suggestions.append("Show budget summary")
        return suggestions[:3]

    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        items = result.get("items") if isinstance(result, dict) else None

        if not items:
            return "No pending approvals found. You're all caught up! 🎉"

        total = result.get("total", len(items))

        # Calculate total value
        total_value = 0
        for item in items:
            proposal = item.get("proposal") if isinstance(item.get("proposal"), dict) else item
            amount = proposal.get("total_cost") or proposal.get("amount") or 0
            total_value += amount

        lines = [
            f"## {total} Approval{'s' if total != 1 else ''} Pending Your Review",
            "",
        ]

        if total_value > 0:
            # Format total value
            if total_value >= 10000000:  # 1 Cr
                value_display = f"₹{total_value/10000000:.1f} Cr"
            elif total_value >= 100000:  # 1 Lakh
                value_display = f"₹{total_value/100000:.1f} L"
            else:
                value_display = f"₹{total_value:,.0f}"
            lines.append(f"**Total value:** {value_display}")
            lines.append("")

        for item in items[:8]:
            proposal = item.get("proposal") if isinstance(item.get("proposal"), dict) else item
            number = proposal.get("proposal_no") or proposal.get("id", "N/A")
            title = proposal.get("name", "Unnamed")
            status = proposal.get("status", "unknown").replace("_", " ")
            amount = proposal.get("total_cost") or proposal.get("amount")
            department = proposal.get("department_name", "")

            # Priority indicator
            priority = proposal.get("priority", "").lower()
            priority_emoji = {"high": "🔴", "medium": "🟡", "low": "🟢"}.get(priority, "⏳")

            if amount:
                if amount >= 10000000:
                    amount_display = f"₹{amount/10000000:.1f}Cr"
                elif amount >= 100000:
                    amount_display = f"₹{amount/100000:.1f}L"
                else:
                    amount_display = f"₹{amount:,.0f}"
                lines.append(f"  {priority_emoji} **{number}** — {title}")
                lines.append(f"      {amount_display} | {department}")
            else:
                lines.append(f"  {priority_emoji} **{number}** — {title}")
                if department:
                    lines.append(f"      {department}")

        if total > 8:
            lines.append(f"  ...and {total - 8} more awaiting review")

        # Add suggestions
        suggestions = result.get("suggestions", [])
        if suggestions:
            lines.append("")
            lines.append("**Quick actions:**")
            for suggestion in suggestions[:3]:
                lines.append(f"  → {suggestion}")

        return "\n".join(lines)
