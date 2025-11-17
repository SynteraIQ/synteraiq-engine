"""
Workspace Management Tools

Tools for querying workspaces.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import Field

from core_platform.services.core.workspace_service import WorkspaceService
from core_platform.dynamic_components.component_builder import build_dynamic_component
from ..base import BaseTool, ToolContext, ToolExecutionError, ToolInput, ToolOutput

logger = logging.getLogger(__name__)


class ListWorkspacesInput(ToolInput):
    """Input for listing workspaces."""
    account_id: Optional[UUID] = None
    search_term: Optional[str] = None


class ListWorkspacesOutput(ToolOutput):
    """Output for list workspaces."""
    workspaces: List[Dict[str, Any]] = Field(default_factory=list)
    total_count: int = 0
    dynamic_components: List[Dict[str, Any]] = Field(default_factory=list)


class ListWorkspacesTool(BaseTool):
    """List workspaces in the account."""
    name = "list_workspaces"
    description = "List workspaces in the account"
    required_permissions = ("workspaces.read",)
    input_model = ListWorkspacesInput
    output_model = ListWorkspacesOutput
    
    def __init__(self, workspace_service: WorkspaceService):
        self._service = workspace_service
    
    async def run(self, payload: ListWorkspacesInput, context: ToolContext) -> ListWorkspacesOutput:
        account_id = payload.account_id or context.account_id
        
        result = await self._service.list_workspaces_with_result(
            account_id=account_id,
            search_term=payload.search_term,
            limit=50
        )
        
        if not result.success or not result.data:
            raise ToolExecutionError(
                result.message or "Failed to list workspaces",
                code="WORKSPACE_LIST_ERROR",
                details={"errors": result.errors}
            )
        
        workspaces_data = result.data.get("workspaces", [])
        total_count = result.data.get("total_count", 0)
        
        # Build dynamic component for workspaces table
        dynamic_components: List[Dict[str, Any]] = []
        if workspaces_data:
            dynamic_components.append(
                build_dynamic_component(
                    component_type="workspaces-table",
                    data=workspaces_data,
                )
            )
        
        return ListWorkspacesOutput(
            workspaces=workspaces_data,
            total_count=total_count,
            dynamic_components=dynamic_components
        )
    
    def match_intent(self, message: str) -> Optional[Dict[str, Any]]:
        lower = message.lower()
        if "workspace" not in lower:
            return None
        if not any(w in lower for w in ("list", "show", "all")):
            return None
        return {}


class GetWorkspaceDetailInput(ToolInput):
    """Input for getting workspace details."""
    workspace_id: Optional[UUID] = None
    workspace_slug: Optional[str] = None


class GetWorkspaceDetailOutput(ToolOutput):
    """Output for get workspace detail."""
    workspace: Dict[str, Any] = Field(default_factory=dict)
    members: List[Dict[str, Any]] = Field(default_factory=list)
    departments: List[Dict[str, Any]] = Field(default_factory=list)
    playbooks: List[Dict[str, Any]] = Field(default_factory=list)
    dynamic_components: List[Dict[str, Any]] = Field(default_factory=list)


class GetWorkspaceDetailTool(BaseTool):
    """Get detailed information about a workspace."""
    name = "get_workspace_detail"
    description = "Get detailed information about a workspace"
    required_permissions = ("workspaces.read",)
    input_model = GetWorkspaceDetailInput
    output_model = GetWorkspaceDetailOutput
    
    def __init__(self, workspace_service: WorkspaceService):
        self._service = workspace_service
    
    async def run(self, payload: GetWorkspaceDetailInput, context: ToolContext) -> GetWorkspaceDetailOutput:
        if not payload.workspace_id and not payload.workspace_slug:
            raise ToolExecutionError("workspace_id or workspace_slug required", code="MISSING_IDENTIFIER")
        
        result = await self._service.get_workspace_detail_with_result(
            workspace_id=payload.workspace_id,
            workspace_slug=payload.workspace_slug,
            account_id=context.account_id
        )
        
        if not result.success or not result.data:
            raise ToolExecutionError(
                result.message or "Failed to get workspace details",
                code="WORKSPACE_DETAIL_ERROR",
                details={"errors": result.errors}
            )
        
        workspace_data = result.data.get("workspace", {})
        members_data = result.data.get("members", [])
        departments_data = result.data.get("departments", [])
        playbooks_data = result.data.get("playbooks", [])
        
        # Build dynamic component for workspace details
        dynamic_components: List[Dict[str, Any]] = []
        if workspace_data:
            workspace_card_data = {
                **workspace_data,
                "members": members_data,
                "departments": departments_data,
                "playbooks": playbooks_data,
            }
            dynamic_components.append(
                build_dynamic_component(
                    component_type="workspace-details-card",
                    data=workspace_card_data,
                )
            )
        
        return GetWorkspaceDetailOutput(
            workspace=workspace_data,
            members=members_data,
            departments=departments_data,
            playbooks=playbooks_data,
            dynamic_components=dynamic_components
        )
    
    def match_intent(self, message: str) -> Optional[Dict[str, Any]]:
        lower = message.lower()
        if "workspace" not in lower:
            return None
        if not any(w in lower for w in ("detail", "info", "about")):
            return None
        return {}
