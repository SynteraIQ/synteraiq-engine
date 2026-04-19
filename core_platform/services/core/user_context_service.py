"""
User Context Service for RBAC Implementation

Provides user workspace and department context for data isolation.
This service follows clean architecture - uses repositories for data access.
"""

from typing import List, Optional
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.core.user import User
from core_platform.services.base_service import BaseService
from core_platform.repositories.core.user import UserRepository
from core_platform.repositories.core.workspace_membership import WorkspaceMembershipRepository
from core_platform.repositories.core.department_membership import DepartmentMembershipRepository

# Slugs for roles that must have account-wide department visibility even if permission
# rows are missing or outdated (matches create_or_update_account_admin_role / seeds).
_ACCOUNT_WIDE_ROLE_SLUGS = frozenset({
    "account_admin",
    "account-admin",
    "super-admin",
})


class UserContextService(BaseService):
    """
    Service for managing user context in RBAC.

    Provides workspace and department filtering based on:
    1. Admin users (system.admin) → See everything
    2. Regular users → See only their workspace/department data

    This service is called from the API layer to determine
    what data the user can access, then services use this context.
    """

    def __init__(self, session: AsyncSession):
        super().__init__(session, current_user_id=None)  # RBAC service doesn't need current_user_id
        self._user_repo = UserRepository(session)
        self._workspace_membership_repo = WorkspaceMembershipRepository(session)
        self._department_membership_repo = DepartmentMembershipRepository(session)

    def get_service_name(self) -> str:
        """Return service name for logging and identification."""
        return "UserContextService"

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

        # Get user's workspace memberships via repository
        memberships = await self._workspace_membership_repo.list_workspaces_for_user(user_id)
        # Filter for active memberships only
        return [m.workspace_id for m in memberships if m.status == 'active']

    async def get_user_accessible_departments(self, user_id: UUID) -> Optional[List[UUID]]:
        """
        Get departments user can access.

        Args:
            user_id: User ID to check

        Returns:
            None  – user is an admin (no restriction; can see all departments).
            []    – non-admin with no active department memberships (sees nothing).
            [ids] – non-admin; list of accessible department UUIDs.
        """
        # Check if user has admin permission
        if await self._user_has_admin_permission(user_id):
            return None  # None = admin can see all departments

        # Get user's department memberships via repository
        memberships = await self._department_membership_repo.list_departments_for_user(user_id, active_only=True)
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

        # Check if user has membership in this workspace via repository
        membership = await self._workspace_membership_repo.get(
            workspace_id=workspace_id,
            user_id=user_id
        )
        return membership is not None and membership.status == 'active'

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

        # Check if user has membership in this department via repository
        membership = await self._department_membership_repo.get(
            department_id=department_id,
            user_id=user_id
        )
        return membership is not None and membership.status == 'active'

    async def _user_has_admin_permission(self, user_id: UUID) -> bool:
        """
        Check if user has unrestricted account access (system or account admin).

        Args:
            user_id: User ID to check

        Returns:
            bool: True if user has system.admin, account.admin, or an Account Admin / super-admin role slug.
        """
        # Get user with roles via repository
        user = await self._user_repo.get_by_id(user_id)
        if not user:
            return False

        # Get user's permissions through their roles
        user_permissions = set()
        for user_role in user.user_roles:
            for role_permission in user_role.role.role_permissions:
                if role_permission.permission:
                    user_permissions.add(role_permission.permission.key)

        if 'system.admin' in user_permissions or 'account.admin' in user_permissions:
            return True

        # Defensive: Account Admin (and platform super-admin) must not be scoped to zero
        # departments when admin permission keys failed to load or were edited in DB.
        for user_role in user.user_roles:
            role = getattr(user_role, "role", None)
            slug = getattr(role, "slug", None) if role else None
            if slug and slug in _ACCOUNT_WIDE_ROLE_SLUGS:
                return True

        return False

    async def get_user_with_permissions(self, user_id: UUID) -> Optional[User]:
        """
        Get user with their roles and permissions loaded.

        Args:
            user_id: User ID to fetch

        Returns:
            User entity with permissions property populated
        """
        # Get user with roles via repository
        user = await self._user_repo.get_by_id(user_id)
        if not user:
            return None

        # Build permissions set from user's roles
        user_permissions = set()
        for user_role in user.user_roles:
            for role_permission in user_role.role.role_permissions:
                if role_permission.permission:
                    user_permissions.add(role_permission.permission.key)

        # Attach permissions as a property
        user.permissions = user_permissions
        return user

    async def get_user_workspace_memberships(self, user_id: UUID) -> List[UUID]:
        """
        Get list of workspace IDs user is a member of.

        Args:
            user_id: User ID to check

        Returns:
            List of workspace UUIDs
        """
        memberships = await self._workspace_membership_repo.list_workspaces_for_user(user_id)
        # Filter for active memberships only
        return [m.workspace_id for m in memberships if m.status == 'active']

    async def get_user_department_memberships(self, user_id: UUID) -> List[UUID]:
        """
        Get list of department IDs user is a member of.

        Args:
            user_id: User ID to check

        Returns:
            List of department UUIDs
        """
        memberships = await self._department_membership_repo.list_departments_for_user(user_id, active_only=True)
        return [m.department_id for m in memberships]
