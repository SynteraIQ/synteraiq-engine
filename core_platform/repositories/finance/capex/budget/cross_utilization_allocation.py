"""
CrossUtilizationAllocation Repository

Data access layer for CrossUtilizationAllocation entities.
"""

from typing import Optional, List
from uuid import UUID
from decimal import Decimal
from sqlalchemy import select, and_, func
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.finance import CrossUtilizationAllocation
from core_platform.repositories.base_repository import BaseRepository
from core_platform.utils.department_query import department_scope_clause


class CrossUtilizationAllocationRepository(BaseRepository[CrossUtilizationAllocation]):
    """Repository for CrossUtilizationAllocation entities."""

    def __init__(self, session: AsyncSession):
        super().__init__(CrossUtilizationAllocation, session)

    async def find_by_request(
        self,
        request_id: UUID
    ) -> List[CrossUtilizationAllocation]:
        """
        Find all allocations for a specific request.

        Args:
            request_id: CrossUtilizationRequest ID

        Returns:
            List of CrossUtilizationAllocations
        """
        stmt = select(CrossUtilizationAllocation).where(
            CrossUtilizationAllocation.request_id == request_id
        )
        stmt = self._apply_soft_delete_filter(stmt)
        stmt = stmt.order_by(CrossUtilizationAllocation.created_at)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def find_by_donor_budget(
        self,
        donor_budget_id: UUID
    ) -> List[CrossUtilizationAllocation]:
        """
        Find all allocations using a specific donor budget.

        Args:
            donor_budget_id: BudgetAllocation ID

        Returns:
            List of CrossUtilizationAllocations
        """
        stmt = select(CrossUtilizationAllocation).where(
            CrossUtilizationAllocation.donor_budget_id == donor_budget_id
        )
        stmt = self._apply_soft_delete_filter(stmt)
        stmt = stmt.order_by(CrossUtilizationAllocation.created_at.desc())

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_total_allocated_for_request(
        self,
        request_id: UUID
    ) -> Decimal:
        """
        Calculate total allocated amount for a request.

        Args:
            request_id: CrossUtilizationRequest ID

        Returns:
            Total allocated amount
        """
        stmt = select(func.sum(CrossUtilizationAllocation.allocated_amount)).where(
            CrossUtilizationAllocation.request_id == request_id
        )
        stmt = self._apply_soft_delete_filter(stmt)

        result = await self.session.execute(stmt)
        total = result.scalar_one_or_none()
        return total if total is not None else Decimal("0")

    async def list_by_status(
        self,
        request_id: UUID,
        status: str
    ) -> List[CrossUtilizationAllocation]:
        """
        List allocations by status for a specific request.

        Args:
            request_id: CrossUtilizationRequest ID
            status: Allocation status

        Returns:
            List of CrossUtilizationAllocations
        """
        stmt = select(CrossUtilizationAllocation).where(
            and_(
                CrossUtilizationAllocation.request_id == request_id,
                CrossUtilizationAllocation.status == status
            )
        )
        stmt = self._apply_soft_delete_filter(stmt)
        stmt = stmt.order_by(CrossUtilizationAllocation.created_at)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())


    async def list_pending(
        self,
        request_id: Optional[UUID] = None,
        department_id: Optional[UUID] = None,
        department_ids: Optional[List[UUID]] = None
    ) -> List:
        """
        List pending allocations for approval.

        Args:
            request_id: Optional request filter
            department_id: Optional department filter

        Returns:
            List of pending CrossUtilizationAllocations
        """
        conditions = [CrossUtilizationAllocation.status == 'pending']

        if request_id:
            conditions.append(CrossUtilizationAllocation.request_id == request_id)
        dept_clause = department_scope_clause(
            CrossUtilizationAllocation.donor_department_id,
            department_id,
            department_ids,
        )
        if dept_clause is not None:
            conditions.append(dept_clause)

        stmt = select(CrossUtilizationAllocation).where(and_(*conditions))
        stmt = self._apply_soft_delete_filter(stmt)
        stmt = stmt.order_by(CrossUtilizationAllocation.created_at)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())
