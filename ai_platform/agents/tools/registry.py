"""
Tool registry responsible for wiring and executing agent tools.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Dict, List

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.core.permission_service import PermissionService
from core_platform.services.finance.capex import BudgetQueryService, CapExProposalService
from .base import BaseTool, ToolContext, ToolExecutionError
from .budget import GetBudgetSummaryTool
from .proposals import GetProposalDetailTool, ListProposalsTool

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ToolDescriptor:
    """Metadata about a tool available in the registry."""

    name: str
    description: str
    required_permissions: tuple[str, ...]
    instance: BaseTool


class ToolRegistry:
    """
    Central registry for agent tools.

    Handles tool discovery, permission checks, and execution.
    """

    def __init__(self, session: AsyncSession):
        self._session = session
        self._permission_service = PermissionService(session)

        proposal_service = CapExProposalService(session)
        budget_service = BudgetQueryService(session)

        self._tools: Dict[str, ToolDescriptor] = {
            ListProposalsTool.name: ToolDescriptor(
                name=ListProposalsTool.name,
                description=ListProposalsTool.description,
                required_permissions=tuple(ListProposalsTool.required_permissions),
                instance=ListProposalsTool(proposal_service),
            ),
            GetProposalDetailTool.name: ToolDescriptor(
                name=GetProposalDetailTool.name,
                description=GetProposalDetailTool.description,
                required_permissions=tuple(GetProposalDetailTool.required_permissions),
                instance=GetProposalDetailTool(proposal_service),
            ),
            GetBudgetSummaryTool.name: ToolDescriptor(
                name=GetBudgetSummaryTool.name,
                description=GetBudgetSummaryTool.description,
                required_permissions=tuple(GetBudgetSummaryTool.required_permissions),
                instance=GetBudgetSummaryTool(budget_service),
            ),
        }

    def available_tools(self) -> List[Dict[str, Any]]:
        """Return metadata for all registered tools including JSON schemas."""
        return [
            self.describe_tool(name)
            for name in sorted(self._tools.keys())
        ]

    def describe_tool(self, name: str) -> Dict[str, Any]:
        """Return metadata for a single tool."""
        descriptor = self._tools.get(name)
        if not descriptor:
            raise ToolExecutionError(f"Unknown tool '{name}'", code="TOOL_NOT_FOUND")

        return {
            "name": descriptor.name,
            "description": descriptor.description,
            "required_permissions": descriptor.required_permissions,
            "input_schema": descriptor.instance.input_model.model_json_schema(),
            "output_schema": descriptor.instance.output_model.model_json_schema(),
        }

    async def list_accessible_tools(self, context: ToolContext) -> List[Dict[str, Any]]:
        """
        Return metadata for tools the caller can access.

        Authorization failures are silently ignored so that prompting logic only
        exposes tools the user can invoke.
        """
        accessible: List[Dict[str, Any]] = []
        for name, descriptor in self._tools.items():
            try:
                await self._authorize(descriptor, context)
            except ToolExecutionError:
                continue
            accessible.append(self.describe_tool(name))
        return accessible

    async def execute(self, tool_name: str, payload: Dict[str, Any], context: ToolContext) -> Dict[str, Any]:
        """
        Execute a tool by name.

        Args:
            tool_name: registered tool identifier
            payload: raw payload dictionary
            context: authenticated invocation context
        """
        descriptor = self._tools.get(tool_name)
        if not descriptor:
            raise ToolExecutionError(f"Unknown tool '{tool_name}'", code="TOOL_NOT_FOUND")

        if descriptor.required_permissions:
            await self._authorize(descriptor, context)

        try:
            parsed_payload = descriptor.instance.input_model.model_validate(payload)
        except Exception as exc:
            raise ToolExecutionError("Invalid tool payload", code="INVALID_PAYLOAD", details={"error": str(exc)}) from exc

        try:
            result = await descriptor.instance.run(parsed_payload, context)
        except ToolExecutionError:
            raise
        except Exception as exc:  # pragma: no cover
            logger.exception("Tool '%s' failed to execute", descriptor.name)
            raise ToolExecutionError(
                f"Tool '{descriptor.name}' failed to execute",
                code="TOOL_RUNTIME_ERROR",
                details={"error": str(exc)},
            ) from exc

        return result.model_dump()

    async def _authorize(self, descriptor: ToolDescriptor, context: ToolContext) -> None:
        """Ensure the caller has the required permissions for the tool."""
        if not descriptor.required_permissions:
            return

        user_permissions_result = await self._permission_service.get_user_permissions(
            user_id=context.user_id,
            account_id=context.account_id,
            workspace_id=context.workspace_id,
        )

        if user_permissions_result.success:
            permission_set = set(user_permissions_result.data or [])
            if any(admin_perm in permission_set for admin_perm in ("system.admin", "*.admin")):
                return
        else:
            logger.warning(
                "Failed to resolve user permissions before tool authorization",
                extra={
                    "tool": descriptor.name,
                    "user_id": str(context.user_id),
                    "account_id": str(context.account_id),
                    "workspace_id": str(context.workspace_id) if context.workspace_id else None,
                },
            )

        for permission in descriptor.required_permissions:
            permission_result = await self._permission_service.check_permission(
                user_id=context.user_id,
                permission_key=permission,
                account_id=context.account_id,
                workspace_id=context.workspace_id,
            )
            if not permission_result.success or not permission_result.data:
                raise ToolExecutionError(
                    "Insufficient permissions to execute tool",
                    code="PERMISSION_DENIED",
                    details={
                        "missing_permission": permission,
                        "tool": descriptor.name,
                    },
                )
