"""
Department Membership Service - Business logic for user-department assignments

Clean architecture implementation:
- Uses DepartmentMembershipRepository for data access
- Handles business logic for department memberships
- Provides high-level operations for user-department management
"""

from __future__ import annotations
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories.core.department_membership import DepartmentMembershipRepository
from core_platform.repositories.core.user import UserRepository
from core_platform.repositories.core.department import DepartmentRepository
from core_platform.entities.core.memberships import DepartmentMembership
from core_platform.entities.core.user import User
from core_platform.entities.core.department import Department


class DepartmentMembershipService:
    """
    Service for managing department memberships.

    Handles business logic for:
    - Assigning users to departments
    - Removing users from departments
    - Listing department members
    - Listing user departments
    - Managing department roles
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self._dept_membership_repo = DepartmentMembershipRepository(session)
        self._user_repo = UserRepository(session)
        self._dept_repo = DepartmentRepository(session)

    # ---------- User-Department Assignment ----------

    async def assign_user_to_department(
        self,
        user_id: UUID,
        department_id: UUID,
        *,
        role: str = 'member',
        status: str = 'active',
        created_by: Optional[UUID] = None,
        **kwargs
    ) -> DepartmentMembership:
        """
        Assign a user to a department.

        Args:
            user_id: User to assign
            department_id: Department to assign to
            role: Role within department (member, lead, coordinator, viewer)
            status: Membership status (active, inactive, suspended)
            created_by: User ID who created this assignment
            **kwargs: Additional attributes for the membership

        Returns:
            DepartmentMembership entity

        Raises:
            ValueError: If user or department doesn't exist
        """
        # Validate user exists
        user = await self._user_repo.get_by_id(user_id)
        if not user:
            raise ValueError(f"User {user_id} not found")

        # Validate department exists
        department = await self._dept_repo.get_by_id(department_id)
        if not department:
            raise ValueError(f"Department {department_id} not found")

        # Validate role
        valid_roles = ['member', 'lead', 'coordinator', 'viewer']
        if role not in valid_roles:
            raise ValueError(f"Invalid role '{role}'. Must be one of: {valid_roles}")

        # Validate status
        valid_statuses = ['active', 'inactive', 'suspended']
        if status not in valid_statuses:
            raise ValueError(f"Invalid status '{status}'. Must be one of: {valid_statuses}")

        # Create or update membership
        membership = await self._dept_membership_repo.add(
            department_id=department_id,
            user_id=user_id,
            role=role,
            status=status,
            created_by=created_by,
            meta=kwargs
        )

        return membership

    async def remove_user_from_department(
        self,
        user_id: UUID,
        department_id: UUID
    ) -> bool:
        """
        Remove a user from a department.

        Args:
            user_id: User to remove
            department_id: Department to remove from

        Returns:
            True if removed, False if not found
        """
        # Check if membership exists
        membership = await self._dept_membership_repo.get(department_id, user_id)
        if not membership:
            return False

        # Remove membership
        await self._dept_membership_repo.remove(department_id, user_id)
        return True

    async def update_user_department_role(
        self,
        user_id: UUID,
        department_id: UUID,
        *,
        role: str,
        status: Optional[str] = None,
        updated_by: Optional[UUID] = None,
        **kwargs
    ) -> Optional[DepartmentMembership]:
        """
        Update a user's role within a department.

        Args:
            user_id: User to update
            department_id: Department to update in
            role: New role within department
            status: New status (optional)
            updated_by: User ID who made the update
            **kwargs: Additional attributes

        Returns:
            Updated DepartmentMembership or None if not found
        """
        # Validate role
        valid_roles = ['member', 'lead', 'coordinator', 'viewer']
        if role not in valid_roles:
            raise ValueError(f"Invalid role '{role}'. Must be one of: {valid_roles}")

        # Check if membership exists
        membership = await self._dept_membership_repo.get(department_id, user_id)
        if not membership:
            return None

        # Update membership
        update_data = {'role': role}
        if status:
            valid_statuses = ['active', 'inactive', 'suspended']
            if status not in valid_statuses:
                raise ValueError(f"Invalid status '{status}'. Must be one of: {valid_statuses}")
            update_data['status'] = status

        if updated_by:
            update_data['updated_by'] = updated_by

        if kwargs:
            update_data['attributes'] = {**membership.attributes, **kwargs}

        # Use the repository's add method which handles updates
        updated_membership = await self._dept_membership_repo.add(
            department_id=department_id,
            user_id=user_id,
            role=role,
            status=status or membership.status,
            created_by=updated_by,
            meta=update_data.get('attributes', {})
        )

        return updated_membership

    # ---------- Bulk Operations ----------

    async def assign_user_to_multiple_departments(
        self,
        user_id: UUID,
        department_ids: List[UUID],
        *,
        role: str = 'member',
        status: str = 'active',
        created_by: Optional[UUID] = None,
        **kwargs
    ) -> List[DepartmentMembership]:
        """
        Assign a user to multiple departments.

        Args:
            user_id: User to assign
            department_ids: List of departments to assign to
            role: Role within departments
            status: Membership status
            created_by: User ID who created these assignments
            **kwargs: Additional attributes

        Returns:
            List of created DepartmentMembership entities
        """
        memberships = []

        for department_id in department_ids:
            try:
                membership = await self.assign_user_to_department(
                    user_id=user_id,
                    department_id=department_id,
                    role=role,
                    status=status,
                    created_by=created_by,
                    **kwargs
                )
                memberships.append(membership)
            except ValueError as e:
                # Log error but continue with other departments
                print(f"Failed to assign user {user_id} to department {department_id}: {e}")

        return memberships

    async def remove_user_from_multiple_departments(
        self,
        user_id: UUID,
        department_ids: List[UUID]
    ) -> Dict[UUID, bool]:
        """
        Remove a user from multiple departments.

        Args:
            user_id: User to remove
            department_ids: List of departments to remove from

        Returns:
            Dictionary mapping department_id to success status
        """
        results = {}

        for department_id in department_ids:
            try:
                success = await self.remove_user_from_department(user_id, department_id)
                results[department_id] = success
            except Exception as e:
                print(f"Failed to remove user {user_id} from department {department_id}: {e}")
                results[department_id] = False

        return results

    # ---------- Query Operations ----------

    async def get_department_members(
        self,
        department_id: UUID,
        *,
        active_only: bool = True,
        include_user_details: bool = False
    ) -> List[DepartmentMembership]:
        """
        Get all members of a department.

        Args:
            department_id: Department to get members for
            active_only: Only return active memberships
            include_user_details: Whether to include user details (requires join)

        Returns:
            List of DepartmentMembership entities
        """
        memberships = await self._dept_membership_repo.list_users(
            department_id=department_id,
            active_only=active_only
        )

        if include_user_details:
            # TODO: Implement eager loading of user details
            # This would require enhancing the repository
            pass

        return memberships

    async def get_user_departments(
        self,
        user_id: UUID,
        *,
        active_only: bool = True,
        include_department_details: bool = False
    ) -> List[DepartmentMembership]:
        """
        Get all departments a user belongs to.

        Args:
            user_id: User to get departments for
            active_only: Only return active memberships
            include_department_details: Whether to include department details

        Returns:
            List of DepartmentMembership entities
        """
        memberships = await self._dept_membership_repo.list_departments_for_user(
            user_id=user_id,
            active_only=active_only
        )

        if include_department_details:
            # TODO: Implement eager loading of department details
            # This would require enhancing the repository
            pass

        return memberships

    async def get_department_member_count(
        self,
        department_id: UUID,
        *,
        active_only: bool = True
    ) -> int:
        """
        Get the number of members in a department.

        Args:
            department_id: Department to count members for
            active_only: Only count active memberships

        Returns:
            Number of members
        """
        return await self._dept_membership_repo.count_users(
            department_id=department_id,
            active_only=active_only
        )

    async def get_user_department_count(
        self,
        user_id: UUID,
        *,
        active_only: bool = True
    ) -> int:
        """
        Get the number of departments a user belongs to.

        Args:
            user_id: User to count departments for
            active_only: Only count active memberships

        Returns:
            Number of departments
        """
        return await self._dept_membership_repo.count_departments_for_user(
            user_id=user_id,
            active_only=active_only
        )

    # ---------- Validation Operations ----------

    async def is_user_in_department(
        self,
        user_id: UUID,
        department_id: UUID,
        *,
        active_only: bool = True
    ) -> bool:
        """
        Check if a user is a member of a department.

        Args:
            user_id: User to check
            department_id: Department to check
            active_only: Only check active memberships

        Returns:
            True if user is a member, False otherwise
        """
        membership = await self._dept_membership_repo.get(department_id, user_id)

        if not membership:
            return False

        if active_only and membership.status != 'active':
            return False

        return True

    async def get_user_department_role(
        self,
        user_id: UUID,
        department_id: UUID
    ) -> Optional[str]:
        """
        Get a user's role within a department.

        Args:
            user_id: User to get role for
            department_id: Department to get role in

        Returns:
            Role string or None if not a member
        """
        membership = await self._dept_membership_repo.get(department_id, user_id)

        if not membership:
            return None

        return membership.role
