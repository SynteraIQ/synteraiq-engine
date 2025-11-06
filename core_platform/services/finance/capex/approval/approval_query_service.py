"""
CapEx Approval Query Service

READ-ONLY service for listing approvals.
Returns enriched proposal data for workflows assigned to a user.

ARCHITECTURE:
- Fetches workflow runs (with optional user assignment filter)
- Returns enriched proposal data
- Frontend calls WorkflowQueryService separately for workflow steps/detail

DOMAIN:
- Lives in CapEx domain (knows about proposals)
- Delegates to WorkflowQueryService for workflow data
"""

from typing import Dict, Any, Optional, List
from uuid import UUID
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories.finance.capex import CapExProposalRepository
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.exceptions import BusinessException
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class ApprovalQueryService:
    """
    Query service for listing approvals.

    Returns enriched proposals for workflows (with optional user assignment filter).

    Frontend calls:
    - This service → Get approval list (enriched proposals)
    - WorkflowQueryService → Get workflow steps/detail
    - WorkflowStepOrchestrationService → Approve/reject/hold actions
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self.proposal_repo = CapExProposalRepository(session)

        # Lazy-load services (dependency injection)
        self._proposal_service = None
        self._workflow_query_service = None

    @property
    def proposal_service(self):
        """Lazy-load ProposalService for enrichment."""
        if self._proposal_service is None:
            from core_platform.services.finance.capex.proposal import CapExProposalService
            self._proposal_service = CapExProposalService(self.session)
        return self._proposal_service

    @property
    def workflow_query_service(self):
        """
        Lazy-load WorkflowQueryService for workflow/step queries.

        ARCHITECTURE: CapEx approval service should NOT access StepRun directly!
        It should delegate to generic WorkflowQueryService.
        """
        if self._workflow_query_service is None:
            from core_platform.services.workflow.execution import WorkflowQueryService
            self._workflow_query_service = WorkflowQueryService(self.session)
        return self._workflow_query_service

    async def list_approvals_for_user(
        self,
        user_id: Optional[UUID],
        account_id: UUID,
        workspace_id: Optional[UUID],
        my_approvals: bool = False,  # ✅ Added parameter!
        status: Optional[str] = None,
        category: Optional[str] = None,
        search_term: Optional[str] = None,
        limit: int = 20,
        offset: int = 0
    ) -> ServiceResult[Dict[str, Any]]:
        """
        List proposals that have active workflows.

        Flow:
        1. Fetch workflow runs
        2. Filter by user assignment (if my_approvals=True)
        3. Batch fetch and enrich proposals
        4. Return enriched proposals

        Args:
            user_id: User ID for filtering (None = all)
            account_id: Account ID (RBAC)
            workspace_id: Workspace ID (RBAC)
            my_approvals: If True, filter to workflows assigned to user
            status: Filter by workflow status
            category: Filter by proposal category
            search_term: Search term
            limit: Page size
            offset: Page offset

        Returns:
            ServiceResult with list of enriched proposals
        """
        try:
            logger.info(
                f"Listing approvals for user={user_id}, workspace={workspace_id}, "
                f"my_approvals={my_approvals}, status={status}, category={category}"
            )



            # 1. Get workflow runs via WorkflowQueryService
            result = await self.workflow_query_service.list_workflow_runs(
                account_id=account_id,
                workspace_id=workspace_id,
                entity_type='capex_proposal',
                status=status,
                search_term=search_term,
                sort_by='created_at',  # Sort by creation date
                sort_order='desc',     # Most recent first
                limit=limit * 2 if my_approvals else limit,
                offset=offset
            )

            if not result.success:
                return result

            workflow_runs = result.data['items']
            total = result.data['total']

            logger.info(f"Found {len(workflow_runs)} workflow runs (before user filtering)")

            # 2. Filter by user assignment if my_approvals=True
            if my_approvals and user_id:
                workflow_run_ids = [wr.id for wr in workflow_runs]

                filter_result = await self.workflow_query_service.filter_workflow_runs_by_user_assignment(
                    workflow_run_ids=workflow_run_ids,
                    user_id=user_id,
                    account_id=account_id
                )

                if not filter_result.success:
                    return filter_result

                filtered_ids = set(filter_result.data)
                workflow_runs = [wr for wr in workflow_runs if wr.id in filtered_ids]
                workflow_runs = workflow_runs[:limit]
                total = len(filtered_ids)

                logger.info(f"Filtered to {len(workflow_runs)} workflows assigned to user")

            logger.info(f"Returning {len(workflow_runs)} workflow runs")

            # 2. Batch fetch and enrich proposals
            proposal_ids = [wr.entity_id for wr in workflow_runs]
            logger.info(f"Fetching {len(proposal_ids)} proposals")

            proposals = await self.proposal_repo.find_by_ids(proposal_ids, account_id)
            enriched_proposals = await self.proposal_service._enrich_proposals_batch(proposals)

            # Create a map of proposal_id -> enriched_proposal for fast lookup
            # enriched has a 'proposal' key containing the entity
            enriched_map = {str(p['proposal'].id): p for p in enriched_proposals}

            # Flatten enriched proposals IN THE SAME ORDER as workflow_runs (preserves sort order)
            from api_gateway.mappers.finance.capex.proposal import CapExProposalMapper
            flattened_proposals = []
            for wr in workflow_runs:
                enriched = enriched_map.get(str(wr.entity_id))
                if enriched:
                    # Transform enriched proposal (entity + metadata) to response dict
                    flattened = CapExProposalMapper.transform_entity_to_response_dict(enriched)
                    flattened_proposals.append(flattened)

            logger.info(f"Returning {len(flattened_proposals)} enriched proposals")

            return ServiceResult.success_result(
                message=f"Found {len(flattened_proposals)} approvals",
                data={
                    'items': flattened_proposals,
                    'total': total
                }
            )

        except Exception as e:
            logger.error(f"Error listing approvals: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to list approvals",
                errors=[str(e)]
            )
