"""
CapEx Approver Resolver

Resolves actual approver users for CapEx approval levels based on:
- Business role codes
- Department assignments
- Workspace membership

This is the CapEx-specific implementation of approver resolution.
"""

import logging
from typing import Dict, Any, List
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories.core.business_role import BusinessRoleRepository
from core_platform.services.workflow.common.approver_resolution_service import ApproverResolutionService
from core_platform.entities.finance.capex import CapExProposal
from core_platform.exceptions.business import BusinessException

logger = logging.getLogger(__name__)


class CapExApproverResolver:
    """
    Resolves approver users for CapEx approval levels.

    Single Responsibility: Map business role codes to actual user IDs
    for a given proposal context.
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self.business_role_repo = BusinessRoleRepository(session)
        self.approver_service = ApproverResolutionService(session)

    async def resolve_approvers_for_levels(
        self,
        approval_levels: List[Dict[str, Any]],
        proposal: CapExProposal,
        account_id: UUID,
        workspace_id: UUID
    ) -> Dict[str, List[str]]:
        """
        Resolve approvers for all approval levels.

        Args:
            approval_levels: List of approval level dicts from approval matrix
            proposal: CapEx proposal entity
            account_id: Account ID
            workspace_id: Workspace ID

        Returns:
            Dict mapping step_id -> list of approver user IDs (as strings)

        Raises:
            BusinessException: If no approvers found for any level
        """
        logger.info(f"Resolving approvers for {len(approval_levels)} approval levels")

        approvers_map = {}

        # Sort levels by level number
        sorted_levels = sorted(approval_levels, key=lambda l: l.get('level', 0))

        for level_data in sorted_levels:
            level_num = level_data.get('level', 0)
            role_code = level_data.get('business_role_code')
            step_id = f"approval_level_{level_num}"

            logger.info(f"Resolving level {level_num} | role={role_code}")

            # Resolve approvers for this level
            approver_users = await self._resolve_approvers_for_role(
                role_code=role_code,
                proposal=proposal,
                account_id=account_id,
                workspace_id=workspace_id,
                level_num=level_num
            )

            # Convert to user ID strings
            approver_user_ids = [str(user.id) for user in approver_users]

            logger.info(
                f"  ✅ Resolved {len(approver_user_ids)} approver(s): "
                f"{[u.email for u in approver_users]}"
            )

            approvers_map[step_id] = approver_user_ids

        return approvers_map

    async def _resolve_approvers_for_role(
        self,
        role_code: str,
        proposal: CapExProposal,
        account_id: UUID,
        workspace_id: UUID,
        level_num: int
    ):
        """
        Resolve approver users for a specific business role.

        Args:
            role_code: Business role code (e.g., "HOD", "SPG", "CFO")
            proposal: CapEx proposal
            account_id: Account ID
            workspace_id: Workspace ID
            level_num: Approval level number (for error messages)

        Returns:
            List of User entities

        Raises:
            BusinessException: If role not found or no approvers found
        """
        # Look up business role by code
        business_role = await self.business_role_repo.find_by_code(
            account_id=account_id,
            code=role_code
        )

        if not business_role:
            raise BusinessException(
                message=f"Business role '{role_code}' not found for level {level_num}",
                code="BUSINESS_ROLE_NOT_FOUND"
            )

        # Resolve approvers using the approver resolution service
        approvers = await self.approver_service.resolve_approvers_for_role(
            business_role_id=business_role.id,
            account_id=account_id,
            department_id=proposal.department_id,
            workspace_id=workspace_id
        )

        if not approvers:
            raise BusinessException(
                message=f"No approvers found for role '{role_code}' at level {level_num}",
                code="NO_APPROVERS_FOUND"
            )

        return approvers
