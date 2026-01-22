"""
CrossUtilizationRequest Repository

Data access layer for CrossUtilizationRequest entities.
"""

from typing import Optional, List
from uuid import UUID
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.finance import CrossUtilizationRequest
from core_platform.repositories.base_repository import BaseRepository


class CrossUtilizationRequestRepository(BaseRepository[CrossUtilizationRequest]):
    """Repository for CrossUtilizationRequest entities."""

    def __init__(self, session: AsyncSession):
        super().__init__(CrossUtilizationRequest, session)

    async def find_by_triggering_entity(
        self,
        triggering_entity_type: str,
        triggering_entity_id: UUID
    ) -> List[CrossUtilizationRequest]:
        """
        Find all requests triggered by a specific entity.

        Args:
            triggering_entity_type: Type of triggering entity
            triggering_entity_id: ID of triggering entity

        Returns:
            List of CrossUtilizationRequests
        """
        stmt = select(CrossUtilizationRequest).where(
            and_(
                CrossUtilizationRequest.triggering_entity_type == triggering_entity_type,
                CrossUtilizationRequest.triggering_entity_id == triggering_entity_id
            )
        )
        stmt = self._apply_soft_delete_filter(stmt)
        stmt = stmt.order_by(CrossUtilizationRequest.created_at.desc())

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def find_by_requesting_entity(
        self,
        requesting_entity_type: str,
        requesting_entity_id: UUID
    ) -> List[CrossUtilizationRequest]:
        """
        Find all requests for a specific requesting entity.

        Args:
            requesting_entity_type: Type of requesting entity
            requesting_entity_id: ID of requesting entity

        Returns:
            List of CrossUtilizationRequests
        """
        stmt = select(CrossUtilizationRequest).where(
            and_(
                CrossUtilizationRequest.requesting_entity_type == requesting_entity_type,
                CrossUtilizationRequest.requesting_entity_id == requesting_entity_id
            )
        )
        stmt = self._apply_soft_delete_filter(stmt)
        stmt = stmt.order_by(CrossUtilizationRequest.created_at.desc())

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_playbook(
        self,
        playbook_id: UUID,
        status: Optional[str] = None,
        workspace_id: Optional[UUID] = None
    ) -> List[CrossUtilizationRequest]:
        """
        List all requests for a specific playbook.

        Args:
            playbook_id: Playbook ID
            status: Optional status filter
            workspace_id: Optional workspace filter

        Returns:
            List of CrossUtilizationRequests
        """
        conditions = [CrossUtilizationRequest.playbook_id == playbook_id]

        if status is not None:
            conditions.append(CrossUtilizationRequest.status == status)

        if workspace_id is not None:
            conditions.append(CrossUtilizationRequest.workspace_id == workspace_id)

        stmt = select(CrossUtilizationRequest).where(and_(*conditions))
        stmt = self._apply_soft_delete_filter(stmt)
        stmt = stmt.order_by(CrossUtilizationRequest.created_at.desc())

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_status(
        self,
        account_id: UUID,
        status: str,
        workspace_id: Optional[UUID] = None
    ) -> List[CrossUtilizationRequest]:
        """
        List all requests by status.

        Args:
            account_id: Account ID
            status: Request status
            workspace_id: Optional workspace filter

        Returns:
            List of CrossUtilizationRequests
        """
        conditions = [
            CrossUtilizationRequest.account_id == account_id,
            CrossUtilizationRequest.status == status
        ]

        if workspace_id is not None:
            conditions.append(CrossUtilizationRequest.workspace_id == workspace_id)

        stmt = select(CrossUtilizationRequest).where(and_(*conditions))
        stmt = self._apply_soft_delete_filter(stmt)
        stmt = stmt.order_by(CrossUtilizationRequest.created_at.desc())

        result = await self.session.execute(stmt)
        return list(result.scalars().all())


    async def get_id_by_triggering_entity(
        self,
        triggering_entity_type: str,
        triggering_entity_id: UUID
    ) -> Optional[UUID]:
        """
        Get request ID by triggering entity (lightweight query).

        Args:
            triggering_entity_type: Type of triggering entity
            triggering_entity_id: ID of triggering entity

        Returns:
            Request ID or None
        """
        stmt = select(CrossUtilizationRequest.id).where(
            and_(
                CrossUtilizationRequest.triggering_entity_type == triggering_entity_type,
                CrossUtilizationRequest.triggering_entity_id == triggering_entity_id
            )
        )
        stmt = self._apply_soft_delete_filter(stmt)
        stmt = stmt.order_by(CrossUtilizationRequest.created_at.desc()).limit(1)

        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
