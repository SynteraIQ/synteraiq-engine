"""
Workspace Membership Service - Business logic for user-workspace assignments

Clean architecture implementation:
- Uses WorkspaceMembershipRepository for data access
- Handles business logic for workspace memberships
- Provides high-level operations for user-workspace management
- Follows same pattern as DepartmentMembershipService for consistency
"""

from __future__ import annotations
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories.core.workspace_membership import WorkspaceMembershipRepository
from core_platform.repositories.core.user import UserRepository
from core_platform.repositories.core.workspace import WorkspaceRepository
from core_platform.entities.core.memberships import WorkspaceMembership
from core_platform.services.core.user_assignability import require_active_user_for_assignment


class WorkspaceMembershipService:
    """
    Service for managing workspace memberships.

    Handles business logic for:
    - Assigning users to workspaces
    - Removing users from workspaces
    - Listing workspace members
    - Listing user workspaces
    - Managing membership status
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self._workspace_membership_repo = WorkspaceMembershipRepository(session)
        self._user_repo = UserRepository(session)
        self._workspace_repo = WorkspaceRepository(session)

    # ---------- User-Workspace Assignment ----------

    async def assign_user_to_workspace(
        self,
        user_id: UUID,
        workspace_id: UUID,
        *,
        status: str = 'active',
        created_by: Optional[UUID] = None,
        **kwargs
    ) -> WorkspaceMembership:
        """
        Assign a user to a workspace.

        Args:
            user_id: User to assign
            workspace_id: Workspace to assign to
            status: Membership status (active, invited, suspended)
            created_by: User ID who created this assignment
            **kwargs: Additional attributes for the membership

        Returns:
            WorkspaceMembership entity

        Raises:
            ValueError: If user or workspace doesn't exist
        """
        user = await self._user_repo.get_by_id(user_id)
        require_active_user_for_assignment(user)

        # Validate workspace exists
        workspace = await self._workspace_repo.get_by_id(workspace_id)
        if not workspace:
            raise ValueError(f"Workspace {workspace_id} not found")

        # Validate status
        valid_statuses = ['active', 'invited', 'suspended']
        if status not in valid_statuses:
            raise ValueError(f"Invalid status '{status}'. Must be one of: {valid_statuses}")

        # Create or update membership
        membership = await self._workspace_membership_repo.add(
            workspace_id=workspace_id,
            user_id=user_id,
            status=status,
            created_by=created_by,
            meta=kwargs
        )

        return membership

    async def remove_user_from_workspace(
        self,
        user_id: UUID,
        workspace_id: UUID,
        *,
        hard_delete: bool = False
    ) -> bool:
        """
        Remove a user from a workspace.

        Args:
            user_id: User to remove
            workspace_id: Workspace to remove from
            hard_delete: If True, permanently delete; if False, suspend

        Returns:
            True if removed, False if not found
        """
        # Check if membership exists
        membership = await self._workspace_membership_repo.get(workspace_id, user_id)
        if not membership:
            return False

        # Remove membership
        await self._workspace_membership_repo.remove(workspace_id, user_id, hard=hard_delete)
        return True

    async def update_membership_status(
        self,
        user_id: UUID,
        workspace_id: UUID,
        *,
        status: str
    ) -> Optional[WorkspaceMembership]:
        """
        Update a user's membership status within a workspace.

        Args:
            user_id: User to update
            workspace_id: Workspace to update in
            status: New status (active, invited, suspended)

        Returns:
            Updated WorkspaceMembership or None if not found
        """
        # Validate status
        valid_statuses = ['active', 'invited', 'suspended']
        if status not in valid_statuses:
            raise ValueError(f"Invalid status '{status}'. Must be one of: {valid_statuses}")

        # Check if membership exists
        membership = await self._workspace_membership_repo.get(workspace_id, user_id)
        if not membership:
            return None

        # Update status
        success = await self._workspace_membership_repo.set_status(workspace_id, user_id, status)

        if success:
            return await self._workspace_membership_repo.get(workspace_id, user_id)

        return None

    # ---------- Bulk Operations ----------

    async def assign_user_to_multiple_workspaces(
        self,
        user_id: UUID,
        workspace_ids: List[UUID],
        *,
        status: str = 'active',
        created_by: Optional[UUID] = None,
        **kwargs
    ) -> List[WorkspaceMembership]:
        """
        Assign a user to multiple workspaces.

        Args:
            user_id: User to assign
            workspace_ids: List of workspaces to assign to
            status: Membership status
            created_by: User ID who created these assignments
            **kwargs: Additional attributes

        Returns:
            List of created WorkspaceMembership entities
        """
        memberships = []

        for workspace_id in workspace_ids:
            try:
                membership = await self.assign_user_to_workspace(
                    user_id=user_id,
                    workspace_id=workspace_id,
                    status=status,
                    created_by=created_by,
                    **kwargs
                )
                memberships.append(membership)
            except ValueError as e:
                # Log error but continue with other workspaces
                print(f"Failed to assign user {user_id} to workspace {workspace_id}: {e}")

        return memberships

    async def remove_user_from_multiple_workspaces(
        self,
        user_id: UUID,
        workspace_ids: List[UUID],
        *,
        hard_delete: bool = False
    ) -> Dict[UUID, bool]:
        """
        Remove a user from multiple workspaces.

        Args:
            user_id: User to remove
            workspace_ids: List of workspaces to remove from
            hard_delete: If True, permanently delete; if False, suspend

        Returns:
            Dictionary mapping workspace_id to success status
        """
        results = {}

        for workspace_id in workspace_ids:
            try:
                success = await self.remove_user_from_workspace(
                    user_id, workspace_id, hard_delete=hard_delete
                )
                results[workspace_id] = success
            except Exception as e:
                print(f"Failed to remove user {user_id} from workspace {workspace_id}: {e}")
                results[workspace_id] = False

        return results

    # ---------- Query Operations ----------

    async def get_workspace_members(
        self,
        workspace_id: UUID,
        *,
        active_only: bool = True
    ) -> List[WorkspaceMembership]:
        """
        Get all members of a workspace.

        Args:
            workspace_id: Workspace to get members for
            active_only: Only return active memberships

        Returns:
            List of WorkspaceMembership entities
        """
        memberships = await self._workspace_membership_repo.list_users(workspace_id)

        if active_only:
            memberships = [m for m in memberships if m.status == 'active']

        return memberships

    async def get_user_workspaces(
        self,
        user_id: UUID,
        *,
        active_only: bool = True
    ) -> List[WorkspaceMembership]:
        """
        Get all workspaces a user belongs to.

        Args:
            user_id: User to get workspaces for
            active_only: Only return active memberships

        Returns:
            List of WorkspaceMembership entities
        """
        memberships = await self._workspace_membership_repo.list_workspaces_for_user(user_id)

        if active_only:
            memberships = [m for m in memberships if m.status == 'active']

        return memberships

    async def get_workspace_member_count(
        self,
        workspace_id: UUID,
        *,
        active_only: bool = True
    ) -> int:
        """
        Get the number of members in a workspace.

        Args:
            workspace_id: Workspace to count members for
            active_only: Only count active memberships

        Returns:
            Number of members
        """
        return await self._workspace_membership_repo.count_users(
            workspace_id=workspace_id,
            active_only=active_only
        )

    async def get_user_workspace_count(
        self,
        user_id: UUID,
        *,
        active_only: bool = True
    ) -> int:
        """
        Get the number of workspaces a user belongs to.

        Args:
            user_id: User to count workspaces for
            active_only: Only count active memberships

        Returns:
            Number of workspaces
        """
        memberships = await self.get_user_workspaces(user_id, active_only=active_only)
        return len(memberships)

    # ---------- Validation Operations ----------

    async def is_user_in_workspace(
        self,
        user_id: UUID,
        workspace_id: UUID,
        *,
        active_only: bool = True
    ) -> bool:
        """
        Check if a user is a member of a workspace.

        Args:
            user_id: User to check
            workspace_id: Workspace to check
            active_only: Only check active memberships

        Returns:
            True if user is a member, False otherwise
        """
        membership = await self._workspace_membership_repo.get(workspace_id, user_id)

        if not membership:
            return False

        if active_only and membership.status != 'active':
            return False

        return True

    async def get_membership_status(
        self,
        user_id: UUID,
        workspace_id: UUID
    ) -> Optional[str]:
        """
        Get a user's membership status within a workspace.

        Args:
            user_id: User to get status for
            workspace_id: Workspace to get status in

        Returns:
            Status string or None if not a member
        """
        membership = await self._workspace_membership_repo.get(workspace_id, user_id)

        if not membership:
            return None

        return membership.status

