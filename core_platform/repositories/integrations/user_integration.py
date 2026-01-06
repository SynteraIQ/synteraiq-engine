"""
UserIntegration Repository (stub - will be implemented in STEP 7)
"""

from typing import Optional, List
from uuid import UUID

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.integrations.user_integration import UserIntegration
from core_platform.repositories.base_repository import BaseRepository


class UserIntegrationRepository(BaseRepository[UserIntegration]):
    """Repository for UserIntegration operations"""

    def __init__(self, session: AsyncSession):
        super().__init__(UserIntegration, session)

    async def get_by_user_and_provider(
        self,
        user_id: UUID,
        provider_id: UUID
    ) -> Optional[UserIntegration]:
        """
        Get user integration by user and provider.

        Args:
            user_id: User ID
            provider_id: Provider ID

        Returns:
            UserIntegration or None
        """
        stmt = select(UserIntegration).where(
            and_(
                UserIntegration.user_id == user_id,
                UserIntegration.provider_id == provider_id
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_user(
        self,
        user_id: UUID,
        status: Optional[str] = None
    ) -> List[UserIntegration]:
        """
        Get all integrations for a user.

        Args:
            user_id: User ID
            status: Optional status filter

        Returns:
            List of user integrations
        """
        conditions = [UserIntegration.user_id == user_id]

        if status:
            conditions.append(UserIntegration.status == status)

        stmt = select(UserIntegration).where(and_(*conditions))
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_by_workspace_and_provider(
        self,
        workspace_id: UUID,
        provider_id: UUID
    ) -> Optional[UserIntegration]:
        """
        Get workspace-scoped integration by workspace and provider.
        Used for ChatGPT-style workspace apps (admin-managed, one per workspace).

        Args:
            workspace_id: Workspace ID
            provider_id: Provider ID

        Returns:
            UserIntegration or None
        """
        stmt = select(UserIntegration).where(
            and_(
                UserIntegration.workspace_id == workspace_id,
                UserIntegration.provider_id == provider_id
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

