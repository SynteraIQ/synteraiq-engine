"""
User Management Tools

Tools for listing and querying users across the platform.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import Field

from core_platform.services.core.user_service import UserService
from core_platform.dynamic_components.component_builder import build_dynamic_component
from ..base import BaseTool, ToolContext, ToolExecutionError, ToolInput, ToolOutput

logger = logging.getLogger(__name__)


# =============================================================================
# List Users Tool
# =============================================================================

class ListUsersInput(ToolInput):
    """Input for listing users."""

    account_id: Optional[UUID] = Field(default=None, description="Filter by account")
    workspace_id: Optional[UUID] = Field(default=None, description="Filter by workspace")
    department_id: Optional[UUID] = Field(default=None, description="Filter by department")
    status: Optional[str] = Field(default=None, description="Filter by status (active, inactive, pending)")
    search_term: Optional[str] = Field(default=None, description="Search by name or email")
    role_id: Optional[UUID] = Field(default=None, description="Filter by assigned role")
    limit: int = Field(default=50, ge=1, le=1000, description="Maximum number of results")


class ListUsersOutput(ToolOutput):
    """Output for list users."""

    users: List[Dict[str, Any]] = Field(default_factory=list)
    total_count: int = Field(default=0)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    dynamic_components: List[Dict[str, Any]] = Field(default_factory=list)


class ListUsersTool(BaseTool):
    """List and filter users in the system."""

    name = "list_users"
    description = "List and filter users in the system by account, workspace, department, status, or search term"
    required_permissions = ("users.read",)
    input_model = ListUsersInput
    output_model = ListUsersOutput

    def __init__(self, user_service: UserService):
        self._service = user_service

    async def run(self, payload: ListUsersInput, context: ToolContext) -> ListUsersOutput:
        """Execute the tool to list users."""
        try:
            # Default to context account_id and workspace_id if not provided
            account_id = payload.account_id or context.account_id
            workspace_id = payload.workspace_id or context.workspace_id

            # Build effective filters from payload
            effective_filters = {
                "account_id": account_id,
                "workspace_id": workspace_id,
                "department_id": payload.department_id,
                "status": payload.status,
                "search_term": payload.search_term,
                "role_id": payload.role_id,
                "limit": payload.limit,
                "offset": 0,
            }

            # Call service
            result = await self._service.list_users_with_result(**effective_filters)

            if not result.success or not result.data:
                raise ToolExecutionError(
                    result.message or "Failed to list users",
                    code="USER_LIST_ERROR",
                    details={"errors": result.errors}
                )

            users_data = result.data.get("users", [])
            total_count = result.data.get("total_count", 0)

            # Build dynamic component for users table
            dynamic_components: List[Dict[str, Any]] = []
            if users_data:
                dynamic_components.append(
                    build_dynamic_component(
                        component_type="users-table",
                        data=users_data,
                    )
                )

            # Capture applied filters for UI display (exclude None/empty values)
            applied_filters = {
                k: v for k, v in {
                    "status": payload.status,
                    "department_id": str(payload.department_id) if payload.department_id else None,
                    "role_id": str(payload.role_id) if payload.role_id else None,
                    "search_term": payload.search_term,
                }.items() if v is not None
            }

            return ListUsersOutput(
                users=users_data,
                total_count=total_count,
                metadata=result.metadata or {},
                dynamic_components=dynamic_components,
                applied_filters=applied_filters if applied_filters else None,
            )

        except Exception as exc:
            logger.error(
                f"Failed to list users: {exc}",
                exc_info=True,
                extra={
                    "request_id": context.request_id,
                    "user_id": str(context.user_id),
                }
            )
            raise ToolExecutionError(
                f"Failed to list users: {str(exc)}",
                code="USER_LIST_ERROR",
                details={"error": str(exc)}
            ) from exc

    def match_intent(self, message: str) -> Optional[Dict[str, Any]]:
        """Match user listing intents."""
        lower = message.lower()

        # Check for user-related keywords
        if "user" not in lower and "people" not in lower and "employee" not in lower:
            return None

        # Check for action words
        action_words = ("list", "show", "find", "who", "search", "all")
        if not any(word in lower for word in action_words):
            return None

        payload: Dict[str, Any] = {}

        # Extract status
        if "active" in lower:
            payload["status"] = "active"
        elif "inactive" in lower:
            payload["status"] = "inactive"
        elif "pending" in lower:
            payload["status"] = "pending"

        return payload

    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        """Render list users result as text."""
        if not isinstance(result, dict):
            return None

        total = result.get("total_count", 0)
        users = result.get("users", [])

        if total == 0:
            return "No users found matching your criteria."

        lines = [f"Found {total} user(s):"]
        for i, user in enumerate(users[:10], 1):  # Show first 10
            name = user.get("full_name") or user.get("email", "Unknown")
            email = user.get("email", "")
            status = user.get("status", "").replace("_", " ").title()
            lines.append(f"{i}. {name} ({email}) - {status}")

        if total > 10:
            lines.append(f"... and {total - 10} more")

        return "\n".join(lines)


# =============================================================================
# Get User Detail Tool
# =============================================================================

class GetUserDetailInput(ToolInput):
    """Input for getting user details."""

    user_id: Optional[UUID] = Field(default=None, description="User ID to look up")
    email: Optional[str] = Field(default=None, description="Email address to look up")


class GetUserDetailOutput(ToolOutput):
    """Output for get user detail."""

    user: Dict[str, Any] = Field(default_factory=dict)
    roles: List[Dict[str, Any]] = Field(default_factory=list)
    departments: List[Dict[str, Any]] = Field(default_factory=list)
    workspaces: List[Dict[str, Any]] = Field(default_factory=list)
    permissions: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    dynamic_components: List[Dict[str, Any]] = Field(default_factory=list)


class GetUserDetailTool(BaseTool):
    """Get detailed information about a specific user."""

    name = "get_user_detail"
    description = "Get detailed information about a specific user including roles, departments, and permissions"
    required_permissions = ("users.read",)
    input_model = GetUserDetailInput
    output_model = GetUserDetailOutput

    def __init__(self, user_service: UserService):
        self._service = user_service

    async def run(self, payload: GetUserDetailInput, context: ToolContext) -> GetUserDetailOutput:
        """Execute the tool to get user details."""
        try:
            if not payload.user_id and not payload.email:
                raise ToolExecutionError(
                    "Either user_id or email is required",
                    code="MISSING_IDENTIFIER",
                    details={}
                )

            # Call service
            result = await self._service.get_user_detail_with_result(
                user_id=payload.user_id,
                email=payload.email,
            )

            if not result.success or not result.data:
                raise ToolExecutionError(
                    result.message or "Failed to get user details",
                    code="USER_DETAIL_ERROR",
                    details={"errors": result.errors}
                )

            user_data = result.data.get("user", {})
            roles = result.data.get("roles", [])
            departments = result.data.get("departments", [])
            workspaces = result.data.get("workspaces", [])
            permissions = result.data.get("permissions", [])

            # Build dynamic component for user details card
            dynamic_components: List[Dict[str, Any]] = []
            if user_data:
                # Prepare comprehensive user data for card
                user_card_data = {
                    **user_data,
                    "roles": roles,
                    "departments": departments,
                    "workspaces": workspaces,
                    "permissions": permissions,
                }

                dynamic_components.append(
                    build_dynamic_component(
                        component_type="user-details-card",
                        data=user_card_data,
                    )
                )

            return GetUserDetailOutput(
                user=user_data,
                roles=roles,
                departments=departments,
                workspaces=workspaces,
                permissions=permissions,
                metadata=result.metadata or {},
                dynamic_components=dynamic_components
            )

        except ToolExecutionError:
            raise
        except Exception as exc:
            logger.error(
                f"Failed to get user detail: {exc}",
                exc_info=True,
                extra={
                    "request_id": context.request_id,
                    "user_id": str(context.user_id),
                }
            )
            raise ToolExecutionError(
                f"Failed to get user detail: {str(exc)}",
                code="USER_DETAIL_ERROR",
                details={"error": str(exc)}
            ) from exc

    def match_intent(self, message: str) -> Optional[Dict[str, Any]]:
        """Match user detail intents."""
        lower = message.lower()

        # Check for user-related keywords
        if "user" not in lower and "person" not in lower and "employee" not in lower:
            return None

        # Check for detail keywords
        detail_keywords = ("detail", "info", "about", "who is", "tell me about", "show me")
        if not any(kw in lower for kw in detail_keywords):
            return None

        # Could extract email from message, but let LLM fill it
        return {}

    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        """Render user detail result as text."""
        if not isinstance(result, dict):
            return None

        user = result.get("user", {})
        if not user:
            return "User not found."

        name = user.get("full_name") or user.get("email", "Unknown User")
        email = user.get("email", "")
        status = user.get("status", "").replace("_", " ").title()

        lines = [
            f"User: {name}",
            f"Email: {email}",
            f"Status: {status}",
        ]

        # Add roles
        roles = result.get("roles", [])
        if roles:
            lines.append(f"Roles: {', '.join(r.get('name', '') for r in roles)}")

        # Add departments
        departments = result.get("departments", [])
        if departments:
            lines.append(f"Departments: {', '.join(d.get('name', '') for d in departments)}")

        # Add permission count
        permissions = result.get("permissions", [])
        if permissions:
            lines.append(f"Permissions: {len(permissions)} granted")

        return "\n".join(lines)

