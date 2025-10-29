"""
Budget Reservation Repository

Data access layer for BudgetReservation entity.
"""

from typing import List, Optional
from uuid import UUID
from sqlalchemy import select, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.finance.budget_reservation import BudgetReservation
from core_platform.repositories.base_repository import BaseRepository


class BudgetReservationRepository(BaseRepository[BudgetReservation]):
    """Repository for BudgetReservation entity"""
    
    def __init__(self, session: AsyncSession):
        super().__init__(BudgetReservation, session)
    
    async def find_by_entity(
        self,
        entity_type: str,
        entity_id: UUID
    ) -> Optional[BudgetReservation]:
        """Find reservation for a specific entity"""
        
        stmt = select(BudgetReservation).where(
            and_(
                BudgetReservation.entity_type == entity_type,
                BudgetReservation.entity_id == entity_id,
                BudgetReservation.status == "active"
            )
        )
        
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def find_active_by_budget(
        self,
        budget_allocation_id: UUID
    ) -> List[BudgetReservation]:
        """Find all active reservations for a budget allocation"""
        
        stmt = select(BudgetReservation).where(
            and_(
                BudgetReservation.budget_allocation_id == budget_allocation_id,
                BudgetReservation.status == "active"
            )
        ).order_by(BudgetReservation.reserved_at)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def find_expired_reservations(
        self,
        account_id: UUID
    ) -> List[BudgetReservation]:
        """Find reservations that have expired and need auto-release"""
        
        from datetime import datetime
        
        stmt = select(BudgetReservation).where(
            and_(
                BudgetReservation.account_id == account_id,
                BudgetReservation.status == "active",
                BudgetReservation.expires_at.isnot(None),
                BudgetReservation.expires_at < datetime.now()
            )
        )
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

