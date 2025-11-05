"""
Budget Reservation Repository

Repository for managing budget reservations.
"""

from typing import Optional, List
from uuid import UUID
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.finance.budget_reservation import BudgetReservation
from core_platform.repositories.base_repository import BaseRepository


class BudgetReservationRepository(BaseRepository[BudgetReservation]):
    """Repository for BudgetReservation data operations"""

    def __init__(self, session: AsyncSession):
        super().__init__(BudgetReservation, session)

    async def find_active_by_entity(
        self,
        entity_type: str,
        entity_id: UUID
    ) -> Optional[BudgetReservation]:
        """
        Find active reservation for a specific entity.

        Args:
            entity_type: Entity type ('CapExProposal', 'CrossUtilizationAllocation')
            entity_id: Entity ID

        Returns:
            Active BudgetReservation or None
        """
        stmt = select(BudgetReservation).where(
            and_(
                BudgetReservation.entity_type == entity_type,
                BudgetReservation.entity_id == entity_id,
                BudgetReservation.status == 'active'
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def find_by_budget_allocation(
        self,
        budget_allocation_id: UUID,
        status: Optional[str] = None
    ) -> List[BudgetReservation]:
        """
        Find reservations for a budget allocation.

        Args:
            budget_allocation_id: Budget allocation ID
            status: Optional status filter ('active', 'converted', 'released')

        Returns:
            List of BudgetReservation entities
        """
        conditions = [BudgetReservation.budget_allocation_id == budget_allocation_id]

        if status:
            conditions.append(BudgetReservation.status == status)

        stmt = select(BudgetReservation).where(and_(*conditions))
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def find_expired(self) -> List[BudgetReservation]:
        """
        Find all expired active reservations.

        Returns:
            List of expired BudgetReservation entities
        """
        from datetime import datetime

        stmt = select(BudgetReservation).where(
            and_(
                BudgetReservation.status == 'active',
                BudgetReservation.expires_at.isnot(None),
                BudgetReservation.expires_at < datetime.now()
            )
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()
