"""
Approval Matrix Repository

Simplified repository for approval matrices with JSON levels.
"""

from typing import List, Optional, Dict, Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_
from sqlalchemy.dialects.postgresql import JSONB

from core_platform.entities.finance.capex.approval_matrix import ApprovalMatrix
from core_platform.repositories.base_repository import BaseRepository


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
            ApprovalMatrix with approval_levels JSON, or None
        """
        # Build base query
        query = select(ApprovalMatrix).where(
            and_(
                ApprovalMatrix.account_id == account_id,
                ApprovalMatrix.is_active == True,
                ApprovalMatrix.deleted_at.is_(None)
            )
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
        import logging
        logger = logging.getLogger(__name__)

        for matrix in matrices:
            logger.info(
                f"📋 Evaluating Matrix: {matrix.name} | "
                f"priority={matrix.priority} | "
                f"matrix_conditions={matrix.conditions} | "
                f"proposal_values={proposal_conditions}"
            )
            if self._matches_conditions(matrix.conditions, proposal_conditions):
                logger.info(f"✅ Matrix '{matrix.name}' MATCHED!")
                return matrix
            else:
                logger.info(f"❌ Matrix '{matrix.name}' did not match")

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

        IMPORTANT: All amounts are in account's default currency unit (NOT absolute rupees).
        Both matrix_conditions and proposal_conditions use the same currency unit.
        The currency unit is determined by account settings (typically Lacs, Crores, etc.).

        OPTIMIZATION: Checks most discriminating condition (is_budgeted) FIRST
        to fail fast and avoid unnecessary amount range checks.

        Args:
            matrix_conditions: Conditions from ApprovalMatrix (amounts in account currency unit)
            proposal_conditions: Attributes from proposal (amounts in account currency unit)

        Returns:
            True if all conditions match
        """
        import logging
        logger = logging.getLogger(__name__)

        # OPTIMIZATION: Check is_budgeted FIRST (most discriminating - 50% filter)
        if "is_budgeted" in matrix_conditions:
            expected_is_budgeted = matrix_conditions["is_budgeted"]
            proposal_is_budgeted = proposal_conditions.get("is_budgeted")
            if proposal_is_budgeted != expected_is_budgeted:
                logger.info(f"  ❌ is_budgeted: {proposal_is_budgeted} != {expected_is_budgeted} [FAST FAIL]")
                return False
            logger.info(f"  ✅ is_budgeted: {proposal_is_budgeted} == {expected_is_budgeted}")

        # Then check other conditions (amount ranges, department_id, etc.)
        for key, expected_value in matrix_conditions.items():
            # Skip is_budgeted (already checked above)
            if key == "is_budgeted":
                continue

            # Handle range conditions (amounts in account currency unit)
            if key == "amount_min":
                proposal_amount = proposal_conditions.get("amount", 0)
                if proposal_amount < expected_value:
                    logger.info(f"  ❌ amount {proposal_amount} < amount_min {expected_value}")
                    return False
                logger.info(f"  ✅ amount {proposal_amount} >= amount_min {expected_value}")
            elif key == "amount_max":
                proposal_amount = proposal_conditions.get("amount", 0)
                if proposal_amount > expected_value:
                    logger.info(f"  ❌ amount {proposal_amount} > amount_max {expected_value}")
                    return False
                logger.info(f"  ✅ amount {proposal_amount} <= amount_max {expected_value}")
            # Handle exact match conditions
            # IMPORTANT: Only check if matrix specifies this condition
            # If matrix doesn't have cross_util_type, it matches both regular AND cross-util proposals
            else:
                proposal_value = proposal_conditions.get(key)
                # If matrix specifies a condition, proposal must match it
                if proposal_value != expected_value:
                    logger.info(f"  ❌ {key}: {proposal_value} != {expected_value}")
                    return False
                logger.info(f"  ✅ {key}: {proposal_value} == {expected_value}")

        logger.info(f"  ✅ All conditions matched!")
        return True  # All conditions matched

    async def find_by_workspace(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        playbook_id: Optional[UUID] = None,
        active_only: bool = True
    ) -> List[ApprovalMatrix]:
        """
        Get all matrices for a workspace.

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

    async def find_cross_util_matrix(
        self,
        account_id: UUID,
        playbook_id: Optional[UUID] = None,
        exclude_id: Optional[UUID] = None
    ) -> Optional[ApprovalMatrix]:
        """
        Find existing cross-util approval matrix for a playbook.

        Only ONE cross-util matrix is allowed per playbook. This method checks
        if a cross-util matrix already exists.

        Args:
            account_id: Account UUID
            playbook_id: Playbook UUID (None for account-level)
            exclude_id: Matrix ID to exclude from search (for update operations)

        Returns:
            Existing cross-util matrix or None
        """
        query = select(ApprovalMatrix).where(
            and_(
                ApprovalMatrix.account_id == account_id,
                ApprovalMatrix.is_active == True,
                ApprovalMatrix.deleted_at.is_(None),
                ApprovalMatrix.conditions['workflow_type'].astext == 'cross_utilization'
            )
        )

        # Match playbook scope (including None for account-level)
        if playbook_id is not None:
            query = query.where(ApprovalMatrix.playbook_id == playbook_id)
        else:
            query = query.where(ApprovalMatrix.playbook_id.is_(None))

        # Exclude specific matrix (used during updates)
        if exclude_id:
            query = query.where(ApprovalMatrix.id != exclude_id)

        result = await self.session.execute(query)
        return result.scalar_one_or_none()
