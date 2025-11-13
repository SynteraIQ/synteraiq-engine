"""
Proposal-related agent tools.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from uuid import UUID

from core_platform.services.finance.capex import CapExProposalService
from .base import BaseTool, ToolContext, ToolExecutionError, ToolInput, ToolOutput


class ListProposalsInput(ToolInput):
    status: Optional[str] = None
    priority: Optional[str] = None
    limit: int = 50
    offset: int = 0


class ListProposalsOutput(ToolOutput):
    items: List[Dict[str, Any]]
    total: int
    workspace: Optional[Dict[str, Any]] = None
    metadata: Dict[str, Any] = {}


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

    def __init__(self, proposal_service: CapExProposalService):
        self._proposal_service = proposal_service

    async def run(self, payload: ListProposalsInput, context: ToolContext) -> ListProposalsOutput:
        result = await self._proposal_service.list_proposals(
            account_id=context.account_id,
            workspace_id=context.workspace_id,
            status=payload.status,
            priority=payload.priority,
            limit=payload.limit,
            offset=payload.offset,
        )

        if not result.success:
            raise ToolExecutionError(
                result.message,
                code="PROPOSAL_SERVICE_ERROR",
                details={"errors": result.errors, "status": result.status.value},
            )

        data = result.data or {}
        return ListProposalsOutput(
            items=data.get("items", []),
            total=data.get("total", 0),
            workspace=data.get("workspace"),
            metadata=result.metadata or {},
        )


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
