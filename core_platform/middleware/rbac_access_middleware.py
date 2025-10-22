"""
KISS RBAC Middleware for API Layer

This middleware handles workspace and department filtering at the API layer,
ensuring services receive pre-validated context without direct DB access.

Usage:
1. API endpoint calls this middleware to get user's accessible workspaces/departments
2. Middleware validates access and returns filtered context
3. Service layer uses the pre-validated context
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.core.user_context_service import UserContextService


class RBACAccessMiddleware:
    """
    RBAC Access middleware for API layer.

    Provides workspace and department filtering without violating
    clean architecture principles.
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self.user_context_service = UserContextService(session)

    async def get_workspace_context(
        self,
        user_id: UUID,
        requested_workspace_id: Optional[UUID] = None
    ) -> Dict[str, Any]:
        """
        Get workspace context for user with RBAC filtering.

        Args:
            user_id: Current user ID
            requested_workspace_id: Specific workspace requested (optional)

        Returns:
            Dict with workspace context:
            - accessible_workspaces: List of workspace IDs user can access
            - effective_workspace_id: Workspace ID to use for filtering
            - is_admin: Whether user is admin
            - access_denied: Whether access was denied
        """
        # Get user's accessible workspaces
        accessible_workspaces = await self.user_context_service.get_user_accessible_workspaces(user_id)
        is_admin = len(accessible_workspaces) == 0  # Empty list = admin

        # Handle specific workspace request
        if requested_workspace_id:
            if not is_admin and requested_workspace_id not in accessible_workspaces:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied: You don't have permission to view this workspace"
                )
            return {
                "accessible_workspaces": accessible_workspaces,
                "effective_workspace_id": requested_workspace_id,
                "is_admin": is_admin,
                "access_denied": False
            }

        # No specific workspace requested
        if is_admin:
            # Admin can see all workspaces
            return {
                "accessible_workspaces": accessible_workspaces,
                "effective_workspace_id": None,  # No filtering needed
                "is_admin": True,
                "access_denied": False
            }
        elif len(accessible_workspaces) == 1:
            # User has access to only one workspace - use it
            return {
                "accessible_workspaces": accessible_workspaces,
                "effective_workspace_id": accessible_workspaces[0],
                "is_admin": False,
                "access_denied": False
            }
        else:
            # User has access to multiple workspaces - no default
            return {
                "accessible_workspaces": accessible_workspaces,
                "effective_workspace_id": None,  # API should handle this case
                "is_admin": False,
                "access_denied": False
            }

    async def get_department_context(
        self,
        user_id: UUID,
        requested_department_id: Optional[UUID] = None
    ) -> Dict[str, Any]:
        """
        Get department context for user with RBAC filtering.

        Args:
            user_id: Current user ID
            requested_department_id: Specific department requested (optional)

        Returns:
            Dict with department context:
            - accessible_departments: List of department IDs user can access
            - effective_department_id: Department ID to use for filtering
            - is_admin: Whether user is admin
            - access_denied: Whether access was denied
        """
        # Get user's accessible departments
        accessible_departments = await self.user_context_service.get_user_accessible_departments(user_id)
        is_admin = len(accessible_departments) == 0  # Empty list = admin

        # Handle specific department request
        if requested_department_id:
            if not is_admin and requested_department_id not in accessible_departments:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied: You don't have permission to view this department"
                )
            return {
                "accessible_departments": accessible_departments,
                "effective_department_id": requested_department_id,
                "is_admin": is_admin,
                "access_denied": False
            }

        # No specific department requested
        if is_admin:
            # Admin can see all departments
            return {
                "accessible_departments": accessible_departments,
                "effective_department_id": None,  # No filtering needed
                "is_admin": True,
                "access_denied": False
            }
        elif len(accessible_departments) == 1:
            # User has access to only one department - use it
            return {
                "accessible_departments": accessible_departments,
                "effective_department_id": accessible_departments[0],
                "is_admin": False,
                "access_denied": False
            }
        else:
            # User has access to multiple departments - no default
            return {
                "accessible_departments": accessible_departments,
                "effective_department_id": None,  # API should handle this case
                "is_admin": False,
                "access_denied": False
            }
