"""
BusinessRole Repository

Data access layer for BusinessRole entities.
"""

from typing import Optional, List
from uuid import UUID
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.playbook import BusinessRole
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

    async def list_by_account(
        self,
        account_id: UUID,
        playbook_id: Optional[UUID] = None,
        scope: Optional[str] = None
    ) -> List[BusinessRole]:
        """
        List all business roles for an account.

        Args:
            account_id: Account ID
            playbook_id: Optional playbook filter
            scope: Optional scope filter ("account", "workspace", "department")

        Returns:
            List of BusinessRoles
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

        stmt = select(BusinessRole).where(and_(*conditions))
        stmt = self._apply_soft_delete_filter(stmt)
        stmt = stmt.order_by(BusinessRole.code)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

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

