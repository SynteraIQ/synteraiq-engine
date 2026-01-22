"""
Playbook Repository
"""

import logging
from typing import Optional, List
from uuid import UUID

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.playbook import Playbook
from core_platform.repositories.base_repository import BaseRepository

logger = logging.getLogger(__name__)


class PlaybookRepository(BaseRepository[Playbook]):
    """Repository for Playbook entity operations"""

    def __init__(self, session: AsyncSession):
        super().__init__(Playbook, session)
        self.logger = logger

    async def get_by_code(
        self,
        code: str,
        account_id: UUID
    ) -> Optional[Playbook]:
        """
        Get playbook by code for a specific account

        Args:
            code: Playbook code (e.g., 'capex')
            account_id: Account ID

        Returns:
            Playbook if found, None otherwise
        """
        try:
            stmt = select(Playbook).where(
                and_(
                    Playbook.code == code,
                    Playbook.account_id == account_id,
                    Playbook.deleted_at.is_(None)
                )
            )
            result = await self.session.execute(stmt)
            playbook = result.scalar_one_or_none()

            if playbook:
                self.logger.debug(f"Found playbook with code '{code}' for account {account_id}")
            else:
                self.logger.debug(f"No playbook found with code '{code}' for account {account_id}")

            return playbook
        except Exception as e:
            self.logger.error(f"Error getting playbook by code '{code}': {e}", exc_info=True)
            raise

    async def get_by_slug(
        self,
        slug: str,
        account_id: UUID,
        workspace_id: Optional[UUID] = None
    ) -> Optional[Playbook]:
        """
        Get playbook by slug for a specific account with optional workspace scoping

        Args:
            slug: Playbook slug (e.g., 'capex', 'capex-general', 'capex-realestate')
            account_id: Account ID
            workspace_id: Optional workspace ID for scoping
                         - None: Look for account-level playbooks (workspace_id IS NULL)
                         - UUID: Look for workspace-specific playbooks

        Returns:
            Playbook if found, None otherwise
        """
        try:
            # Build workspace condition based on whether workspace_id is provided
            if workspace_id is not None:
                # Look for workspace-specific playbook
                workspace_condition = Playbook.workspace_id == workspace_id
            else:
                # Look for account-level playbook (workspace_id IS NULL)
                workspace_condition = Playbook.workspace_id.is_(None)

            stmt = select(Playbook).where(
                and_(
                    Playbook.slug == slug,
                    Playbook.account_id == account_id,
                    workspace_condition,
                    Playbook.deleted_at.is_(None)
                )
            )
            result = await self.session.execute(stmt)
            playbook = result.scalar_one_or_none()

            if playbook:
                workspace_context = f"workspace {workspace_id}" if workspace_id else "account-level"
                self.logger.debug(f"Found playbook with slug '{slug}' for account {account_id} ({workspace_context})")
            else:
                workspace_context = f"workspace {workspace_id}" if workspace_id else "account-level"
                self.logger.debug(f"No playbook found with slug '{slug}' for account {account_id} ({workspace_context})")

            return playbook
        except Exception as e:
            self.logger.error(f"Error getting playbook by slug '{slug}': {e}", exc_info=True)
            raise

    async def list_by_account(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        department_id: Optional[UUID] = None,
        domain: Optional[str] = None,
        status: Optional[str] = None,
        is_custom: Optional[bool] = None
    ) -> List[Playbook]:
        """
        List playbooks for an account with optional filters

        Args:
            account_id: Account ID
            workspace_id: Optional workspace filter
            department_id: Optional department filter
            domain: Optional domain filter (finance, operations, etc.)
            status: Optional status filter (active, inactive, draft)
            is_custom: Optional custom flag filter

        Returns:
            List of playbooks
        """
        stmt = select(Playbook).where(
            and_(
                Playbook.account_id == account_id,
                Playbook.deleted_at.is_(None)
            )
        )

        # Apply optional filters
        if workspace_id is not None:
            stmt = stmt.where(Playbook.workspace_id == workspace_id)

        if department_id is not None:
            stmt = stmt.where(Playbook.department_id == department_id)

        if domain is not None:
            stmt = stmt.where(Playbook.domain == domain)

        if status is not None:
            stmt = stmt.where(Playbook.status == status)

        if is_custom is not None:
            stmt = stmt.where(Playbook.is_custom == is_custom)

        # Order by name
        stmt = stmt.order_by(Playbook.name)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_by_id(
        self,
        playbook_id: UUID,
        account_id: UUID
    ) -> Optional[Playbook]:
        """
        Get playbook by ID (with account isolation)

        Args:
            playbook_id: Playbook ID
            account_id: Account ID (for security)

        Returns:
            Playbook if found and belongs to account, None otherwise
        """
        stmt = select(Playbook).where(
            and_(
                Playbook.id == playbook_id,
                Playbook.account_id == account_id,
                Playbook.deleted_at.is_(None)
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_active_playbooks(
        self,
        account_id: UUID,
        domain: Optional[str] = None
    ) -> List[Playbook]:
        """
        Get all active playbooks for an account

        Args:
            account_id: Account ID
            domain: Optional domain filter

        Returns:
            List of active playbooks
        """
        return await self.list_by_account(
            account_id=account_id,
            domain=domain,
            status='active'
        )

    async def soft_delete_playbook(
        self,
        playbook_id: UUID,
        account_id: UUID,
        user_id: UUID,
        reason: Optional[str] = None
    ) -> bool:
        """
        Soft delete a playbook

        Args:
            playbook_id: Playbook ID
            account_id: Account ID (for security)
            user_id: User performing deletion
            reason: Optional deletion reason

        Returns:
            True if deleted, False if not found
        """
        playbook = await self.get_by_id(playbook_id, account_id)
        if not playbook:
            return False

        playbook.soft_delete(user_id=user_id, reason=reason)
        await self.session.flush()
        return True
