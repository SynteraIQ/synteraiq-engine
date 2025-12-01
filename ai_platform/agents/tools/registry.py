"""
Tool registry responsible for wiring and executing agent tools.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.core.permission_service import PermissionService
from core_platform.services.core.user_service import UserService
from core_platform.services.core.role_service import RoleService
from core_platform.services.core.department_service import DepartmentService
from core_platform.services.core.workspace_service import WorkspaceService
from core_platform.services.audit.event_store_service import EventStoreService
from core_platform.services.finance.capex import BudgetQueryService, CapExProposalService
from core_platform.services.finance.capex.budget.analytics_service import BudgetAnalyticsService
from core_platform.services.finance.capex.approval.approval_query_service import ApprovalQueryService
from core_platform.services.finance.capex.approval.approval_matrix_service import ApprovalMatrixService
from core_platform.services.finance.capex.aop.aop_project_service import AOPProjectService
from core_platform.services.finance.capex.aop.aop_upload_service import AOPUploadService
from core_platform.repositories.finance.capex import ApprovalMatrixRepository
from core_platform.repositories.core.business_role import BusinessRoleRepository
from .cache import (
    CACHEABLE_TOOLS,
    build_tool_cache_payload,
    get_cached_tool_response,
    set_cached_tool_response,
)
from .base import BaseTool, ToolContext, ToolExecutionError
from .budget import (
    GetAOPUploadHistoryTool,
    GetBudgetSummaryTool,
    GetDepartmentBudgetTool,
    GetProjectBudgetTool,
    GetWorkspaceBudgetSummaryTool,
    ListWorkspaceProjectsTool,
)
from .budget_movements import ListBudgetMovementsTool
from .proposals import (
    GetProposalDetailTool,
    ListProposalsTool,
    GetApprovalStepsTool,
    CreateProposalTool,
    EditProposalTool,
    ProposalWorkflowStepActionTool,
)
from .approvals import ListApprovalsTool
from .aop_projects import ListAOPProjectsTool, GetAOPProjectStatusSummaryTool
from .approval_matrix import ListApprovalMatricesTool
from .budget_analytics import (
    CompareFiscalYearsTool,
    GetTopBudgetConsumersTool,
    GetCategoryDistributionTool,
    GetBudgetHealthTool,
)
from .platform import (
    ListUsersTool,
    GetUserDetailTool,
    ListRolesTool,
    GetRoleDetailTool,
    GetUserRolesTool,
    ListDepartmentsTool,
    GetDepartmentDetailTool,
    GetDepartmentMembersTool,
    ListWorkspacesTool,
    GetWorkspaceDetailTool,
    QueryAuditLogsTool,
    GetUserActivityTool,
    CheckUserPermissionsTool,
    ListPermissionsTool,
)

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

        # Core platform services
        user_service = UserService(session)
        role_service = RoleService(session)
        department_service = DepartmentService(session)
        workspace_service = WorkspaceService(session)
        audit_service = EventStoreService(session)

        # CapEx services
        proposal_service = CapExProposalService(session)
        budget_service = BudgetQueryService(session)
        budget_analytics_service = BudgetAnalyticsService(session)
        approval_service = ApprovalQueryService(session)
        matrix_service = ApprovalMatrixService(
            matrix_repo=ApprovalMatrixRepository(session),
            business_role_repo=BusinessRoleRepository(session),
        )
        aop_service = AOPProjectService(session)
        upload_service = AOPUploadService(session)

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
                instance=GetBudgetSummaryTool(budget_analytics_service),
            ),
            GetProjectBudgetTool.name: ToolDescriptor(
                name=GetProjectBudgetTool.name,
                description=GetProjectBudgetTool.description,
                required_permissions=tuple(GetProjectBudgetTool.required_permissions),
                instance=GetProjectBudgetTool(aop_service),
            ),
            GetDepartmentBudgetTool.name: ToolDescriptor(
                name=GetDepartmentBudgetTool.name,
                description=GetDepartmentBudgetTool.description,
                required_permissions=tuple(GetDepartmentBudgetTool.required_permissions),
                instance=GetDepartmentBudgetTool(budget_analytics_service),
            ),
            ListWorkspaceProjectsTool.name: ToolDescriptor(
                name=ListWorkspaceProjectsTool.name,
                description=ListWorkspaceProjectsTool.description,
                required_permissions=tuple(ListWorkspaceProjectsTool.required_permissions),
                instance=ListWorkspaceProjectsTool(aop_service),
            ),
            GetWorkspaceBudgetSummaryTool.name: ToolDescriptor(
                name=GetWorkspaceBudgetSummaryTool.name,
                description=GetWorkspaceBudgetSummaryTool.description,
                required_permissions=tuple(GetWorkspaceBudgetSummaryTool.required_permissions),
                instance=GetWorkspaceBudgetSummaryTool(aop_service),
            ),
            GetAOPUploadHistoryTool.name: ToolDescriptor(
                name=GetAOPUploadHistoryTool.name,
                description=GetAOPUploadHistoryTool.description,
                required_permissions=tuple(GetAOPUploadHistoryTool.required_permissions),
                instance=GetAOPUploadHistoryTool(upload_service),
            ),
            ListBudgetMovementsTool.name: ToolDescriptor(
                name=ListBudgetMovementsTool.name,
                description=ListBudgetMovementsTool.description,
                required_permissions=tuple(ListBudgetMovementsTool.required_permissions),
                instance=ListBudgetMovementsTool(budget_service),
            ),
            ListApprovalsTool.name: ToolDescriptor(
                name=ListApprovalsTool.name,
                description=ListApprovalsTool.description,
                required_permissions=tuple(ListApprovalsTool.required_permissions),
                instance=ListApprovalsTool(approval_service),
            ),
            ListApprovalMatricesTool.name: ToolDescriptor(
                name=ListApprovalMatricesTool.name,
                description=ListApprovalMatricesTool.description,
                required_permissions=tuple(ListApprovalMatricesTool.required_permissions),
                instance=ListApprovalMatricesTool(matrix_service),
            ),
            GetAOPProjectStatusSummaryTool.name: ToolDescriptor(
                name=GetAOPProjectStatusSummaryTool.name,
                description=GetAOPProjectStatusSummaryTool.description,
                required_permissions=tuple(GetAOPProjectStatusSummaryTool.required_permissions),
                instance=GetAOPProjectStatusSummaryTool(aop_service),
            ),
            ListAOPProjectsTool.name: ToolDescriptor(
                name=ListAOPProjectsTool.name,
                description=ListAOPProjectsTool.description,
                required_permissions=tuple(ListAOPProjectsTool.required_permissions),
                instance=ListAOPProjectsTool(aop_service, department_service),
            ),
            GetApprovalStepsTool.name: ToolDescriptor(
                name=GetApprovalStepsTool.name,
                description=GetApprovalStepsTool.description,
                required_permissions=tuple(GetApprovalStepsTool.required_permissions),
                instance=GetApprovalStepsTool(proposal_service),
            ),
            CreateProposalTool.name: ToolDescriptor(
                name=CreateProposalTool.name,
                description=CreateProposalTool.description,
                required_permissions=tuple(CreateProposalTool.required_permissions),
                instance=CreateProposalTool(),
            ),
            EditProposalTool.name: ToolDescriptor(
                name=EditProposalTool.name,
                description=EditProposalTool.description,
                required_permissions=tuple(EditProposalTool.required_permissions),
                instance=EditProposalTool(proposal_service),
            ),
            ProposalWorkflowStepActionTool.name: ToolDescriptor(
                name=ProposalWorkflowStepActionTool.name,
                description=ProposalWorkflowStepActionTool.description,
                required_permissions=tuple(ProposalWorkflowStepActionTool.required_permissions),
                instance=ProposalWorkflowStepActionTool(),
            ),
            # Budget analytics tools
            CompareFiscalYearsTool.name: ToolDescriptor(
                name=CompareFiscalYearsTool.name,
                description=CompareFiscalYearsTool.description,
                required_permissions=tuple(CompareFiscalYearsTool.required_permissions),
                instance=CompareFiscalYearsTool(budget_analytics_service),
            ),
            GetTopBudgetConsumersTool.name: ToolDescriptor(
                name=GetTopBudgetConsumersTool.name,
                description=GetTopBudgetConsumersTool.description,
                required_permissions=tuple(GetTopBudgetConsumersTool.required_permissions),
                instance=GetTopBudgetConsumersTool(budget_analytics_service),
            ),
            GetCategoryDistributionTool.name: ToolDescriptor(
                name=GetCategoryDistributionTool.name,
                description=GetCategoryDistributionTool.description,
                required_permissions=tuple(GetCategoryDistributionTool.required_permissions),
                instance=GetCategoryDistributionTool(budget_analytics_service),
            ),
            GetBudgetHealthTool.name: ToolDescriptor(
                name=GetBudgetHealthTool.name,
                description=GetBudgetHealthTool.description,
                required_permissions=tuple(GetBudgetHealthTool.required_permissions),
                instance=GetBudgetHealthTool(budget_analytics_service),
            ),
            # Core platform tools
            ListUsersTool.name: ToolDescriptor(
                name=ListUsersTool.name,
                description=ListUsersTool.description,
                required_permissions=tuple(ListUsersTool.required_permissions),
                instance=ListUsersTool(user_service),
            ),
            GetUserDetailTool.name: ToolDescriptor(
                name=GetUserDetailTool.name,
                description=GetUserDetailTool.description,
                required_permissions=tuple(GetUserDetailTool.required_permissions),
                instance=GetUserDetailTool(user_service),
            ),
            ListRolesTool.name: ToolDescriptor(
                name=ListRolesTool.name,
                description=ListRolesTool.description,
                required_permissions=tuple(ListRolesTool.required_permissions),
                instance=ListRolesTool(role_service),
            ),
            GetRoleDetailTool.name: ToolDescriptor(
                name=GetRoleDetailTool.name,
                description=GetRoleDetailTool.description,
                required_permissions=tuple(GetRoleDetailTool.required_permissions),
                instance=GetRoleDetailTool(role_service),
            ),
            GetUserRolesTool.name: ToolDescriptor(
                name=GetUserRolesTool.name,
                description=GetUserRolesTool.description,
                required_permissions=tuple(GetUserRolesTool.required_permissions),
                instance=GetUserRolesTool(role_service),
            ),
            ListDepartmentsTool.name: ToolDescriptor(
                name=ListDepartmentsTool.name,
                description=ListDepartmentsTool.description,
                required_permissions=tuple(ListDepartmentsTool.required_permissions),
                instance=ListDepartmentsTool(department_service),
            ),
            GetDepartmentDetailTool.name: ToolDescriptor(
                name=GetDepartmentDetailTool.name,
                description=GetDepartmentDetailTool.description,
                required_permissions=tuple(GetDepartmentDetailTool.required_permissions),
                instance=GetDepartmentDetailTool(department_service),
            ),
            GetDepartmentMembersTool.name: ToolDescriptor(
                name=GetDepartmentMembersTool.name,
                description=GetDepartmentMembersTool.description,
                required_permissions=tuple(GetDepartmentMembersTool.required_permissions),
                instance=GetDepartmentMembersTool(department_service),
            ),
            ListWorkspacesTool.name: ToolDescriptor(
                name=ListWorkspacesTool.name,
                description=ListWorkspacesTool.description,
                required_permissions=tuple(ListWorkspacesTool.required_permissions),
                instance=ListWorkspacesTool(workspace_service),
            ),
            GetWorkspaceDetailTool.name: ToolDescriptor(
                name=GetWorkspaceDetailTool.name,
                description=GetWorkspaceDetailTool.description,
                required_permissions=tuple(GetWorkspaceDetailTool.required_permissions),
                instance=GetWorkspaceDetailTool(workspace_service),
            ),
            QueryAuditLogsTool.name: ToolDescriptor(
                name=QueryAuditLogsTool.name,
                description=QueryAuditLogsTool.description,
                required_permissions=tuple(QueryAuditLogsTool.required_permissions),
                instance=QueryAuditLogsTool(audit_service),
            ),
            GetUserActivityTool.name: ToolDescriptor(
                name=GetUserActivityTool.name,
                description=GetUserActivityTool.description,
                required_permissions=tuple(GetUserActivityTool.required_permissions),
                instance=GetUserActivityTool(audit_service),
            ),
            CheckUserPermissionsTool.name: ToolDescriptor(
                name=CheckUserPermissionsTool.name,
                description=CheckUserPermissionsTool.description,
                required_permissions=tuple(CheckUserPermissionsTool.required_permissions),
                instance=CheckUserPermissionsTool(self._permission_service),
            ),
            ListPermissionsTool.name: ToolDescriptor(
                name=ListPermissionsTool.name,
                description=ListPermissionsTool.description,
                required_permissions=tuple(ListPermissionsTool.required_permissions),
                instance=ListPermissionsTool(self._permission_service),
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

        cache_options = CACHEABLE_TOOLS.get(descriptor.name)
        cache_payload = None
        if cache_options:
            cache_payload = build_tool_cache_payload(
                parsed_payload,
                context,
                include_user_scope=cache_options.get("include_user_scope", True),
            )
            cached_data = await get_cached_tool_response(
                tool_name=descriptor.name,
                payload=cache_payload,
                context=context,
            )
            if cached_data:
                logger.info(
                    "Tool cache hit",
                    extra={
                        "tool": descriptor.name,
                        "user_id": str(context.user_id),
                        "account_id": str(context.account_id),
                        "workspace_id": str(context.workspace_id) if context.workspace_id else None,
                        "request_id": context.request_id,
                    },
                )
                return cached_data

        start_time = datetime.utcnow()
        try:
            result = await descriptor.instance.run(parsed_payload, context)
            if cache_options and cache_payload:
                await set_cached_tool_response(
                    tool_name=descriptor.name,
                    payload=cache_payload,
                    context=context,
                    result=result,
                )
        except ToolExecutionError as exc:
            logger.warning(
                "Tool execution failed",
                extra={
                    "tool": descriptor.name,
                    "user_id": str(context.user_id),
                    "account_id": str(context.account_id),
                    "workspace_id": str(context.workspace_id) if context.workspace_id else None,
                    "request_id": context.request_id,
                    "code": exc.code,
                },
            )
            raise
        except Exception as exc:  # pragma: no cover
            logger.exception(
                "Tool '%s' raised unexpected error",
                descriptor.name,
                extra={
                    "tool": descriptor.name,
                    "user_id": str(context.user_id),
                    "account_id": str(context.account_id),
                    "workspace_id": str(context.workspace_id) if context.workspace_id else None,
                    "request_id": context.request_id,
                },
            )
            raise ToolExecutionError(
                f"Tool '{descriptor.name}' failed to execute",
                code="TOOL_RUNTIME_ERROR",
                details={"error": str(exc)},
            ) from exc
        finally:
            duration_ms = int((datetime.utcnow() - start_time).total_seconds() * 1000)
            logger.info(
                "Tool execution finished",
                extra={
                    "tool": descriptor.name,
                    "user_id": str(context.user_id),
                    "account_id": str(context.account_id),
                    "workspace_id": str(context.workspace_id) if context.workspace_id else None,
                    "request_id": context.request_id,
                    "duration_ms": duration_ms,
                },
            )

        # Log before model_dump
        if hasattr(result, 'dynamic_components'):
            logger.info(
                f"📦 REGISTRY: Tool '{descriptor.name}' result has dynamic_components attribute",
                extra={
                    "tool_name": descriptor.name,
                    "has_dynamic_components": hasattr(result, 'dynamic_components'),
                    "dynamic_components_value": getattr(result, 'dynamic_components', None),
                    "dynamic_components_count": len(getattr(result, 'dynamic_components', [])),
                }
            )

        raw_result = result.model_dump()
        logger.info(
            f"📤 REGISTRY: Returning dumped result for tool '{descriptor.name}'"
        )
        logger.info({
                "tool_name": descriptor.name,
                "result_keys": list(raw_result.keys()) if isinstance(raw_result, dict) else [],
                "has_dynamic_components_key": "dynamic_components" in raw_result if isinstance(raw_result, dict) else False,
                "dynamic_components_in_result": raw_result.get("dynamic_components") if isinstance(raw_result, dict) else None,
            })
        return raw_result

    def get_tool_instance(self, name: str) -> BaseTool:
        descriptor = self._tools.get(name)
        if not descriptor:
            raise ToolExecutionError(f"Unknown tool '{name}'", code="TOOL_NOT_FOUND")
        return descriptor.instance

    def list_all(self) -> List[ToolDescriptor]:
        """Return all registered tool descriptors (no auth applied)."""
        return list(self._tools.values())

    def get(self, name: str) -> Optional[BaseTool]:
        """Return tool instance by name or None."""
        descriptor = self._tools.get(name)
        return descriptor.instance if descriptor else None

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

    async def list_accessible_tool_instances(self, context: ToolContext) -> List[BaseTool]:
        accessible: List[BaseTool] = []
        for descriptor in self._tools.values():
            try:
                if descriptor.required_permissions:
                    await self._authorize(descriptor, context)
                accessible.append(descriptor.instance)
            except ToolExecutionError:
                continue
        return accessible

    def build_tool_context(
        self,
        *,
        user_id: UUID,
        account_id: UUID,
        workspace_id: Optional[UUID],
        playbook_id: Optional[UUID] = None,
        locale: Optional[str] = None,
        request_id: Optional[str] = None,
        row_context: Optional[Dict[str, Any]] = None,
    ) -> ToolContext:
        return ToolContext(
            user_id=user_id,
            account_id=account_id,
            workspace_id=workspace_id,
            playbook_id=playbook_id,
            locale=locale,
            request_id=request_id,
            row_context=row_context,
        )
