"""
Repository for CapEx Budget Movement operations.

Handles data access for budget movement tracking and audit trails.
"""

from typing import List, Optional, Tuple
from uuid import UUID
from datetime import datetime

from sqlalchemy import select, and_, desc, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from core_platform.entities.finance.capex.budget_movement import CapExBudgetMovement
from core_platform.repositories.base_repository import BaseRepository
from core_platform.utils.department_query import department_scope_clause


class CapExBudgetMovementRepository(BaseRepository[CapExBudgetMovement]):
    """Repository for CapEx budget movement operations."""

    def __init__(self, session: AsyncSession):
        super().__init__(CapExBudgetMovement, session)

    async def list_movements(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        playbook_id: Optional[UUID] = None,
        proposal_id: Optional[UUID] = None,
        department_id: Optional[UUID] = None,
        department_ids: Optional[List[UUID]] = None,
        movement_type: Optional[str] = None,
        from_entity_type: Optional[str] = None,
        to_entity_type: Optional[str] = None,
        fiscal_year: Optional[int] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        sort_by: str = "performed_at",
        sort_order: str = "desc",
        limit: int = 50,
        offset: int = 0
    ) -> Tuple[List[CapExBudgetMovement], int]:
        """
        List budget movements with flexible filtering.

        Args:
            account_id: Account ID (required)
            workspace_id: Filter by workspace
            playbook_id: Filter by playbook
            proposal_id: Filter by proposal
            movement_type: Filter by movement type
            from_entity_type: Filter by source entity type
            to_entity_type: Filter by target entity type
            fiscal_year: Filter by fiscal year
            date_from: Filter movements after this date
            date_to: Filter movements before this date
            sort_by: Field to sort by
            sort_order: Sort direction ('asc' or 'desc')
            limit: Page size
            offset: Page offset

        Returns:
            Tuple of (movements list, total count)
        """
        # Build base query
        from core_platform.entities.finance.capex.capex_proposal import CapExProposal

        stmt = select(CapExBudgetMovement)

        # Eager load relationships to avoid lazy loading in async context
        # Use contains_eager when we also need to filter on the joined table
        needs_proposal_filter = account_id or workspace_id or playbook_id

        if needs_proposal_filter:
            # Join and filter on proposal fields
            from sqlalchemy.orm import contains_eager
            stmt = stmt.join(CapExProposal, CapExBudgetMovement.proposal_id == CapExProposal.id)
            stmt = stmt.options(
                contains_eager(CapExBudgetMovement.proposal),  # Use the join for eager loading
                joinedload(CapExBudgetMovement.performer)  # Separate join for performer
            )
        else:
            # No filtering needed, just eager load
            stmt = stmt.options(
                joinedload(CapExBudgetMovement.proposal),
                joinedload(CapExBudgetMovement.performer)
            )

        # Build filters
        filters = []
        if account_id:
            filters.append(CapExProposal.account_id == account_id)
        if workspace_id:
            filters.append(CapExProposal.workspace_id == workspace_id)
        if playbook_id:
            filters.append(CapExProposal.playbook_id == playbook_id)
        if proposal_id:
            filters.append(CapExBudgetMovement.proposal_id == proposal_id)
        dept_clause = department_scope_clause(
            CapExProposal.department_id, department_id, department_ids
        )
        if dept_clause is not None:
            filters.append(dept_clause)
        if movement_type:
            filters.append(CapExBudgetMovement.movement_type == movement_type)
        if from_entity_type:
            filters.append(CapExBudgetMovement.from_entity_type == from_entity_type)
        if to_entity_type:
            filters.append(CapExBudgetMovement.to_entity_type == to_entity_type)
        if fiscal_year:
            filters.append(CapExBudgetMovement.fiscal_year == fiscal_year)
        if date_from:
            filters.append(CapExBudgetMovement.performed_at >= date_from)
        if date_to:
            filters.append(CapExBudgetMovement.performed_at <= date_to)

        if filters:
            stmt = stmt.where(and_(*filters))

        # Count total
        count_stmt = select(func.count()).select_from(stmt.alias())
        count_result = await self.session.execute(count_stmt)
        total = count_result.scalar() or 0

        # Sorting
        if hasattr(CapExBudgetMovement, sort_by):
            sort_column = getattr(CapExBudgetMovement, sort_by)
            if sort_order.lower() == "asc":
                stmt = stmt.order_by(sort_column.asc())
            else:
                stmt = stmt.order_by(sort_column.desc())
        else:
            stmt = stmt.order_by(desc(CapExBudgetMovement.performed_at))

        # Pagination
        stmt = stmt.limit(limit).offset(offset)

        # Execute
        result = await self.session.execute(stmt)
        movements = list(result.scalars().all())

        return movements, total

    async def get_by_id_with_details(
        self,
        movement_id: UUID,
        account_id: UUID
    ) -> Optional[CapExBudgetMovement]:
        """
        Get a single budget movement by ID with related data.

        Args:
            movement_id: Movement ID
            account_id: Account ID for security

        Returns:
            CapExBudgetMovement or None
        """
        stmt = select(CapExBudgetMovement).where(
            CapExBudgetMovement.id == movement_id
        )

        # Add account filter for security
        from core_platform.entities.finance.capex.capex_proposal import CapExProposal
        stmt = stmt.join(CapExProposal).where(CapExProposal.account_id == account_id)

        # Eager load related data if needed
        stmt = stmt.options(joinedload(CapExBudgetMovement.proposal))

        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

