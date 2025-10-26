"""
Approval Matrix Repositories

Handles database operations for approval matrix entities.
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_, func
from sqlalchemy.orm import selectinload

from core_platform.entities.finance.capex.approval_matrix import (
    ApprovalMatrix,
    ApprovalChain,
    ApprovalLevel
)
from core_platform.repositories.base_repository import BaseRepository


class ApprovalChainRepository(BaseRepository[ApprovalChain]):
    """Repository for ApprovalChain entities."""

    def __init__(self, session: AsyncSession):
        super().__init__(ApprovalChain, session)

    async def find_by_account(
        self,
        account_id: UUID,
        active_only: bool = True
    ) -> List[ApprovalChain]:
        """
        Get all approval chains for an account.

        Args:
            account_id: Account UUID
            active_only: Only return active chains

        Returns:
            List of approval chains with levels loaded
        """
        query = select(ApprovalChain).where(
            ApprovalChain.account_id == account_id
        ).options(
            selectinload(ApprovalChain.levels).selectinload(ApprovalLevel.business_role).selectinload(ApprovalLevel.business_role)
        )

        if active_only:
            query = query.where(ApprovalChain.is_active == True)

        query = query.order_by(ApprovalChain.name)

        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def find_by_name(
        self,
        account_id: UUID,
        name: str
    ) -> Optional[ApprovalChain]:
        """
        Find approval chain by name.

        Args:
            account_id: Account UUID
            name: Chain name

        Returns:
            ApprovalChain or None
        """
        query = select(ApprovalChain).where(
            and_(
                ApprovalChain.account_id == account_id,
                ApprovalChain.name == name,
                ApprovalChain.deleted_at.is_(None)
            )
        ).options(
            selectinload(ApprovalChain.levels).selectinload(ApprovalLevel.business_role)
        )

        result = await self.session.execute(query)
        return result.scalar_one_or_none()


class ApprovalLevelRepository(BaseRepository[ApprovalLevel]):
    """Repository for ApprovalLevel entities."""

    def __init__(self, session: AsyncSession):
        super().__init__(ApprovalLevel, session)

    async def find_by_chain(
        self,
        chain_id: UUID
    ) -> List[ApprovalLevel]:
        """
        Get all levels for a chain, ordered by level_order.

        Args:
            chain_id: ApprovalChain UUID

        Returns:
            List of approval levels in order
        """
        query = select(ApprovalLevel).where(
            and_(
                ApprovalLevel.chain_id == chain_id,
                ApprovalLevel.deleted_at.is_(None)
            )
        ).order_by(ApprovalLevel.level_order)

        result = await self.session.execute(query)
        return list(result.scalars().all())


class ApprovalMatrixRepository(BaseRepository[ApprovalMatrix]):
    """Repository for ApprovalMatrix entities."""

    def __init__(self, session: AsyncSession):
        super().__init__(ApprovalMatrix, session)

    async def find_matching_matrix(
        self,
        account_id: UUID,
        proposal_conditions: Dict[str, Any],
        workspace_id: Optional[UUID] = None,
        playbook_id: Optional[UUID] = None
    ) -> Optional[ApprovalMatrix]:
        """
        Find the highest priority matrix that matches proposal conditions.

        Args:
            account_id: Account UUID
            proposal_conditions: Proposal attributes to match against
            workspace_id: Optional workspace filter
            playbook_id: Optional playbook filter

        Returns:
            ApprovalMatrix with chain and levels loaded, or None
        """
        # Build base query
        query = select(ApprovalMatrix).where(
            and_(
                ApprovalMatrix.account_id == account_id,
                ApprovalMatrix.is_active == True,
                ApprovalMatrix.deleted_at.is_(None)
            )
        ).options(
            selectinload(ApprovalMatrix.chain).selectinload(ApprovalChain.levels)
        )

        # Filter by workspace (include account-level matrices)
        if workspace_id:
            query = query.where(
                or_(
                    ApprovalMatrix.workspace_id == workspace_id,
                    ApprovalMatrix.workspace_id.is_(None)  # Account-level
                )
            )
        else:
            query = query.where(ApprovalMatrix.workspace_id.is_(None))

        # Filter by playbook (include all-playbook matrices)
        if playbook_id:
            query = query.where(
                or_(
                    ApprovalMatrix.playbook_id == playbook_id,
                    ApprovalMatrix.playbook_id.is_(None)  # All playbooks
                )
            )

        # Order by priority (highest first)
        query = query.order_by(ApprovalMatrix.priority.desc())

        result = await self.session.execute(query)
        matrices = list(result.scalars().all())

        # Find first matrix where ALL conditions match
        for matrix in matrices:
            if self._matches_conditions(matrix.conditions, proposal_conditions):
                return matrix

        return None

    def _matches_conditions(
        self,
        matrix_conditions: Dict[str, Any],
        proposal_conditions: Dict[str, Any]
    ) -> bool:
        """
        Check if proposal matches matrix conditions.

        Only checks conditions defined in matrix.
        All matrix conditions must match.

        Args:
            matrix_conditions: Conditions from ApprovalMatrix
            proposal_conditions: Attributes from proposal

        Returns:
            True if all conditions match
        """
        for key, expected_value in matrix_conditions.items():
            # Handle range conditions
            if key == "amount_min":
                if proposal_conditions.get("amount", 0) < expected_value:
                    return False
            elif key == "amount_max":
                if proposal_conditions.get("amount", 0) > expected_value:
                    return False
            # Handle exact match conditions
            else:
                if proposal_conditions.get(key) != expected_value:
                    return False

        return True  # All conditions matched

    async def find_by_workspace(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        playbook_id: Optional[UUID] = None,
        active_only: bool = True
    ) -> List[ApprovalMatrix]:
        """
        Get all matrices for a workspace, with chains and levels loaded.

        Args:
            account_id: Account UUID
            workspace_id: Optional workspace filter
            playbook_id: Optional playbook filter
            active_only: Only return active matrices

        Returns:
            List of approval matrices ordered by priority
        """
        query = select(ApprovalMatrix).where(
            ApprovalMatrix.account_id == account_id
        ).options(
            selectinload(ApprovalMatrix.chain).selectinload(ApprovalChain.levels)
        )

        if workspace_id:
            query = query.where(
                or_(
                    ApprovalMatrix.workspace_id == workspace_id,
                    ApprovalMatrix.workspace_id.is_(None)
                )
            )

        if playbook_id:
            query = query.where(
                or_(
                    ApprovalMatrix.playbook_id == playbook_id,
                    ApprovalMatrix.playbook_id.is_(None)
                )
            )

        if active_only:
            query = query.where(ApprovalMatrix.is_active == True)

        query = query.order_by(ApprovalMatrix.priority.desc())

        result = await self.session.execute(query)
        return list(result.scalars().all())

