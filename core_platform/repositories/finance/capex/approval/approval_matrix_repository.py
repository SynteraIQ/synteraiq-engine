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

        Order: cross-util constraint (if any), category / legacy is_budgeted, then amount and other keys.

        Args:
            matrix_conditions: Conditions from ApprovalMatrix (amounts in account currency unit)
            proposal_conditions: Attributes from proposal (amounts in account currency unit)

        Returns:
            True if all conditions match

        Band boundary example: matrices with amount_min/max (0, 10) and (10, 20) in the same unit mean
        amounts >= 0 and < 10 for the first, and >= 10 and < 20 for the second; amount exactly 10 matches only the second.
        """
        import logging
        logger = logging.getLogger(__name__)

        # STEP 1: Cross-util filter (only when matrix explicitly targets cross-util flows)
        #
        # Legacy/UI used to always persist requires_cross_util: false. That must NOT exclude
        # cross-util proposals from generic 0–10L-style chains. Semantics:
        # - Missing or False on matrix: wildcard (matches cross-util and non–cross-util)
        # - True on matrix: matrix applies only when the proposal uses cross-utilization
        matrix_requires_cross = matrix_conditions.get("requires_cross_util")
        proposal_requires_cross = proposal_conditions.get("requires_cross_util", False)

        if matrix_requires_cross is True:
            if not proposal_requires_cross:
                logger.info(
                    "  ❌ requires_cross_util: matrix is cross-util-only but proposal is not "
                    "[FAST FAIL - CROSS-UTIL FILTER]"
                )
                return False
            logger.info(
                "  ✅ requires_cross_util: cross-util-only matrix matches cross-util proposal "
                "[CROSS-UTIL FILTER PASSED]"
            )
        else:
            logger.info(
                f"  ✅ requires_cross_util: matrix is generic (matrix_flag={matrix_requires_cross!r}) "
                f"[CROSS-UTIL FILTER SKIPPED]"
            )

        # STEP 2: Check category (after cross-util filter)
        if "category" in matrix_conditions:
            expected_category = matrix_conditions["category"]
            proposal_category = proposal_conditions.get("category")
            if proposal_category != expected_category:
                logger.info(f"  ❌ category: {proposal_category} != {expected_category} [FAST FAIL - CATEGORY FILTER]")
                return False
            logger.info(f"  ✅ category: {proposal_category} == {expected_category} [CATEGORY FILTER PASSED]")

        # Legacy quick check for is_budgeted (older matrices)
        if "is_budgeted" in matrix_conditions:
            expected_is_budgeted = matrix_conditions["is_budgeted"]
            proposal_is_budgeted = proposal_conditions.get("is_budgeted")
            if proposal_is_budgeted != expected_is_budgeted:
                logger.info(f"  ❌ is_budgeted: {proposal_is_budgeted} != {expected_is_budgeted} [FAST FAIL]")
                return False
            logger.info(f"  ✅ is_budgeted: {proposal_is_budgeted} == {expected_is_budgeted}")

        # Then check other conditions (amount ranges, department_id, cross_util_type, etc.)
        for key, expected_value in matrix_conditions.items():
            # Skip already-checked conditions
            if key in ["is_budgeted", "requires_cross_util", "category"]:
                continue
            if key == "workflow_type":
                # Backward compatibility: treat workflow_type flag as requires_cross_util
                proposal_requires_cross = proposal_conditions.get("requires_cross_util", False)
                expected_cross = (expected_value == "cross_utilization")
                if proposal_requires_cross != expected_cross:
                    logger.info(f"  ❌ workflow_type mismatch (legacy): requires_cross_util={proposal_requires_cross} expected={expected_value}")
                    return False
                continue

            # Handle range conditions (amounts in account currency unit)
            # amount_min is inclusive (>=), amount_max is exclusive (<) to avoid boundary overlaps
            if key == "amount_min":
                proposal_amount = proposal_conditions.get("amount", 0)
                if proposal_amount < expected_value:
                    logger.info(f"  ❌ amount {proposal_amount} < amount_min {expected_value}")
                    return False
                logger.info(f"  ✅ amount {proposal_amount} >= amount_min {expected_value}")
            elif key == "amount_max":
                proposal_amount = proposal_conditions.get("amount", 0)
                if proposal_amount >= expected_value:
                    logger.info(f"  ❌ amount {proposal_amount} >= amount_max {expected_value} (exclusive)")
                    return False
                logger.info(f"  ✅ amount {proposal_amount} < amount_max {expected_value}")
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
            ApprovalMatrix.account_id == account_id,
            ApprovalMatrix.deleted_at.is_(None)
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

