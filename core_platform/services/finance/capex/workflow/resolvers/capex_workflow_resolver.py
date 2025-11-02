"""
CapEx Workflow Resolver

Resolves workflow definitions for CapEx proposals based on:
- Approval matrix matching
- Budget availability
- Cross-utilization requirements
- Dynamic step injection

This is the CapEx-specific implementation of workflow resolution.
"""

import logging
from typing import Dict, Any, Optional
from uuid import UUID
from decimal import Decimal
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories.finance.capex.approval_matrix_repository import ApprovalMatrixRepository
from core_platform.entities.finance.capex import CapExProposal
from core_platform.entities.finance.capex.approval_matrix import ApprovalMatrix
from core_platform.exceptions.business import BusinessException

logger = logging.getLogger(__name__)


class CapExWorkflowResolver:
    """
    Resolves workflow definitions for CapEx proposals.

    Single Responsibility: Determine which workflow definition
    should be used for a given CapEx proposal.
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self.matrix_repo = ApprovalMatrixRepository(session)

    async def resolve_definition(
        self,
        entity_id: UUID,
        account_id: UUID,
        workspace_id: UUID,
        playbook_id: Optional[UUID] = None
    ) -> Dict[str, Any]:
        """
        Resolve workflow definition for a CapEx proposal.

        Steps:
        1. Load proposal entity
        2. Match approval matrix
        3. Check budget availability (cross-util detection)
        4. Generate workflow definition with steps

        Args:
            entity_id: Proposal ID
            account_id: Account ID
            workspace_id: Workspace ID
            playbook_id: Optional playbook ID

        Returns:
            Workflow definition dict ready for execution

        Raises:
            BusinessException: If no approval matrix matches
        """
        logger.info(f"Resolving workflow definition for proposal {entity_id}")

        # Step 1: Load proposal
        proposal = await self._load_proposal(entity_id, workspace_id)

        # Step 2: Match approval matrix
        matrix = await self._match_approval_matrix(proposal)

        if not matrix:
            raise BusinessException(
                message=(
                    f"No approval matrix configured for proposals with amount ₹{proposal.amount:,.2f} "
                    f"and category '{proposal.category}'. Please configure an approval matrix."
                ),
                code="NO_APPROVAL_MATRIX"
            )

        if not matrix.approval_levels or len(matrix.approval_levels) == 0:
            raise BusinessException(
                message=f"Approval matrix '{matrix.name}' has no approval levels configured.",
                code="NO_APPROVAL_LEVELS"
            )

        logger.info(
            f"Matched approval matrix: {matrix.name} "
            f"(priority={matrix.priority}, levels={len(matrix.approval_levels)})"
        )

        # Step 3: Check for cross-utilization
        needs_cross_util = proposal.cross_util_type and proposal.cross_util_type != 'none'
        cross_util_request_id = None

        if needs_cross_util:
            cross_util_request_id = await self._get_cross_util_request_id(proposal)
            logger.info(f"Cross-utilization detected: type={proposal.cross_util_type}, request_id={cross_util_request_id}")

        # Step 4: Generate workflow definition
        workflow_def = self._generate_workflow_definition(
            proposal=proposal,
            matrix=matrix,
            needs_cross_util=needs_cross_util,
            cross_util_request_id=cross_util_request_id
        )

        return workflow_def

    async def resolve_approvers(
        self,
        entity_id: UUID,
        workflow_definition: Dict[str, Any],
        account_id: UUID,
        workspace_id: UUID
    ) -> Dict[str, Any]:
        """
        Resolve approvers for workflow steps.

        This delegates to CapExApproverResolver for actual approver resolution.

        Args:
            entity_id: Proposal ID
            workflow_definition: Workflow definition from resolve_definition()
            account_id: Account ID
            workspace_id: Workspace ID

        Returns:
            Map of step_id -> list of approver user IDs
        """
        from .capex_approver_resolver import CapExApproverResolver

        approver_resolver = CapExApproverResolver(self.session)

        # Load proposal
        proposal = await self._load_proposal(entity_id, workspace_id)

        # Get approval levels from workflow definition
        approval_levels = workflow_definition.get('approval_levels', [])

        # Resolve approvers for each level
        approvers_map = await approver_resolver.resolve_approvers_for_levels(
            approval_levels=approval_levels,
            proposal=proposal,
            account_id=account_id,
            workspace_id=workspace_id
        )

        return approvers_map

    async def _load_proposal(self, proposal_id: UUID, workspace_id: UUID) -> CapExProposal:
        """Load proposal entity."""
        from core_platform.services.finance.capex import CapExProposalService

        proposal_service = CapExProposalService(self.session)
        proposal = await proposal_service.get_proposal(proposal_id, workspace_id)

        if not proposal:
            raise BusinessException(
                message=f"Proposal {proposal_id} not found",
                code="PROPOSAL_NOT_FOUND"
            )

        return proposal

    async def _match_approval_matrix(self, proposal: CapExProposal) -> Optional[ApprovalMatrix]:
        """
        Find the highest-priority approval matrix that matches proposal.

        Matching criteria:
        - amount_min <= proposal.amount
        - amount_max >= proposal.amount (if set)
        - is_budgeted matches (if set)
        - Other custom conditions in matrix.conditions JSON
        """
        proposal_conditions = {
            "amount": float(proposal.amount),
            "is_budgeted": (proposal.category == 'budgeted'),
        }

        if proposal.department_id:
            proposal_conditions["department_id"] = str(proposal.department_id)

        matrix = await self.matrix_repo.find_matching_matrix(
            account_id=proposal.account_id,
            proposal_conditions=proposal_conditions,
            workspace_id=proposal.workspace_id,
            playbook_id=proposal.playbook_id
        )

        return matrix

    async def _get_cross_util_request_id(self, proposal: CapExProposal) -> Optional[UUID]:
        """Get cross-utilization request ID if it exists."""
        try:
            from core_platform.services.finance.budget import CrossUtilizationService

            cross_util_service = CrossUtilizationService(self.session)
            request_id = await cross_util_service.get_request_id_by_triggering_entity(
                triggering_entity_type='CapExProposal',
                triggering_entity_id=proposal.id
            )
            return request_id
        except Exception as e:
            logger.warning(f"Failed to get cross_util_request_id: {e}")
            return None

    def _generate_workflow_definition(
        self,
        proposal: CapExProposal,
        matrix: ApprovalMatrix,
        needs_cross_util: bool = False,
        cross_util_request_id: Optional[UUID] = None
    ) -> Dict[str, Any]:
        """
        Generate workflow definition dict.

        Returns a workflow definition with:
        - Metadata (entity info, matrix info)
        - Approval levels from matrix
        - Cross-util configuration (if needed)
        - Step groups for sequential execution
        """
        workflow_def = {
            # Metadata
            "workflow_type": "capex_approval",
            "workflow_name": f"CapEx Approval - {matrix.name}",
            "entity_type": "capex_proposal",
            "entity_id": str(proposal.id),
            "proposal_id": str(proposal.id),
            "proposal_no": proposal.proposal_no,
            "proposal_name": proposal.name,
            "proposal_amount": float(proposal.amount),
            "proposal_category": proposal.category,

            # Approval matrix info
            "matched_matrix_id": str(matrix.id),
            "matched_matrix_name": matrix.name,
            "approval_levels": matrix.approval_levels,  # Pass through for approver resolution

            # Cross-utilization config
            "needs_cross_util": needs_cross_util,
            "cross_util_type": proposal.cross_util_type if needs_cross_util else None,
            "cross_util_request_id": str(cross_util_request_id) if cross_util_request_id else None,

            # Execution config
            "total_approval_levels": len(matrix.approval_levels),
            "estimated_duration_hours": sum(
                level.get("sla_hours", 24) for level in matrix.approval_levels
            ),

            # Step groups (will be populated by execution service)
            "step_groups": [
                {
                    "id": "approval_sequence",
                    "name": "Approval Sequence",
                    "execution_type": "sequential",
                    "steps": []  # Will be populated by execution service
                }
            ]
        }

        logger.info(
            f"Generated workflow definition: "
            f"type={workflow_def['workflow_type']}, "
            f"levels={workflow_def['total_approval_levels']}, "
            f"cross_util={needs_cross_util}"
        )

        return workflow_def
