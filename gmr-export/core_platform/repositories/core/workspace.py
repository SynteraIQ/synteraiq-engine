"""
Workspace Repository - Data access layer for workspace entities

Simplified following KISS principles - only essential methods.
Most functionality inherited from BaseRepository.
"""

from typing import List, Optional
from uuid import UUID
from datetime import datetime, timezone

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

    async def get_by_slug(
        self,
        slug: str,
        account_id: UUID
    ) -> Optional[Workspace]:
        """
        Get workspace by slug for a specific account

        Args:
            slug: Workspace slug (e.g., 'delhi-office', 'finance-dept')
            account_id: Account ID

        Returns:
            Workspace if found, None otherwise
        """
        try:
            stmt = select(Workspace).where(
                and_(
                    Workspace.slug == slug,
                    Workspace.account_id == account_id,
                    Workspace.deleted_at.is_(None)
                )
            )
            result = await self.session.execute(stmt)
            workspace = result.scalar_one_or_none()

            if workspace:
                self.logger.debug(f"Found workspace with slug '{slug}' for account {account_id}")
            else:
                self.logger.debug(f"No workspace found with slug '{slug}' for account {account_id}")

            return workspace
        except Exception as e:
            self.logger.error(f"Error getting workspace by slug '{slug}': {e}", exc_info=True)
            raise

    async def update_workspace(
        self,
        workspace_id: UUID,
        **updates
    ) -> Optional[Workspace]:
        """
        Update a workspace.

        Args:
            workspace_id: Workspace ID
            **updates: Fields to update

        Returns:
            Updated workspace if found, None otherwise
        """
        # Define allowed update fields (exclude system fields)
        ALLOWED_UPDATE_FIELDS = {
            'name', 'description', 'is_default', 'type',
            'parent_id', 'manager_id', 'annual_budget', 'settings'
        }

        workspace = await self.get_by_id(workspace_id)
        if not workspace:
            return None

        # Update fields
        for field, value in updates.items():
            if field in ALLOWED_UPDATE_FIELDS and hasattr(workspace, field):
                setattr(workspace, field, value)

        # Always update the updated_at timestamp
        workspace.updated_at = datetime.now(timezone.utc)

        await self.session.flush()
        await self.session.refresh(workspace)

        return workspace

    async def delete_workspace(
        self,
        workspace_id: UUID,
        deleted_by: Optional[UUID] = None
    ) -> bool:
        """
        Soft delete a workspace.

        Args:
            workspace_id: Workspace ID
            deleted_by: User who is deleting the workspace

        Returns:
            True if deleted, False if not found
        """
        workspace = await self.get_by_id(workspace_id)
        if not workspace:
            return False

        # Perform soft delete
        workspace.deleted_at = datetime.now(timezone.utc)
        workspace.deleted_by = deleted_by

        await self.session.flush()

        return True

