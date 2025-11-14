"""
Approval matrix tool wrappers.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from core_platform.services.finance.capex.approval.approval_matrix_service import ApprovalMatrixService
from .base import BaseTool, ToolContext, ToolExecutionError, ToolInput, ToolOutput


class ListApprovalMatricesInput(ToolInput):
    active_only: bool = True


class ApprovalMatrixOutput(ToolOutput):
    id: str
    name: str
    priority: int
    conditions: Dict[str, Any]
    approval_levels: List[Dict[str, Any]]


class ListApprovalMatricesOutput(ToolOutput):
    items: List[ApprovalMatrixOutput]
    total: int


class ListApprovalMatricesTool(BaseTool):
    """Return CapEx approval matrices."""

    name = "list_approval_matrices"
    description = "List CapEx approval matrices for the current account/workspace."
    required_permissions: tuple[str, ...] = ()
    input_model = ListApprovalMatricesInput
    output_model = ListApprovalMatricesOutput

    def __init__(self, matrix_service: ApprovalMatrixService):
        self._matrix_service = matrix_service

    async def run(self, payload: ListApprovalMatricesInput, context: ToolContext) -> ListApprovalMatricesOutput:
        result = await self._matrix_service.list_matrices(
            account_id=context.account_id,
            workspace_id=context.workspace_id,
            playbook_id=context.playbook_id,
            active_only=payload.active_only,
        )

        if not result.success:
            raise ToolExecutionError(
                result.message,
                code="APPROVAL_MATRIX_ERROR",
                details={"errors": result.errors},
            )

        matrices = result.data or []
        items = [
            ApprovalMatrixOutput(
                id=str(matrix.id),
                name=matrix.name,
                priority=matrix.priority,
                conditions=matrix.conditions,
                approval_levels=matrix.approval_levels,
            )
            for matrix in matrices
        ]

        return ListApprovalMatricesOutput(items=items, total=len(items))

    def match_intent(self, message: str) -> Optional[Dict[str, Any]]:
        lower = message.lower()
        if "approval matrix" in lower or "approval matrices" in lower:
            payload: Dict[str, Any] = {}
            if "inactive" in lower or "all matrices" in lower:
                payload["active_only"] = False
            return payload
        return None

    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        items = result.get("items") if isinstance(result, dict) else None
        if not items:
            return "No approval matrices found."

        lines = [f"Found {len(items)} matrix{'es' if len(items) != 1 else ''}:", ""]
        for matrix in items[:10]:
            lines.append(
                f"• {matrix['name']} (priority {matrix['priority']}) – {len(matrix['approval_levels'])} level(s)"
            )

        if len(items) > 10:
            lines.extend(["", f"…and {len(items) - 10} more"])

        return "\n".join(lines)
