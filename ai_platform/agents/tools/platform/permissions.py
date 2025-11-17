"""
Permission Tools

Tools for checking permissions and listing available permissions.
NOTE: Currently returns simplified stubs - full implementation pending PermissionService enhancement.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import Field

from core_platform.services.core.permission_service import PermissionService
from ..base import BaseTool, ToolContext, ToolExecutionError, ToolInput, ToolOutput

logger = logging.getLogger(__name__)


class CheckUserPermissionsInput(ToolInput):
    """Input for checking user permissions."""
    user_id: Optional[UUID] = None
    email: Optional[str] = None
    resource: Optional[str] = None  # e.g., "proposals", "users"


class CheckUserPermissionsOutput(ToolOutput):
    """Output for check user permissions."""
    permissions: List[str] = Field(default_factory=list)
    roles: List[str] = Field(default_factory=list)
    can_access: Dict[str, bool] = Field(default_factory=dict)  # resource -> true/false


class CheckUserPermissionsTool(BaseTool):
    """Check what permissions a user has."""
    name = "check_user_permissions"
    description = "Check what permissions a user has"
    required_permissions = ("users.read", "roles.read")
    input_model = CheckUserPermissionsInput
    output_model = CheckUserPermissionsOutput
    
    def __init__(self, permission_service: PermissionService):
        self._service = permission_service
    
    async def run(self, payload: CheckUserPermissionsInput, context: ToolContext) -> CheckUserPermissionsOutput:
        if not payload.user_id and not payload.email:
            raise ToolExecutionError("user_id or email required", code="MISSING_IDENTIFIER")
        
        # TODO: PermissionService needs check_user_permissions_with_result() method
        logger.info(
            "CheckUserPermissionsTool: Full implementation pending - returning stub",
            extra={"request_id": context.request_id}
        )
        
        return CheckUserPermissionsOutput(
            permissions=[],
            roles=[],
            can_access={}
        )
    
    def match_intent(self, message: str) -> Optional[Dict[str, Any]]:
        lower = message.lower()
        if "permission" not in lower and "access" not in lower:
            return None
        if "user" not in lower:
            return None
        return {}
    
    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        return "Permission checking is not yet fully implemented. Use 'get_user_detail' to see a user's roles and permissions."


class ListPermissionsInput(ToolInput):
    """Input for listing permissions."""
    category: Optional[str] = None  # users, roles, proposals, etc.
    search_term: Optional[str] = None


class ListPermissionsOutput(ToolOutput):
    """Output for list permissions."""
    permissions: List[Dict[str, Any]] = Field(default_factory=list)
    categories: List[str] = Field(default_factory=list)


class ListPermissionsTool(BaseTool):
    """List all available permissions in the system."""
    name = "list_permissions"
    description = "List all available permissions in the system"
    required_permissions = ("permissions.read",)
    input_model = ListPermissionsInput
    output_model = ListPermissionsOutput
    
    def __init__(self, permission_service: PermissionService):
        self._service = permission_service
    
    async def run(self, payload: ListPermissionsInput, context: ToolContext) -> ListPermissionsOutput:
        # TODO: PermissionService needs list_permissions_with_result() method
        logger.info(
            "ListPermissionsTool: Full implementation pending - returning stub",
            extra={"request_id": context.request_id}
        )
        
        return ListPermissionsOutput(
            permissions=[],
            categories=[]
        )
    
    def match_intent(self, message: str) -> Optional[Dict[str, Any]]:
        lower = message.lower()
        if "permission" not in lower:
            return None
        if not any(w in lower for w in ("list", "show", "all", "what")):
            return None
        return {}
    
    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        return "Permission listing is not yet fully implemented. This feature will show all available system permissions organized by category."
