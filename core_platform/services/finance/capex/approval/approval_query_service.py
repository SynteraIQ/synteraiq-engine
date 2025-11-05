"""
CapEx Approval Query Service

READ-ONLY service for approval listing and detail views.
Orchestrates queries across proposal, workflow, and user domains
to provide complete data for approval UX in a single API call.

ARCHITECTURE:
- This is a QUERY service (read-only)
- For ACTIONS (approve/reject/hold), use WorkflowApprovalService
- Handles RBAC at service layer (router makes single service call)
- Orchestrates calls to WorkflowQueryService + ProposalService

DOMAIN:
- Lives in CapEx domain (knows about proposals)
- Depends on Workflow domain (queries workflows)
- When we add PurchaseOrders, we'll have POApprovalQueryService
"""

from typing import Dict, Any, Optional, List
from uuid import UUID
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories.finance.capex import CapExProposalRepository
from core_platform.repositories.workflow import WorkflowRunRepository, StepRunRepository
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.exceptions import BusinessException
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class ApprovalQueryService:
    """
    Read-only query service for approval UX.

    Orchestrates data from multiple domains (workflow, proposal, user)
    to provide everything approver needs in single API call.

    Methods:
    - list_approvals_for_user() - List with proposal summary
    - get_approval_detail() - Complete detail for decision-making

    NOT included (use WorkflowApprovalService):
    - approve_step()
    - reject_step()
    - hold_workflow()
    - release_workflow()
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self.proposal_repo = CapExProposalRepository(session)
        self.workflow_run_repo = WorkflowRunRepository(session)
        self.step_run_repo = StepRunRepository(session)

        # Lazy-load proposal service for enrichment
        self._proposal_service = None

    @property
    def proposal_service(self):
        """Lazy-load ProposalService for enrichment."""
        if self._proposal_service is None:
            from core_platform.services.finance.capex.proposal import CapExProposalService
            self._proposal_service = CapExProposalService(self.session)
        return self._proposal_service

    async def list_approvals_for_user(
        self,
        user_id: UUID,
        account_id: UUID,
        workspace_id: UUID,
        status: Optional[str] = None,
        category: Optional[str] = None,
        search_term: Optional[str] = None,
        limit: int = 20,
        offset: int = 0
    ) -> ServiceResult[Dict[str, Any]]:
        """
        List approvals for a user with proposal summary and workflow progress.

        Orchestrates:
        1. Fetch workflow runs (assigned to this user)
        2. Batch fetch proposals
        3. Batch fetch step runs for progress
        4. Combine into enriched response

        Args:
            user_id: User to get approvals for
            account_id: Account ID (RBAC)
            workspace_id: Workspace ID (RBAC)
            status: Filter by status
            category: Filter by proposal category
            search_term: Search in proposal/workflow
            limit: Page size
            offset: Page offset

        Returns:
            ServiceResult with enriched approval list
        """
        try:
            logger.info(
                f"Listing approvals for user={user_id}, workspace={workspace_id}, "
                f"status={status}, category={category}"
            )

            # TODO: RBAC check - user can access this workspace
            # await self.rbac_service.check_workspace_access(user_id, workspace_id)

            # 1. Get workflow runs for this user
            # TODO: Add assigned_to_user_id filter to repository
            workflow_runs, total = await self.workflow_run_repo.search_workflow_runs(
                account_id=account_id,
                workspace_id=workspace_id,
                entity_type='capex_proposal',
                status=status,
                search_term=search_term,
                limit=limit,
                offset=offset
            )

            logger.info(f"Found {len(workflow_runs)} workflow runs")

            # 2. Batch fetch proposals
            proposal_ids = [wr.entity_id for wr in workflow_runs]
            proposals = await self.proposal_repo.find_by_ids(proposal_ids)

            # 3. Enrich proposals using ProposalService (same as proposal list!)
            # This gives us all the display fields, department names, etc.
            enriched_proposals = await self.proposal_service._enrich_proposals_batch(proposals)
            enriched_proposals_map = {p['id']: p for p in enriched_proposals}

            # 4. Batch fetch step runs for workflow progress
            workflow_run_ids = [wr.id for wr in workflow_runs]
            all_step_runs = await self.step_run_repo.find_by_workflow_run_ids(workflow_run_ids)
            step_runs_map = {}
            for step in all_step_runs:
                if step.workflow_run_id not in step_runs_map:
                    step_runs_map[step.workflow_run_id] = []
                step_runs_map[step.workflow_run_id].append(step)

            # 5. Combine enriched proposal + workflow progress
            enriched_approvals = []
            for workflow_run in workflow_runs:
                enriched_proposal = enriched_proposals_map.get(workflow_run.entity_id)
                step_runs = step_runs_map.get(workflow_run.id, [])

                # Apply category filter (post-query for now)
                if category and enriched_proposal and enriched_proposal.get('category') != category:
                    total -= 1
                    continue

                # Add workflow progress to enriched proposal
                approval_item = self._add_workflow_progress_to_proposal(
                    enriched_proposal=enriched_proposal,
                    workflow_run=workflow_run,
                    step_runs=step_runs
                )

                enriched_approvals.append(approval_item)

            logger.info(f"Enriched {len(enriched_approvals)} approvals")

            return ServiceResult.success_result(
                message=f"Found {len(enriched_approvals)} approvals",
                data={
                    'items': enriched_approvals,
                    'total': total
                }
            )

        except Exception as e:
            logger.error(f"Error listing approvals: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to list approvals",
                errors=[str(e)]
            )

    async def get_approval_detail(
        self,
        workflow_run_id: UUID,
        user_id: UUID,
        account_id: UUID,
        workspace_id: UUID
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get COMPLETE approval detail for decision-making.

        Returns EVERYTHING approver needs in ONE call:
        - Complete proposal details (all fields)
        - Attachments
        - Budget information
        - Workflow progress
        - Previous approvals (timeline)
        - Next approvals (what happens after me)
        - SLA information
        - Available actions (can I approve/reject/hold/delegate?)

        This is the "Note for Approval" view - all context in one response.

        Args:
            workflow_run_id: Workflow run ID
            user_id: Current user (for RBAC and "my role" info)
            account_id: Account ID (RBAC)
            workspace_id: Workspace ID (RBAC)

        Returns:
            ServiceResult with complete approval context
        """
        try:
            logger.info(
                f"Getting approval detail | workflow_run={workflow_run_id}, "
                f"user={user_id}"
            )

            # TODO: RBAC check - user can access this workflow/proposal
            # await self.rbac_service.check_workflow_access(user_id, workflow_run_id)

            # 1. Get workflow run
            workflow_run = await self.workflow_run_repo.get_by_id(workflow_run_id)
            if not workflow_run:
                return ServiceResult.error_result(
                    message=f"Workflow {workflow_run_id} not found",
                    errors=["WORKFLOW_NOT_FOUND"]
                )

            # 2. Get complete proposal
            from ..proposal import CapExProposalService
            proposal_service = CapExProposalService(self.session)

            proposal_result = await proposal_service.get_proposal_with_result(
                proposal_id=workflow_run.entity_id,
                workspace_id=workspace_id
            )

            if not proposal_result.success:
                return ServiceResult.error_result(
                    message="Proposal not found",
                    errors=["PROPOSAL_NOT_FOUND"]
                )

            proposal_data = proposal_result.data

            # 3. Get workflow detail (steps, timeline)
            from core_platform.services.workflow.execution import WorkflowQueryService
            workflow_query_service = WorkflowQueryService(self.session)

            workflow_result = await workflow_query_service.get_workflow_detail(
                workflow_run_id=workflow_run_id
            )

            if not workflow_result.success:
                return ServiceResult.error_result(
                    message="Workflow detail not found",
                    errors=["WORKFLOW_DETAIL_NOT_FOUND"]
                )

            workflow_data = workflow_result.data

            # 4. Calculate user's role in this approval
            my_role = await self._get_my_role_in_workflow(
                workflow_run=workflow_run,
                user_id=user_id
            )

            # 5. Determine available actions
            available_actions = await self._get_available_actions(
                workflow_run=workflow_run,
                user_id=user_id,
                my_role=my_role
            )

            # 6. Calculate SLA
            sla_info = self._calculate_sla(workflow_run, my_role)

            # 7. Build complete response
            return ServiceResult.success_result(
                message="Approval detail retrieved",
                data={
                    # Complete proposal (all fields, attachments, budget)
                    "proposal": proposal_data,

                    # Workflow progress and timeline
                    "workflow": workflow_data,

                    # My role in this approval
                    "my_role": my_role,

                    # What I can do
                    "available_actions": available_actions,

                    # Urgency
                    "sla": sla_info,

                    # For UI convenience
                    "workflow_run_id": str(workflow_run_id),
                    "is_my_turn": my_role.get('is_current_approver', False)
                }
            )

        except Exception as e:
            logger.error(f"Error getting approval detail: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get approval detail",
                errors=[str(e)]
            )

    def _add_workflow_progress_to_proposal(
        self,
        enriched_proposal: Dict[str, Any],
        workflow_run: 'WorkflowRun',
        step_runs: List['StepRun']
    ) -> Dict[str, Any]:
        """
        Add workflow progress to an already-enriched proposal.
        
        Takes enriched proposal (from ProposalService) and adds workflow info.
        This ensures approval list has SAME data as proposal list + workflow progress!
        """
        if not enriched_proposal:
            # Fallback if proposal not found
            enriched_proposal = {
                "id": str(workflow_run.entity_id),
                "name": "Proposal Not Found"
            }

        # Calculate progress
        total_steps = len(step_runs)
        completed_steps = sum(1 for s in step_runs if s.status in ['completed', 'approved'])
        progress_percentage = workflow_run.progress_percentage or 0

        # Add workflow info to enriched proposal (all proposal fields already there!)
        enriched_proposal.update({
            # Workflow identification
            "workflow_run_id": str(workflow_run.id),
            "run_number": workflow_run.run_number,
            "workflow_status": workflow_run.status,
            "workflow_started_at": workflow_run.started_at.isoformat() if workflow_run.started_at else None,
            
            # Workflow progress
            "progress_percentage": progress_percentage,
            "total_steps": total_steps,
            "completed_steps": completed_steps,
            "current_step": workflow_run.current_step,
            "current_step_name": self._get_current_step_name(step_runs, workflow_run.current_step)
        })

        return enriched_proposal
    
    def _get_current_step_name(self, step_runs: List['StepRun'], current_step_id: str) -> Optional[str]:
        """Get human-readable name of current step."""
        for step in step_runs:
            if step.step_id == current_step_id:
                return step.step_name
        return None

    async def _get_my_role_in_workflow(
        self,
        workflow_run: 'WorkflowRun',
        user_id: UUID
    ) -> Dict[str, Any]:
        """Determine user's role in this workflow."""

        # Get step runs for this workflow
        step_runs = await self.step_run_repo.find_by_workflow_run_id(workflow_run.id)

        # Find my step (where I'm the actor or assignee)
        my_step = None
        for step in step_runs:
            # Check if assigned to me
            if step.context and isinstance(step.context, dict):
                assignees = step.context.get('resolved_assignees', [])
                if user_id in assignees or str(user_id) in assignees:
                    my_step = step
                    break

        if my_step:
            return {
                "step_id": my_step.step_id,
                "step_name": my_step.step_name,
                "step_type": my_step.step_type,
                "is_current_approver": (workflow_run.current_step == my_step.step_id),
                "my_sequence": my_step.sequence,
                "business_role": my_step.context.get('business_role') if my_step.context else None
            }

        return {
            "is_current_approver": False
        }

    async def _get_available_actions(
        self,
        workflow_run: 'WorkflowRun',
        user_id: UUID,
        my_role: Dict[str, Any]
    ) -> List[str]:
        """Determine what actions user can take."""

        actions = []

        # Can only act if it's my turn
        if my_role.get('is_current_approver'):
            actions.extend(['approve', 'reject', 'request_info', 'hold'])

            # Delegation might be allowed (check approval matrix config)
            # TODO: Check if delegation is enabled for this step
            # actions.append('delegate')

        return actions

    def _calculate_sla(
        self,
        workflow_run: 'WorkflowRun',
        my_role: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Calculate SLA information."""

        # TODO: Implement SLA calculation
        # For now, return placeholder
        return {
            "has_sla": False,
            "due_at": None,
            "hours_remaining": None,
            "is_overdue": False,
            "urgency_level": "normal"
        }

