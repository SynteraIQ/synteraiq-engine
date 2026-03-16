"""
RBAC Middleware for Workspace-Level Data Isolation

This middleware provides simple workspace access validation.
Department filtering is handled automatically in the service layer.

Architecture:
- Router: Permission checks (PermissionChecker)
- Middleware: Workspace access validation (this file)
- Service: Auto-filtering by workspace + department

Usage:
    rbac = RBACAccessMiddleware(session)
    await rbac.validate_workspace_access(user_id, workspace_id)
"""

from typing import List, Optional
from uuid import UUID
from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.core.user_context_service import UserContextService


class RBACAccessMiddleware:
    """
    Simple workspace access validation middleware.

    Validates:
    1. Account-level access (workspace_id=None) → Requires system.admin
    2. Workspace-level access (workspace_id=UUID) → Requires membership or system.admin

    Does NOT handle:
    - Permission checks (done at router level)
    - Department filtering (done at service level)
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self.user_context_service = UserContextService(session)

    async def validate_workspace_access(
        self,
        user_id: UUID,
        workspace_id: Optional[UUID]
    ) -> bool:
        """
        Validate if user can access data at the requested workspace scope.

        Args:
            user_id: Current user ID
            workspace_id: Workspace to access (None = account-level)

        Returns:
            True if access granted

        Raises:
            HTTPException(403) if access denied
        """
        # Get user permissions and workspace memberships
        user = await self.user_context_service.get_user_with_permissions(user_id)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found"
            )

        has_system_admin = 'system.admin' in user.permissions

        # Admin can access everything
        if has_system_admin:
            return True

        # Account-level access (workspace_id=None)
        if workspace_id is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: Account-level access requires system.admin permission"
            )

        # Workspace-level access - check membership
        user_workspaces = await self.user_context_service.get_user_workspace_memberships(user_id)

        if workspace_id not in user_workspaces:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied: You are not a member of workspace {workspace_id}"
            )

        return True

    async def get_user_accessible_workspaces(self, user_id: UUID) -> List[UUID]:
        """
        Get list of workspaces user can access.
        Used by service layer for auto-filtering.

        Returns:
            List of workspace UUIDs (empty list = admin with access to all)
        """
        user = await self.user_context_service.get_user_with_permissions(user_id)
        if not user:
            return []

        # Admin returns empty list (meaning: all workspaces)
        if 'system.admin' in user.permissions:
            return []

        # Regular user returns their workspace memberships
        return await self.user_context_service.get_user_workspace_memberships(user_id)

    async def get_user_accessible_departments(self, user_id: UUID) -> Optional[List[UUID]]:
        """
        Get list of departments user can access.
        Used by service layer for auto-filtering.

        Returns:
            None              – admin user (no restriction; can see all departments).
            []                – non-admin with no active memberships (sees nothing).
            [uuid, ...]       – non-admin; their accessible department UUIDs.
        """
        user = await self.user_context_service.get_user_with_permissions(user_id)
        if not user:
            return []

        # Admin returns None (meaning: no restriction)
        if 'system.admin' in user.permissions:
            return None

        # Regular user returns their department memberships
        return await self.user_context_service.get_user_department_memberships(user_id)

    async def is_user_admin(self, user_id: UUID) -> bool:
        """
        Check if user has system.admin permission.
        Used by service layer for conditional filtering.
        """
        user = await self.user_context_service.get_user_with_permissions(user_id)
        return 'system.admin' in user.permissions if user else False
