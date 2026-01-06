"""
WorkspaceApp Repository
"""

from typing import Optional, List
from uuid import UUID

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.integrations.workspace_app import WorkspaceApp
from core_platform.repositories.base_repository import BaseRepository


class WorkspaceAppRepository(BaseRepository[WorkspaceApp]):
    """Repository for WorkspaceApp operations"""

    def __init__(self, session: AsyncSession):
        super().__init__(WorkspaceApp, session)

    async def get_by_workspace_and_app(
        self,
        workspace_id: UUID,
        app_slug: str
    ) -> Optional[WorkspaceApp]:
        """
        Get workspace app by workspace and app slug.

        Args:
            workspace_id: Workspace ID
            app_slug: App slug (e.g., 'highlevel')

        Returns:
            WorkspaceApp or None
        """
        stmt = select(WorkspaceApp).where(
            and_(
                WorkspaceApp.workspace_id == workspace_id,
                WorkspaceApp.app_slug == app_slug
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_workspace(
        self,
        workspace_id: UUID,
        status: Optional[str] = None
    ) -> List[WorkspaceApp]:
        """
        Get all apps for a workspace.

        Args:
            workspace_id: Workspace ID
            status: Optional status filter (enabled, disabled, error)

        Returns:
            List of workspace apps
        """
        conditions = [WorkspaceApp.workspace_id == workspace_id]

        if status:
            conditions.append(WorkspaceApp.status == status)

        stmt = select(WorkspaceApp).where(and_(*conditions))
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_enabled_by_workspace(
        self,
        workspace_id: UUID
    ) -> List[WorkspaceApp]:
        """
        Get all enabled apps for a workspace.

        Args:
            workspace_id: Workspace ID

        Returns:
            List of enabled workspace apps
        """
        return await self.get_by_workspace(workspace_id, status="enabled")

