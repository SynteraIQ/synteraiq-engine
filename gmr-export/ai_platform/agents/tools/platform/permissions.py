"""
Permission Tools

Tools for checking permissions and listing available permissions.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import Field

from core_platform.services.core.permission_service import PermissionService
from core_platform.dynamic_components.component_builder import build_dynamic_component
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
    dynamic_components: List[Dict[str, Any]] = Field(default_factory=list)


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

        result = await self._service.check_user_permissions_with_result(
            user_id=payload.user_id,
            email=payload.email,
            resource=payload.resource
        )

        if not result.success or not result.data:
            raise ToolExecutionError(
                result.message or "Failed to check user permissions",
                code="PERMISSION_CHECK_ERROR",
                details={"errors": result.errors}
            )

        permissions_data = result.data.get("permissions", [])
        roles_data = result.data.get("roles", [])
        can_access_data = result.data.get("can_access", {})

        # Build dynamic component for user permissions
        dynamic_components: List[Dict[str, Any]] = []
        if permissions_data:
            dynamic_components.append(
                build_dynamic_component(
                    component_type="user-permissions-list",
                    data={
                        "permissions": permissions_data,
                        "roles": roles_data,
                        "can_access": can_access_data,
                    },
                )
            )

        return CheckUserPermissionsOutput(
            permissions=permissions_data,
            roles=roles_data,
            can_access=can_access_data,
            dynamic_components=dynamic_components
        )

    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        # If dynamic components exist, return minimal intro text
        if result.get("dynamic_components"):
            permissions = result.get("permissions", [])
            roles = result.get("roles", [])
            return f"Here are the user's {len(permissions)} permission{'s' if len(permissions) != 1 else ''} via {len(roles)} role{'s' if len(roles) != 1 else ''}:"

        # Fallback: full text for clients without component support
        if not isinstance(result, dict):
            return None

        permissions = result.get("permissions", [])
        roles = result.get("roles", [])
        can_access = result.get("can_access", {})

        if not permissions:
            return "User has no permissions assigned."

        lines = [f"User has {len(permissions)} permission(s) via {len(roles)} role(s):"]

        # Show roles
        if roles:
            lines.append(f"\nRoles:")
            for role in roles:
                lines.append(f"  {role}")

        # Show access for resource if specified
        if can_access:
            lines.append(f"\nAccess to resource:")
            for action, has_access in can_access.items():
                status = "Y" if has_access else "N"
                lines.append(f"  {status} {action}")

        # Show some permissions
        if len(permissions) <= 10:
            lines.append(f"\nPermissions:")
            for perm in permissions:
                lines.append(f"  {perm}")
        else:
            lines.append(f"\nShowing first 10 of {len(permissions)} permissions:")
            for perm in permissions[:10]:
                lines.append(f"  {perm}")

        return "\n".join(lines)


class ListPermissionsInput(ToolInput):
    """Input for listing permissions."""
    category: Optional[str] = None  # users, roles, proposals, etc.
    search_term: Optional[str] = None


class ListPermissionsOutput(ToolOutput):
    """Output for list permissions."""
    permissions: List[Dict[str, Any]] = Field(default_factory=list)
    categories: List[str] = Field(default_factory=list)
    total_count: int = 0
    dynamic_components: List[Dict[str, Any]] = Field(default_factory=list)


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
        result = await self._service.list_permissions_with_result(
            category=payload.category,
            search_term=payload.search_term,
            account_id=context.account_id
        )

        if not result.success or not result.data:
            raise ToolExecutionError(
                result.message or "Failed to list permissions",
                code="PERMISSION_LIST_ERROR",
                details={"errors": result.errors}
            )

        permissions_data = result.data.get("permissions", [])
        categories_data = result.data.get("categories", [])
        total_count = result.data.get("total_count", 0)

        # Build dynamic component for permissions matrix
        dynamic_components: List[Dict[str, Any]] = []
        if permissions_data:
            dynamic_components.append(
                build_dynamic_component(
                    component_type="permissions-matrix",
                    data={
                        "permissions": permissions_data,
                        "categories": categories_data,
                    },
                )
            )

        return ListPermissionsOutput(
            permissions=permissions_data,
            categories=categories_data,
            total_count=total_count,
            dynamic_components=dynamic_components
        )

    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        # If dynamic components exist, return minimal intro text
        if result.get("dynamic_components"):
            total = result.get("total_count", 0)
            categories = result.get("categories", [])
            return f"Here are {total} permission{'s' if total != 1 else ''} across {len(categories)} categories:"

        # Fallback: full text for clients without component support
        if not isinstance(result, dict):
            return None

        total = result.get("total_count", 0)
        categories = result.get("categories", [])
        permissions = result.get("permissions", [])

        if total == 0:
            return "No permissions found."

        lines = [f"Found {total} permission(s) across {len(categories)} categories:"]

        # Show categories
        if categories:
            lines.append(f"\nCategories: {', '.join(categories)}")

        # Group permissions by category
        by_category = {}
        for perm in permissions:
            cat = perm.get("category", "uncategorized")
            if cat not in by_category:
                by_category[cat] = []
            by_category[cat].append(perm)

        # Show first few from each category
        lines.append("")
        for cat, perms in sorted(by_category.items())[:5]:  # Show first 5 categories
            lines.append(f"{cat}:")
            for perm in perms[:3]:  # Show first 3 from each
                key = perm.get("key", "")
                desc = perm.get("description", "")
                lines.append(f"  {key} - {desc}" if desc else f"  {key}")
            if len(perms) > 3:
                lines.append(f"  ... and {len(perms) - 3} more in this category")

        if len(by_category) > 5:
            lines.append(f"\n... and {len(by_category) - 5} more categories")

        return "\n".join(lines)
