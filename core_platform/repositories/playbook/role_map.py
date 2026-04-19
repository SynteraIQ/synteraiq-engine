"""
RoleMap Repository

Data access layer for RoleMap entities.
Supports context-aware role resolution.
"""

from typing import Optional, List
from uuid import UUID
from datetime import datetime
from sqlalchemy import select, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.playbook import RoleMap
from core_platform.entities.core import BusinessRole
from core_platform.entities.core.user import User
from core_platform.constants import USER_STATUS_ACTIVE
from core_platform.repositories.base_repository import BaseRepository


class RoleMapRepository(BaseRepository[RoleMap]):
    """Repository for RoleMap entities."""

    def __init__(self, session: AsyncSession):
        super().__init__(RoleMap, session)

    async def resolve_role(
        self,
        account_id: UUID,
        business_role_id: UUID,
        workspace_id: Optional[UUID] = None,
        department_id: Optional[UUID] = None,
        playbook_id: Optional[UUID] = None,
        check_time: Optional[datetime] = None
    ) -> Optional[RoleMap]:
        """
        Resolve a role to a user based on context.

        Resolution hierarchy (most specific to least specific):
        1. account + workspace + department + playbook + role
        2. account + workspace + department + role
        3. account + workspace + playbook + role
        4. account + workspace + role
        5. account + department + playbook + role
        6. account + department + role
        7. account + playbook + role
        8. account + role (global)

        Args:
            account_id: Account ID (required)
            business_role_id: BusinessRole ID (required)
            workspace_id: Optional workspace context
            department_id: Optional department context
            playbook_id: Optional playbook context
            check_time: Time to check validity (defaults to now)

        Returns:
            RoleMap if found, None otherwise
        """
        if check_time is None:
            check_time = datetime.utcnow()

        # Base conditions
        conditions = [
            RoleMap.account_id == account_id,
            RoleMap.business_role_id == business_role_id,
        ]

        # Time validity check
        conditions.append(
            or_(
                RoleMap.valid_from.is_(None),
                RoleMap.valid_from <= check_time
            )
        )
        conditions.append(
            or_(
                RoleMap.valid_to.is_(None),
                RoleMap.valid_to >= check_time
            )
        )

        # Context matching (prefer specific, allow null as wildcard)
        context_conditions = []

        if workspace_id is not None:
            context_conditions.append(
                or_(
                    RoleMap.workspace_id == workspace_id,
                    RoleMap.workspace_id.is_(None)
                )
            )

        if department_id is not None:
            context_conditions.append(
                or_(
                    RoleMap.department_id == department_id,
                    RoleMap.department_id.is_(None)
                )
            )

        if playbook_id is not None:
            context_conditions.append(
                or_(
                    RoleMap.playbook_id == playbook_id,
                    RoleMap.playbook_id.is_(None)
                )
            )

        if context_conditions:
            conditions.extend(context_conditions)

        stmt = select(RoleMap).where(and_(*conditions))
        stmt = self._apply_soft_delete_filter(stmt)

        # Order by specificity (most specific first)
        # Primary mappings first, then by number of non-null context fields
        stmt = stmt.order_by(
            RoleMap.is_primary.desc(),
            RoleMap.workspace_id.isnot(None).desc(),
            RoleMap.department_id.isnot(None).desc(),
            RoleMap.playbook_id.isnot(None).desc()
        )

        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def find_by_user(
        self,
        user_id: UUID,
        account_id: Optional[UUID] = None,
        playbook_id: Optional[UUID] = None
    ) -> List[RoleMap]:
        """
        Find all role mappings for a user.

        Args:
            user_id: User ID
            account_id: Optional account filter
            playbook_id: Optional playbook filter

        Returns:
            List of RoleMaps
        """
        conditions = [RoleMap.user_id == user_id]

        if account_id is not None:
            conditions.append(RoleMap.account_id == account_id)

        if playbook_id is not None:
            conditions.append(
                or_(
                    RoleMap.playbook_id == playbook_id,
                    RoleMap.playbook_id.is_(None)
                )
            )

        stmt = select(RoleMap).where(and_(*conditions))
        stmt = self._apply_soft_delete_filter(stmt)
        stmt = stmt.order_by(RoleMap.is_primary.desc())

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def find_by_business_role(
        self,
        business_role_id: UUID
    ) -> List[RoleMap]:
        """
        Find all users assigned to a business role (all contexts).

        Args:
            business_role_id: BusinessRole ID

        Returns:
            List of RoleMaps with user relationships
        """
        from core_platform.entities.core import User
        from sqlalchemy.orm import selectinload

        stmt = select(RoleMap).where(
            RoleMap.business_role_id == business_role_id
        )
        stmt = stmt.options(selectinload(RoleMap.user))
        stmt = self._apply_soft_delete_filter(stmt)
        stmt = stmt.order_by(RoleMap.is_primary.desc(), RoleMap.created_at.desc())

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def find_by_role(
        self,
        business_role_id: UUID,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        department_id: Optional[UUID] = None
    ) -> List[RoleMap]:
        """
        Find all users assigned to a specific role with context filtering.

        Args:
            business_role_id: BusinessRole ID
            account_id: Account ID
            workspace_id: Optional workspace filter
            department_id: Optional department filter

        Returns:
            List of RoleMaps
        """
        conditions = [
            RoleMap.business_role_id == business_role_id,
            RoleMap.account_id == account_id
        ]

        if workspace_id is not None:
            conditions.append(RoleMap.workspace_id == workspace_id)

        if department_id is not None:
            conditions.append(RoleMap.department_id == department_id)

        stmt = select(RoleMap).where(and_(*conditions))
        stmt = self._apply_soft_delete_filter(stmt)
        stmt = stmt.order_by(RoleMap.is_primary.desc())

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def find_by_role_and_department(
        self,
        business_role_id: UUID,
        department_id: UUID
    ) -> List[RoleMap]:
        """Find role maps by role and department (department-scoped roles)."""
        conditions = [
            RoleMap.business_role_id == business_role_id,
            RoleMap.department_id == department_id
        ]

        stmt = select(RoleMap).where(and_(*conditions))
        stmt = self._apply_soft_delete_filter(stmt)
        stmt = stmt.order_by(RoleMap.is_primary.desc())

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def find_members_with_business_role_in_department(
        self,
        business_role_id: UUID,
        department_id: UUID,
        account_id: UUID
    ) -> List[RoleMap]:
        """
        Find users who are department members AND have the specified business role.

        This enables inference: "Department members with HOD role are HODs for that department"

        Returns RoleMaps for users who:
        1. Have the business role assigned (in any context)
        2. Are active members of the specified department
        3. RoleMap department_id matches OR is NULL (global role)

        Args:
            business_role_id: BusinessRole ID (e.g., HOD)
            department_id: Department UUID to check membership in
            account_id: Account UUID for scoping

        Returns:
            List of RoleMaps matching the criteria
        """
        from core_platform.entities.core.memberships import DepartmentMembership

        # Join RoleMap with DepartmentMembership to find users who have the role AND are department members
        stmt = (
            select(RoleMap)
            .join(DepartmentMembership, RoleMap.user_id == DepartmentMembership.user_id)
            .where(
                and_(
                    RoleMap.business_role_id == business_role_id,
                    RoleMap.account_id == account_id,
                    DepartmentMembership.department_id == department_id,
                    DepartmentMembership.status == 'active',
                    or_(
                        RoleMap.department_id == department_id,  # Explicit department assignment
                        RoleMap.department_id.is_(None)          # Global role assignment
                    )
                )
            )
        )
        stmt = self._apply_soft_delete_filter(stmt)
        stmt = stmt.order_by(RoleMap.is_primary.desc())

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def find_by_role_and_workspace(
        self,
        business_role_id: UUID,
        workspace_id: UUID
    ) -> List[RoleMap]:
        """Find role maps by role and workspace (workspace-scoped roles)."""
        conditions = [
            RoleMap.business_role_id == business_role_id,
            RoleMap.workspace_id == workspace_id
        ]

        stmt = select(RoleMap).where(and_(*conditions))
        stmt = self._apply_soft_delete_filter(stmt)
        stmt = stmt.order_by(RoleMap.is_primary.desc())

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def find_by_role_and_account(
        self,
        business_role_id: UUID,
        account_id: UUID
    ) -> List[RoleMap]:
        """Find role maps by role and account (account-scoped/global roles)."""
        conditions = [
            RoleMap.business_role_id == business_role_id,
            RoleMap.account_id == account_id,
            RoleMap.workspace_id.is_(None),
            RoleMap.department_id.is_(None)
        ]

        stmt = select(RoleMap).where(and_(*conditions))
        stmt = self._apply_soft_delete_filter(stmt)
        stmt = stmt.order_by(RoleMap.is_primary.desc())

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_user_ids_by_business_role_code(
        self,
        role_code: str,
        account_id: UUID
    ) -> List[UUID]:
        """
        Get user IDs assigned to a business role by role code.

        Args:
            role_code: BusinessRole code (e.g., "CEO", "CFO", "HOD")
            account_id: Account ID

        Returns:
            List of user IDs
        """
        stmt = (
            select(RoleMap.user_id)
            .join(BusinessRole, BusinessRole.id == RoleMap.business_role_id)
            .join(User, User.id == RoleMap.user_id)
            .where(
                and_(
                    BusinessRole.code == role_code,
                    RoleMap.account_id == account_id,
                    BusinessRole.deleted_at.is_(None),  # BusinessRole soft delete check
                    User.status == USER_STATUS_ACTIVE,
                )
            )
        )
        stmt = self._apply_soft_delete_filter(stmt)  # RoleMap soft delete check

        result = await self.session.execute(stmt)
        return [row[0] for row in result.all()]

    async def get_user_ids_by_business_role_id(
        self,
        business_role_id: UUID,
        account_id: UUID,
        department_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None
    ) -> List[UUID]:
        """
        Get user IDs assigned to a business role by role ID (UUID).

        More accurate than role_code matching since UUID is unique.
        Supports context filtering (department, workspace) for scoped roles.

        Args:
            business_role_id: BusinessRole UUID
            account_id: Account ID (required)
            department_id: Optional department filter (for department-scoped roles)
            workspace_id: Optional workspace filter (for workspace-scoped roles)

        Returns:
            List of user IDs
        """
        conditions = [
            RoleMap.business_role_id == business_role_id,
            RoleMap.account_id == account_id,
            User.status == USER_STATUS_ACTIVE,
        ]

        # Optional context filtering
        if department_id is not None:
            # Match department-specific OR global (department_id IS NULL)
            conditions.append(
                or_(
                    RoleMap.department_id == department_id,
                    RoleMap.department_id.is_(None)
                )
            )

        if workspace_id is not None:
            # Match workspace-specific OR global (workspace_id IS NULL)
            conditions.append(
                or_(
                    RoleMap.workspace_id == workspace_id,
                    RoleMap.workspace_id.is_(None)
                )
            )

        # For DISTINCT with ORDER BY, we need to include the ORDER BY column in SELECT
        stmt = (
            select(RoleMap.user_id, RoleMap.is_primary)
            .join(User, User.id == RoleMap.user_id)
            .where(and_(*conditions))
        )
        stmt = self._apply_soft_delete_filter(stmt)
        # Order by primary mapping first for consistent results
        stmt = stmt.order_by(RoleMap.is_primary.desc()).distinct()

        result = await self.session.execute(stmt)
        # Extract user_id from tuples (user_id, is_primary)
        return [row[0] for row in result.all()]

    async def get_users_by_membership_and_role(
        self,
        business_role_id: UUID,
        department_id: UUID,
        account_id: UUID
    ) -> List[UUID]:
        """
        Find users who are department members AND have the business role.

        This enables inference: "Users with HOD business role who are also
        members of a department can approve for that department."

        Unlike explicit RoleMap department assignment, this method finds users who:
        1. Have the business role assigned (in ANY department context)
        2. Are active members of the specified department

        Args:
            business_role_id: Business role UUID (e.g., HOD)
            department_id: Department UUID to check membership in
            account_id: Account UUID for scoping

        Returns:
            List of user UUIDs matching the criteria
        """
        from core_platform.entities.core.memberships import DepartmentMembership

        stmt = (
            select(RoleMap.user_id)
            .join(DepartmentMembership, RoleMap.user_id == DepartmentMembership.user_id)
            .join(User, User.id == RoleMap.user_id)
            .where(
                and_(
                    RoleMap.business_role_id == business_role_id,
                    RoleMap.account_id == account_id,
                    DepartmentMembership.department_id == department_id,
                    DepartmentMembership.status == 'active',
                    User.status == USER_STATUS_ACTIVE,
                )
            )
        )
        stmt = self._apply_soft_delete_filter(stmt)
        stmt = stmt.distinct()

        result = await self.session.execute(stmt)
        return [row[0] for row in result.all()]

