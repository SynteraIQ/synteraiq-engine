"""
User Context Service for RBAC Implementation

Provides user workspace and department context for data isolation.
This service follows clean architecture - it's called from the API layer
and provides context that services can use without direct DB access.
"""

from typing import List, Optional
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from core_platform.entities.core.memberships import WorkspaceMembership, DepartmentMembership
from core_platform.entities.core.user import User
from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult


class UserContextService(BaseService):
    """
    Service for managing user context in RBAC.

    Provides workspace and department filtering based on:
    1. Admin users (system.admin) → See everything
    2. Regular users → See only their workspace/department data

    This service is called from the API layer to determine
    what data the user can access, then services use this context.
    """

    async def get_user_accessible_workspaces(self, user_id: UUID) -> List[UUID]:
        """
        Get workspaces user can access.

        Args:
            user_id: User ID to check

        Returns:
            List[UUID]: List of workspace IDs user can access.
                      Empty list means user is admin (can see all workspaces).
        """
        # Check if user has admin permission
        if await self._user_has_admin_permission(user_id):
            return []  # Empty list = admin can see all workspaces

        # Get user's workspace memberships
        stmt = select(WorkspaceMembership).where(
            WorkspaceMembership.user_id == user_id,
            WorkspaceMembership.status == 'active'
        )
        result = await self.session.execute(stmt)
        memberships = result.scalars().all()

        return [m.workspace_id for m in memberships]

    async def get_user_accessible_departments(self, user_id: UUID) -> List[UUID]:
        """
        Get departments user can access.

        Args:
            user_id: User ID to check

        Returns:
            List[UUID]: List of department IDs user can access.
                      Empty list means user is admin (can see all departments).
        """
        # Check if user has admin permission
        if await self._user_has_admin_permission(user_id):
            return []  # Empty list = admin can see all departments

        # Get user's department memberships
        stmt = select(DepartmentMembership).where(
            DepartmentMembership.user_id == user_id,
            DepartmentMembership.status == 'active'
        )
        result = await self.session.execute(stmt)
        memberships = result.scalars().all()

        return [m.department_id for m in memberships]

    async def validate_workspace_access(self, user_id: UUID, workspace_id: UUID) -> bool:
        """
        Validate if user has access to a specific workspace.

        Args:
            user_id: User ID to check
            workspace_id: Workspace ID to validate

        Returns:
            bool: True if user has access, False otherwise
        """
        # Admin users have access to all workspaces
        if await self._user_has_admin_permission(user_id):
            return True

        # Check if user has membership in this workspace
        stmt = select(WorkspaceMembership).where(
            WorkspaceMembership.user_id == user_id,
            WorkspaceMembership.workspace_id == workspace_id,
            WorkspaceMembership.status == 'active'
        )
        result = await self.session.execute(stmt)
        membership = result.scalar_one_or_none()

        return membership is not None

    async def validate_department_access(self, user_id: UUID, department_id: UUID) -> bool:
        """
        Validate if user has access to a specific department.

        Args:
            user_id: User ID to check
            department_id: Department ID to validate

        Returns:
            bool: True if user has access, False otherwise
        """
        # Admin users have access to all departments
        if await self._user_has_admin_permission(user_id):
            return True

        # Check if user has membership in this department
        stmt = select(DepartmentMembership).where(
            DepartmentMembership.user_id == user_id,
            DepartmentMembership.department_id == department_id,
            DepartmentMembership.status == 'active'
        )
        result = await self.session.execute(stmt)
        membership = result.scalar_one_or_none()

        return membership is not None

    async def _user_has_admin_permission(self, user_id: UUID) -> bool:
        """
        Check if user has system admin permission.

        Args:
            user_id: User ID to check

        Returns:
            bool: True if user has system.admin permission
        """
        # Get user with roles and permissions
        stmt = select(User).where(User.id == user_id)
        result = await self.session.execute(stmt)
        user = result.scalar_one_or_none()

        if not user:
            return False

        # Get user's permissions through their roles
        user_permissions = set()
        for user_role in user.user_roles:
            for role_permission in user_role.role.role_permissions:
                if role_permission.permission:
                    user_permissions.add(role_permission.permission.key)

        return 'system.admin' in user_permissions
