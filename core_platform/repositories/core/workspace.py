"""
Workspace Repository - Data access layer for workspace entities

Simplified following KISS principles - only essential methods.
Most functionality inherited from BaseRepository.
"""

from typing import List, Optional
from uuid import UUID

from sqlalchemy import select, and_, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from core_platform.entities.core.workspace import Workspace
from core_platform.repositories.base_repository import BaseRepository


class WorkspaceRepository(BaseRepository[Workspace]):
    """Repository for workspace data operations"""

    def __init__(self, session: AsyncSession):
        super().__init__(Workspace, session)

    # =========================================================================
    # Account-scoped queries (tenant isolation)
    # =========================================================================

    async def list_by_account(
        self,
        account_id: UUID,
        limit: int = 50,
        offset: int = 0
    ) -> List[Workspace]:
        """
        List workspaces for an account with pagination.

        Args:
            account_id: Account ID (tenant isolation)
            limit: Maximum results
            offset: Result offset

        Returns:
            List of workspaces
        """
        stmt = select(Workspace).where(
            and_(
                Workspace.account_id == account_id,
                Workspace.deleted_at.is_(None)
            )
        ).options(
            selectinload(Workspace.account)
        ).order_by(Workspace.name).limit(limit).offset(offset)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def count_by_account(self, account_id: UUID) -> int:
        """
        Count workspaces in an account.

        Args:
            account_id: Account ID

        Returns:
            Number of workspaces
        """
        stmt = select(func.count(Workspace.id)).where(
            and_(
                Workspace.account_id == account_id,
                Workspace.deleted_at.is_(None)
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar() or 0

