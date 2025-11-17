"""
Role Management Tools

Tools for querying roles and role assignments.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import Field

from core_platform.services.core.role_service import RoleService
from core_platform.dynamic_components.component_builder import build_dynamic_component
from ..base import BaseTool, ToolContext, ToolExecutionError, ToolInput, ToolOutput

logger = logging.getLogger(__name__)


# =============================================================================
# List Roles Tool
# =============================================================================

class ListRolesInput(ToolInput):
    """Input for listing roles."""

    account_id: Optional[UUID] = Field(default=None, description="Filter by account")
    scope: Optional[str] = Field(default=None, description="Filter by scope (system, account, workspace)")
    search_term: Optional[str] = Field(default=None, description="Search by role name")


class ListRolesOutput(ToolOutput):
    """Output for list roles."""

    roles: List[Dict[str, Any]] = Field(default_factory=list)
    total_count: int = Field(default=0)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    dynamic_components: List[Dict[str, Any]] = Field(default_factory=list)
    applied_filters: Optional[Dict[str, Any]] = None


class ListRolesTool(BaseTool):
    """List roles in the system."""

    name = "list_roles"
    description = "List roles in the system with optional filtering by scope"
    required_permissions = ("roles.read",)
    input_model = ListRolesInput
    output_model = ListRolesOutput

    def __init__(self, role_service: RoleService):
        self._service = role_service

    async def run(self, payload: ListRolesInput, context: ToolContext) -> ListRolesOutput:
        """Execute the tool to list roles."""
        try:
            # Default to context account_id if not provided
            account_id = payload.account_id or context.account_id

            result = await self._service.list_roles_with_result(
                account_id=account_id,
                scope=payload.scope,
                search_term=payload.search_term,
                include_system=True
            )

            if not result.success or not result.data:
                raise ToolExecutionError(
                    result.message or "Failed to list roles",
                    code="ROLE_LIST_ERROR",
                    details={"errors": result.errors}
                )

            roles_data = result.data.get("roles", [])
            total_count = result.data.get("total_count", 0)

            # Build dynamic component for roles table
            dynamic_components: List[Dict[str, Any]] = []
            if roles_data:
                dynamic_components.append(
                    build_dynamic_component(
                        component_type="roles-table",
                        data=roles_data,
                    )
                )

            # Capture applied filters for UI display
            applied_filters = {
                k: v for k, v in {
                    "scope": payload.scope,
                    "search_term": payload.search_term,
                }.items() if v is not None
            }
            
            return ListRolesOutput(
                roles=roles_data,
                total_count=total_count,
                metadata=result.metadata or {},
                dynamic_components=dynamic_components,
                applied_filters=applied_filters if applied_filters else None,
            )

        except ToolExecutionError:
            raise
        except Exception as exc:
            logger.error(f"Failed to list roles: {exc}", exc_info=True, extra={"request_id": context.request_id})
            raise ToolExecutionError(f"Failed to list roles: {str(exc)}", code="ROLE_LIST_ERROR", details={"error": str(exc)}) from exc

    def match_intent(self, message: str) -> Optional[Dict[str, Any]]:
        """Match role listing intents."""
        lower = message.lower()

        if "role" not in lower:
            return None

        action_words = ("list", "show", "what", "all")
        if not any(word in lower for word in action_words):
            return None

        return {}

    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        """Render list roles result as text."""
        if not isinstance(result, dict):
            return None

        total = result.get("total_count", 0)
        roles = result.get("roles", [])

        if total == 0:
            return "No roles found."

        lines = [f"Found {total} role(s):"]
        for i, role in enumerate(roles[:10], 1):
            name = role.get("name", "Unknown")
            scope = role.get("scope", "").replace("_", " ").title()
            user_count = role.get("user_count", 0)
            lines.append(f"{i}. {name} ({scope}) - {user_count} users")

        if total > 10:
            lines.append(f"... and {total - 10} more")

        return "\n".join(lines)


# =============================================================================
# Get Role Detail Tool
# =============================================================================

class GetRoleDetailInput(ToolInput):
    """Input for getting role details."""

    role_id: Optional[UUID] = Field(default=None, description="Role ID to look up")
    role_name: Optional[str] = Field(default=None, description="Role name to look up")


class GetRoleDetailOutput(ToolOutput):
    """Output for get role detail."""

    role: Dict[str, Any] = Field(default_factory=dict)
    permissions: List[str] = Field(default_factory=list)
    user_count: int = Field(default=0)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    dynamic_components: List[Dict[str, Any]] = Field(default_factory=list)
    applied_filters: Optional[Dict[str, Any]] = None


class GetRoleDetailTool(BaseTool):
    """Get detailed information about a role including its permissions."""

    name = "get_role_detail"
    description = "Get detailed information about a role including its permissions and user count"
    required_permissions = ("roles.read",)
    input_model = GetRoleDetailInput
    output_model = GetRoleDetailOutput

    def __init__(self, role_service: RoleService):
        self._service = role_service

    async def run(self, payload: GetRoleDetailInput, context: ToolContext) -> GetRoleDetailOutput:
        """Execute the tool to get role details."""
        try:
            if not payload.role_id and not payload.role_name:
                raise ToolExecutionError("Either role_id or role_name is required", code="MISSING_IDENTIFIER", details={})

            result = await self._service.get_role_detail_with_result(
                role_id=payload.role_id,
                role_name=payload.role_name,
                account_id=context.account_id
            )

            if not result.success or not result.data:
                raise ToolExecutionError(
                    result.message or "Failed to get role details",
                    code="ROLE_DETAIL_ERROR",
                    details={"errors": result.errors}
                )

            role_data = result.data.get("role", {})
            permissions = result.data.get("permissions", [])
            user_count = result.data.get("user_count", 0)

            # Build dynamic component for role details
            dynamic_components: List[Dict[str, Any]] = []
            if role_data:
                role_card_data = {
                    **role_data,
                    "permissions": permissions,
                    "permission_count": len(permissions),
                    "user_count": user_count,
                }

                dynamic_components.append(
                    build_dynamic_component(
                        component_type="role-details-card",
                        data=role_card_data,
                    )
                )

            return GetRoleDetailOutput(
                role=role_data,
                permissions=permissions,
                user_count=user_count,
                metadata=result.metadata or {},
                dynamic_components=dynamic_components
            )

        except ToolExecutionError:
            raise
        except Exception as exc:
            logger.error(f"Failed to get role detail: {exc}", exc_info=True, extra={"request_id": context.request_id})
            raise ToolExecutionError(f"Failed to get role detail: {str(exc)}", code="ROLE_DETAIL_ERROR", details={"error": str(exc)}) from exc

    def match_intent(self, message: str) -> Optional[Dict[str, Any]]:
        """Match role detail intents."""
        lower = message.lower()

        if "role" not in lower:
            return None

        detail_keywords = ("detail", "info", "about", "what is", "tell me about")
        if not any(kw in lower for kw in detail_keywords):
            return None

        return {}

    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        """Render role detail result as text."""
        if not isinstance(result, dict):
            return None

        role = result.get("role", {})
        if not role:
            return "Role not found."

        name = role.get("name", "Unknown Role")
        scope = role.get("scope", "").replace("_", " ").title()
        permissions = result.get("permissions", [])
        user_count = result.get("user_count", 0)

        lines = [
            f"Role: {name}",
            f"Scope: {scope}",
            f"Permissions: {len(permissions)} granted",
            f"Users: {user_count} assigned",
        ]

        return "\n".join(lines)


# =============================================================================
# Get User Roles Tool
# =============================================================================

class GetUserRolesInput(ToolInput):
    """Input for getting user roles."""

    user_id: Optional[UUID] = Field(default=None, description="User ID to look up")
    email: Optional[str] = Field(default=None, description="Email address to look up")


class GetUserRolesOutput(ToolOutput):
    """Output for get user roles."""

    roles: List[Dict[str, Any]] = Field(default_factory=list)
    effective_permissions: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    dynamic_components: List[Dict[str, Any]] = Field(default_factory=list)
    applied_filters: Optional[Dict[str, Any]] = None


class GetUserRolesTool(BaseTool):
    """Get all roles assigned to a user."""

    name = "get_user_roles"
    description = "Get all roles assigned to a user and their effective permissions"
    required_permissions = ("users.read", "roles.read")
    input_model = GetUserRolesInput
    output_model = GetUserRolesOutput

    def __init__(self, role_service: RoleService):
        self._service = role_service

    async def run(self, payload: GetUserRolesInput, context: ToolContext) -> GetUserRolesOutput:
        """Execute the tool to get user roles."""
        try:
            if not payload.user_id and not payload.email:
                raise ToolExecutionError("Either user_id or email is required", code="MISSING_IDENTIFIER", details={})

            result = await self._service.get_user_roles_with_result(
                user_id=payload.user_id,
                email=payload.email,
                account_id=context.account_id
            )

            if not result.success or not result.data:
                raise ToolExecutionError(
                    result.message or "Failed to get user roles",
                    code="USER_ROLES_ERROR",
                    details={"errors": result.errors}
                )

            roles_data = result.data.get("roles", [])
            permissions = result.data.get("effective_permissions", [])

            # Build dynamic component for user roles
            dynamic_components: List[Dict[str, Any]] = []
            if roles_data:
                # Enhance roles data with permission count
                enhanced_roles = [
                    {**role, "effective_permissions": len(permissions) if i == 0 else 0}
                    for i, role in enumerate(roles_data)
                ]

                dynamic_components.append(
                    build_dynamic_component(
                        component_type="user-roles-list",
                        data={
                            "roles": roles_data,
                            "effective_permissions": permissions,
                        },
                    )
                )

            return GetUserRolesOutput(
                roles=roles_data,
                effective_permissions=permissions,
                metadata=result.metadata or {},
                dynamic_components=dynamic_components
            )

        except ToolExecutionError:
            raise
        except Exception as exc:
            logger.error(f"Failed to get user roles: {exc}", exc_info=True, extra={"request_id": context.request_id})
            raise ToolExecutionError(f"Failed to get user roles: {str(exc)}", code="USER_ROLES_ERROR", details={"error": str(exc)}) from exc

    def match_intent(self, message: str) -> Optional[Dict[str, Any]]:
        """Match user roles intents."""
        lower = message.lower()

        if "role" not in lower or "user" not in lower:
            return None

        action_words = ("what", "which", "show", "get", "has")
        if not any(word in lower for word in action_words):
            return None

        return {}

    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        """Render user roles result as text."""
        if not isinstance(result, dict):
            return None

        roles = result.get("roles", [])
        permissions = result.get("effective_permissions", [])

        if not roles:
            return "User has no roles assigned."

        lines = [f"User has {len(roles)} role(s):"]
        for i, role in enumerate(roles, 1):
            name = role.get("role_name", "Unknown")
            scope = role.get("scope_type", "").replace("_", " ").title()
            lines.append(f"{i}. {name} ({scope})")

        lines.append(f"\nTotal permissions: {len(permissions)}")

        return "\n".join(lines)
