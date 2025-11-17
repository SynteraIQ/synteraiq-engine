"""
BusinessRole Repository

Data access layer for BusinessRole entities.
"""

from typing import Optional, List, Dict
from uuid import UUID
from sqlalchemy import select, and_, or_, func
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.core import BusinessRole
from core_platform.entities.playbook import RoleMap
from core_platform.repositories.base_repository import BaseRepository


class BusinessRoleRepository(BaseRepository[BusinessRole]):
    """Repository for BusinessRole entities."""

    def __init__(self, session: AsyncSession):
        super().__init__(BusinessRole, session)

    async def find_by_code(
        self,
        account_id: UUID,
        code: str,
        playbook_id: Optional[UUID] = None
    ) -> Optional[BusinessRole]:
        """
        Find a business role by code.

        Args:
            account_id: Account ID
            code: Role code (e.g., "HOD", "SPG")
            playbook_id: Optional playbook ID

        Returns:
            BusinessRole if found, None otherwise
        """
        conditions = [
            BusinessRole.account_id == account_id,
            BusinessRole.code == code
        ]

        if playbook_id is not None:
            conditions.append(BusinessRole.playbook_id == playbook_id)
        else:
            # Find global role (playbook_id is None)
            conditions.append(BusinessRole.playbook_id.is_(None))

        stmt = select(BusinessRole).where(and_(*conditions))
        stmt = self._apply_soft_delete_filter(stmt)

        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def find_by_codes(
        self,
        role_codes: List[str],
        account_id: UUID,
        playbook_id: Optional[UUID] = None
    ) -> Dict[str, BusinessRole]:
        """
        Find multiple business roles by their codes.

        Args:
            role_codes: List of role codes to fetch (e.g., ["GM", "VP", "HOD"])
            account_id: Account ID to scope the search
            playbook_id: Optional playbook ID for playbook-specific roles

        Returns:
            Dict mapping role_code -> BusinessRole entity
        """
        if not role_codes:
            return {}

        conditions = [
            BusinessRole.code.in_(role_codes),
            BusinessRole.account_id == account_id
        ]

        if playbook_id is not None:
            # Include both playbook-specific AND global roles
            conditions.append(
                or_(
                    BusinessRole.playbook_id == playbook_id,
                    BusinessRole.playbook_id.is_(None)
                )
            )
        else:
            # Only global roles
            conditions.append(BusinessRole.playbook_id.is_(None))

        stmt = select(BusinessRole).where(and_(*conditions))
        stmt = self._apply_soft_delete_filter(stmt)

        result = await self.session.execute(stmt)
        roles = result.scalars().all()

        # Map by code for easy lookup
        return {role.code: role for role in roles}

    async def list_by_account(
        self,
        account_id: UUID,
        playbook_id: Optional[UUID] = None,
        scope: Optional[str] = None
    ) -> List[BusinessRole]:
        """
        List all business roles for an account with user counts.

        Args:
            account_id: Account ID
            playbook_id: Optional playbook filter
            scope: Optional scope filter ("account", "workspace", "department")

        Returns:
            List of BusinessRoles with user_count attribute
        """
        conditions = [BusinessRole.account_id == account_id]

        if playbook_id is not None:
            # Include both playbook-specific AND global roles
            conditions.append(
                or_(
                    BusinessRole.playbook_id == playbook_id,
                    BusinessRole.playbook_id.is_(None)
                )
            )

        if scope is not None:
            conditions.append(BusinessRole.scope == scope)

        # Subquery to count users per role
        user_count_subquery = (
            select(
                RoleMap.business_role_id,
                func.count(RoleMap.id).label('user_count')
            )
            .where(RoleMap.deleted_at.is_(None))
            .group_by(RoleMap.business_role_id)
            .subquery()
        )

        # Main query with LEFT JOIN to include roles with 0 users
        stmt = (
            select(
                BusinessRole,
                func.coalesce(user_count_subquery.c.user_count, 0).label('user_count')
            )
            .outerjoin(
                user_count_subquery,
                BusinessRole.id == user_count_subquery.c.business_role_id
            )
            .where(and_(*conditions))
        )
        stmt = self._apply_soft_delete_filter(stmt)
        stmt = stmt.order_by(BusinessRole.code)

        result = await self.session.execute(stmt)

        # Manually attach user_count to each role object
        roles = []
        for row in result:
            role = row[0]  # BusinessRole object
            user_count = row[1]  # user_count value
            # Dynamically add user_count attribute
            setattr(role, 'user_count', user_count)
            roles.append(role)

        return roles

    async def list_by_playbook(
        self,
        playbook_id: UUID,
        include_global: bool = True
    ) -> List[BusinessRole]:
        """
        List all roles for a specific playbook.

        Args:
            playbook_id: Playbook ID
            include_global: Include global roles (playbook_id is None)

        Returns:
            List of BusinessRoles
        """
        if include_global:
            condition = or_(
                BusinessRole.playbook_id == playbook_id,
                BusinessRole.playbook_id.is_(None)
            )
        else:
            condition = BusinessRole.playbook_id == playbook_id

        stmt = select(BusinessRole).where(condition)
        stmt = self._apply_soft_delete_filter(stmt)
        stmt = stmt.order_by(BusinessRole.scope, BusinessRole.code)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def update(
        self,
        role_id: UUID,
        **update_data
    ) -> Optional[BusinessRole]:
        """
        Update a business role.

        Args:
            role_id: Role ID to update
            **update_data: Fields to update (name, category, description)

        Returns:
            Updated BusinessRole if found, None otherwise
        """
        role = await self.get_by_id(role_id)
        if not role:
            return None

        # Update allowed fields
        for key, value in update_data.items():
            if hasattr(role, key) and key not in ['id', 'account_id', 'code', 'scope', 'playbook_id']:
                setattr(role, key, value)

        await self.session.flush()
        await self.session.refresh(role)
        return role

