"""
Workflow Resolution Service

Dynamically resolves and creates workflows based on proposal details,
approval thresholds, approval chains, and budget availability.

This implements the Dynamic Workflow Resolution design from DYNAMIC_WORKFLOW_RESOLUTION.md
"""

from typing import Dict, List, Optional, Any
from uuid import UUID
from decimal import Decimal
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories.finance.approval_matrix_repository import (
    ApprovalMatrixRepository,
    ApprovalChainRepository
)
from core_platform.services.finance.approver_resolution_service import ApproverResolutionService
from core_platform.entities.finance.capex.capex_proposal import CapExProposal
from core_platform.entities.finance.capex.approval_matrix import ApprovalMatrix, ApprovalChain
from core_platform.exceptions import BusinessException, ResourceNotFoundException
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class WorkflowResolutionService:
    """
    Service for dynamically resolving workflows based on proposal details.

    Key responsibilities:
    1. Match approval matrix based on proposal amount, category, etc.
    2. Get approval chain from matched matrix
    3. Resolve actual approvers for each chain level
    4. Generate workflow definition for Temporal
    5. Handle budget shortfall and cross-utilization
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self.matrix_repo = ApprovalMatrixRepository(session)
        self.chain_repo = ApprovalChainRepository(session)
        self.approver_service = ApproverResolutionService(session)

    async def resolve_workflow_for_proposal(
        self,
        proposal: CapExProposal
    ) -> Dict[str, Any]:
        """
        Complete workflow resolution for a proposal.

        Steps:
        1. Match approval matrix
        2. Get approval chain
        3. Resolve approvers for each level
        4. Check budget availability
        5. Generate workflow definition

        Args:
            proposal: CapEx proposal entity

        Returns:
            Workflow definition dict with steps and approvers

        Raises:
            BusinessException: If no matrix matches or no approvers found
        """
        logger.info(
            f"Resolving workflow for proposal {proposal.id} | "
            f"amount={proposal.amount} | "
            f"category={proposal.category}"
        )

        # Step 1: Match approval matrix
        matrix = await self._match_approval_matrix(proposal)

        if not matrix:
            # No approval required - auto-approve or use default
            logger.info("No approval matrix matched - using auto-approve")
            return self._generate_auto_approve_workflow(proposal)

        logger.info(f"Matched matrix: {matrix.name} (priority={matrix.priority})")

        # Step 2: Get approval chain
        chain = await self._get_approval_chain(matrix)

        if not chain or not chain.levels:
            raise BusinessException(f"Approval matrix '{matrix.name}' has no approval chain configured")

        logger.info(f"Using approval chain: {chain.name} ({len(chain.levels)} levels)")

        # Step 3: Resolve approvers for each level
        approval_steps = await self._resolve_approval_steps(chain, proposal)

        # Step 4: Check budget availability (if budgeted)
        needs_cross_util = False
        budget_shortfall = Decimal('0')

        if proposal.category == 'budgeted':
            budget_status = await self._check_budget_availability(proposal)
            if budget_status['shortfall'] > 0:
                needs_cross_util = True
                budget_shortfall = budget_status['shortfall']
                logger.warning(
                    f"Budget shortfall detected | "
                    f"required={proposal.amount} | "
                    f"available={budget_status['available']} | "
                    f"shortfall={budget_shortfall}"
                )

        # Step 5: Generate workflow definition
        workflow_def = self._generate_workflow_definition(
            proposal=proposal,
            matrix=matrix,
            chain=chain,
            approval_steps=approval_steps,
            needs_cross_util=needs_cross_util,
            budget_shortfall=budget_shortfall
        )

        logger.info(f"✅ Workflow resolved | steps={len(approval_steps)} | cross_util={needs_cross_util}")

        return workflow_def

    async def _match_approval_matrix(
        self,
        proposal: CapExProposal
    ) -> Optional[ApprovalMatrix]:
        """
        Find the highest-priority matrix that matches proposal conditions.

        Conditions checked:
        - amount_min <= proposal.amount
        - amount_max >= proposal.amount (if set)
        - is_budgeted matches (if set)
        - Other custom conditions in matrix.conditions JSON

        Returns:
            Matching ApprovalMatrix or None if no match
        """
        # Build proposal conditions dict
        proposal_conditions = {
            "amount": float(proposal.amount),
            "is_budgeted": (proposal.category == 'budgeted'),
        }
        
        if proposal.department_id:
            proposal_conditions["department_id"] = str(proposal.department_id)

        # Use repository method to find matching matrix
        matrix = await self.matrix_repo.find_matching_matrix(
            account_id=proposal.account_id,
            proposal_conditions=proposal_conditions,
            workspace_id=proposal.workspace_id,
            playbook_id=proposal.playbook_id
        )

        if matrix:
            logger.info(f"Matched approval matrix: {matrix.name} (priority={matrix.priority})")
        else:
            logger.info("No approval matrix matched proposal conditions")

        return matrix


    async def _get_approval_chain(
        self,
        matrix: ApprovalMatrix
    ) -> Optional[ApprovalChain]:
        """Get the approval chain for a matched matrix."""
        if not matrix.chain_id:
            logger.error(f"Approval matrix '{matrix.name}' has no chain_id")
            return None

        chain = await self.chain_repo.get_by_id(matrix.chain_id)

        if not chain:
            logger.error(f"Approval chain {matrix.chain_id} not found")
            return None

        return chain

    async def _resolve_approval_steps(
        self,
        chain: ApprovalChain,
        proposal: CapExProposal
    ) -> List[Dict[str, Any]]:
        """
        Resolve approvers for each level in the approval chain.

        Returns:
            List of approval steps with resolved approvers
        """
        approval_steps = []

        # Sort levels by level_order
        sorted_levels = sorted(chain.levels, key=lambda l: l.level_order)

        for level in sorted_levels:
            logger.info(
                f"Resolving level {level.level_order} | "
                f"role={level.business_role.code if level.business_role else 'N/A'}"
            )

            # Resolve approvers for this level
            try:
                approvers = await self.approver_service.resolve_approvers_for_role(
                    business_role_id=level.business_role_id,
                    department_id=proposal.department_id,
                    workspace_id=proposal.workspace_id,
                    account_id=proposal.account_id
                )

                if not approvers:
                    raise BusinessException(
                        f"No approvers found for {level.business_role.code} at level {level.level_order}"
                    )

                logger.info(f"  ✅ Resolved {len(approvers)} approver(s): {[u.email for u in approvers]}")

                # Create approval step
                step = {
                    "level_order": level.level_order,
                    "business_role_id": str(level.business_role_id),
                    "business_role_code": level.business_role.code,
                    "business_role_name": level.business_role.name,
                    "approver_user_ids": [str(user.id) for user in approvers],
                    "approver_names": [user.full_name for user in approvers],
                    "approver_emails": [user.email for user in approvers],
                    "sla_hours": level.sla_hours or 24,
                    "can_delegate": level.can_delegate or False,
                    "is_parallel": level.is_parallel or False
                }

                approval_steps.append(step)

            except BusinessException as e:
                logger.error(f"Failed to resolve approvers for level {level.level_order}: {e}")
                raise

        return approval_steps

    async def _check_budget_availability(
        self,
        proposal: CapExProposal
    ) -> Dict[str, Any]:
        """
        Check if proposal amount exceeds available budget.

        Returns:
            {
                "available": Decimal,
                "required": Decimal,
                "shortfall": Decimal
            }
        """
        # For Phase 1, we'll do a simple check
        # In Phase 2, this will integrate with BudgetCheckHelper

        # TODO: Implement proper budget check
        # For now, assume budget is always available (no shortfall)

        return {
            "available": proposal.amount,
            "required": proposal.amount,
            "shortfall": Decimal('0')
        }

    def _generate_workflow_definition(
        self,
        proposal: CapExProposal,
        matrix: ApprovalMatrix,
        chain: ApprovalChain,
        approval_steps: List[Dict[str, Any]],
        needs_cross_util: bool = False,
        budget_shortfall: Decimal = Decimal('0')
    ) -> Dict[str, Any]:
        """
        Generate complete workflow definition for Temporal execution.

        Returns:
            Workflow definition dict ready for Temporal
        """
        steps = []

        # Add cross-util wait step if needed
        if needs_cross_util:
            steps.append({
                "type": "cross_utilization_wait",
                "shortfall_amount": float(budget_shortfall),
                "required_amount": float(proposal.amount),
                "cross_util_type": proposal.cross_util_type or "none"
            })

        # Add approval steps
        for step in approval_steps:
            steps.append({
                "type": "approval",
                **step
            })

        # Generate complete workflow definition
        workflow_def = {
            "workflow_type": "capex_approval",
            "entity_type": "capex_proposal",
            "entity_id": str(proposal.id),
            "proposal_id": str(proposal.id),
            "proposal_no": proposal.proposal_no,
            "proposal_name": proposal.name,
            "proposal_amount": float(proposal.amount),
            "proposal_category": proposal.category,
            "matched_matrix_id": str(matrix.id),
            "matched_matrix_name": matrix.name,
            "approval_chain_id": str(chain.id),
            "approval_chain_name": chain.name,
            "steps": steps,
            "total_approval_levels": len(approval_steps),
            "needs_cross_util": needs_cross_util,
            "estimated_duration_hours": sum(step.get("sla_hours", 24) for step in approval_steps)
        }

        return workflow_def

    def _generate_auto_approve_workflow(
        self,
        proposal: CapExProposal
    ) -> Dict[str, Any]:
        """
        Generate an auto-approve workflow when no matrix matches.

        Used for:
        - Very low amounts (below threshold)
        - No approval matrices configured
        """
        logger.info("Generating auto-approve workflow")

        return {
            "workflow_type": "capex_approval",
            "entity_type": "capex_proposal",
            "entity_id": str(proposal.id),
            "proposal_id": str(proposal.id),
            "proposal_no": proposal.proposal_no,
            "proposal_name": proposal.name,
            "proposal_amount": float(proposal.amount),
            "proposal_category": proposal.category,
            "steps": [
                {
                    "type": "auto_approve",
                    "reason": "Below approval threshold or no approval required"
                }
            ],
            "total_approval_levels": 0,
            "needs_cross_util": False,
            "estimated_duration_hours": 0,
            "auto_approved": True
        }

