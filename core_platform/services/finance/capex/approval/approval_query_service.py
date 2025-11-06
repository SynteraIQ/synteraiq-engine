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
from core_platform.services.workflow.assignment_resolver import AssignmentResolver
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
        self.assignment_resolver = AssignmentResolver(session)

        # Lazy-load proposal service for enrichment
        self._proposal_service = None
        self._workflow_definition_repo = None

    @property
    def proposal_service(self):
        """Lazy-load ProposalService for enrichment."""
        if self._proposal_service is None:
            from core_platform.services.finance.capex.proposal import CapExProposalService
            self._proposal_service = CapExProposalService(self.session)
        return self._proposal_service

    @property
    def workflow_definition_repo(self):
        """Lazy-load WorkflowDefinitionRepository for step config lookup."""
        if self._workflow_definition_repo is None:
            from core_platform.repositories.workflow import WorkflowDefinitionRepository
            self._workflow_definition_repo = WorkflowDefinitionRepository(self.session)
        return self._workflow_definition_repo

    async def list_approvals_for_user(
        self,
        user_id: Optional[UUID],
        account_id: UUID,
        workspace_id: Optional[UUID],
        status: Optional[str] = None,
        category: Optional[str] = None,
        search_term: Optional[str] = None,
        limit: int = 20,
        offset: int = 0
    ) -> ServiceResult[Dict[str, Any]]:
        """
        List approvals for a user with proposal summary and workflow progress.

        Orchestrates:
        1. Fetch workflow runs (assigned to this user or all if user_id is None)
        2. Batch fetch proposals
        3. Batch fetch step runs for progress
        4. Combine into enriched response

        Args:
            user_id: User to get approvals for (None = all approvals)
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

            # 1. Get ALL workflow runs (we'll filter by user assignment in-memory)
            # Note: We get more items initially to account for filtering
            fetch_limit = limit * 3 if user_id else limit  # Fetch more when filtering

            workflow_runs, total = await self.workflow_run_repo.search_workflow_runs(
                account_id=account_id,
                workspace_id=workspace_id,
                entity_type='capex_proposal',
                status=status,
                search_term=search_term,
                limit=fetch_limit,
                offset=offset
            )

            logger.info(f"Found {len(workflow_runs)} workflow runs (before user filtering)")

            # 2. Filter by user assignment using dynamic resolution
            if user_id:
                logger.info(f"Filtering workflows for user_id={user_id}")
                filtered_runs = []

                # Build a cache of workflow definitions to avoid repeated DB queries
                workflow_defs_cache = {}

                for workflow_run in workflow_runs:
                    # Get pending steps for this workflow
                    steps = await self.step_run_repo.find_by_workflow_run_id(workflow_run.id)
                    pending_steps = [s for s in steps if s.status == 'pending']
                    logger.debug(f"Workflow {workflow_run.id}: found {len(pending_steps)} pending steps")

                    # Get workflow definition (with caching)
                    if workflow_run.workflow_definition_id not in workflow_defs_cache:
                        workflow_def = await self.workflow_definition_repo.get_by_id(workflow_run.workflow_definition_id)
                        workflow_defs_cache[workflow_run.workflow_definition_id] = workflow_def
                    else:
                        workflow_def = workflow_defs_cache[workflow_run.workflow_definition_id]

                    if not workflow_def:
                        logger.warning(f"Workflow definition {workflow_run.workflow_definition_id} not found")
                        continue

                    # Check if user is assigned to any pending step
                    for step in pending_steps:
                        # Use AssignmentResolver to check user assignment
                        # This properly handles all assignment types: USER, ROLE, BUSINESS_ROLE, DYNAMIC

                        # Get step configuration from workflow definition
                        step_config = None
                        if workflow_def.definition and isinstance(workflow_def.definition, dict):
                            steps_config = workflow_def.definition.get('steps', [])
                            for step_def in steps_config:
                                if step_def.get('step_id') == step.step_id:
                                    step_config = step_def
                                    break

                        if not step_config:
                            logger.warning(
                                f"Step config not found for step_id={step.step_id} "
                                f"in workflow definition {workflow_def.id}"
                            )
                            continue

                        assignment_type = step_config.get('assigned_to_type')
                        logger.debug(
                            f"Step {step.step_name} (id={step.id}): "
                            f"type={assignment_type}, "
                            f"checking user={user_id}"
                        )

                        # Log business role details if applicable
                        if assignment_type == 'business_role':
                            business_role = step_config.get('assigned_to_business_role')
                            logger.info(
                                f"🔍 Checking business role membership: "
                                f"user={user_id}, role={business_role}, "
                                f"step='{step.step_name}'"
                            )

                        # Use the AssignmentResolver to properly check business role membership
                        is_assigned = await self.assignment_resolver.is_user_assigned(
                            user_id=user_id,
                            step_config=step_config,
                            context=step.context,
                            account_id=account_id
                        )

                        if is_assigned:
                            logger.info(
                                f"✅ User {user_id} IS assigned to step '{step.step_name}' "
                                f"in workflow {workflow_run.id} "
                                f"(type: {assignment_type})"
                            )
                            filtered_runs.append(workflow_run)
                            break  # User is assigned, include this workflow
                        else:
                            logger.debug(
                                f"❌ User {user_id} NOT assigned to step '{step.step_name}'"
                            )

                workflow_runs = filtered_runs[:limit]  # Apply limit after filtering
                total = len(filtered_runs)
                logger.info(f"Filtered to {len(workflow_runs)} workflows assigned to user")

            logger.info(f"Returning {len(workflow_runs)} workflow runs")

            # 2. Get proposal IDs from workflow runs
            proposal_ids = [wr.entity_id for wr in workflow_runs]
            logger.info(f"Need to fetch {len(proposal_ids)} proposals: {[str(pid) for pid in proposal_ids]}")

            # 3. Fetch each proposal individually by ID (ensures we get the correct proposals)
            from api_gateway.mappers.finance.capex.proposal import CapExProposalMapper
            proposals_map = {}

            for proposal_id in proposal_ids:
                try:
                    logger.debug(f"Fetching proposal {proposal_id}...")
                    proposal_result = await self.proposal_service.get_proposal_with_result(
                        proposal_id=proposal_id,
                        workspace_id=workspace_id
                    )

                    if proposal_result.success:
                        proposal_data = proposal_result.data
                        logger.debug(f"Proposal {proposal_id} type: {type(proposal_data).__name__}")

                        # Helper to convert entity to dict without validation
                        def entity_to_dict(obj):
                            """Convert SQLAlchemy entity to dict, handling None values."""
                            if isinstance(obj, dict):
                                return obj

                            result = {}
                            # Get all table columns
                            for col in obj.__table__.columns:
                                value = getattr(obj, col.name, None)
                                if value is not None:
                                    if hasattr(value, 'isoformat'):
                                        value = value.isoformat()
                                    elif isinstance(value, UUID):
                                        value = str(value)
                                result[col.name] = value

                            # Also include computed properties that might be loaded
                            for attr_name in ['creator_display_name', 'department_name',
                                            'workspace_name', 'current_approver_name',
                                            'workflow_status', 'approval_level']:
                                if hasattr(obj, attr_name):
                                    value = getattr(obj, attr_name, None)
                                    if value is not None:
                                        result[attr_name] = value

                            return result

                        # Convert to dict and flatten if needed
                        if isinstance(proposal_data, dict):
                            # Check if dict has nested 'proposal' key (enriched format)
                            if 'proposal' in proposal_data:
                                logger.debug(f"Dict has 'proposal' key, flattening structure")
                                nested_proposal = proposal_data['proposal']

                                # If nested proposal is an entity, convert it
                                if not isinstance(nested_proposal, dict):
                                    proposal_dict = entity_to_dict(nested_proposal)
                                else:
                                    proposal_dict = nested_proposal

                                # Merge any top-level enriched fields (like creator_name, department_name)
                                for key, value in proposal_data.items():
                                    if key != 'proposal' and key not in proposal_dict:
                                        proposal_dict[key] = value
                            else:
                                # Direct dict, use as-is
                                proposal_dict = proposal_data
                            logger.debug(f"Using dict format")
                        else:
                            # It's an entity object
                            logger.debug(f"Converting entity to dict")
                            proposal_dict = entity_to_dict(proposal_data)

                        proposals_map[str(proposal_id)] = proposal_dict
                        proposal_name = proposal_dict.get('name', 'Unknown')
                        logger.info(f"✅ Successfully fetched proposal {proposal_id} ({proposal_name})")
                    else:
                        logger.warning(f"❌ Failed to fetch proposal {proposal_id}: {proposal_result.message}")
                except Exception as e:
                    logger.error(f"❌ Error fetching proposal {proposal_id}: {e}", exc_info=True)
                    continue

            logger.info(f"Successfully fetched {len(proposals_map)} out of {len(proposal_ids)} proposals")

            # 4. Batch fetch step runs for workflow progress
            workflow_run_ids = [wr.id for wr in workflow_runs]
            all_step_runs = await self.step_run_repo.find_by_workflow_run_ids(workflow_run_ids)
            step_runs_map = {}
            for step in all_step_runs:
                if step.workflow_run_id not in step_runs_map:
                    step_runs_map[step.workflow_run_id] = []
                step_runs_map[step.workflow_run_id].append(step)

            # Log step ordering for debugging
            if step_runs_map:
                sample_wf_id = list(step_runs_map.keys())[0]
                sample_steps = step_runs_map[sample_wf_id]
                logger.info(f"Step ordering for workflow {sample_wf_id}:")
                for step in sample_steps:
                    logger.info(f"  Seq {step.sequence}: {step.step_name} ({step.status})")

            # 5. Build STRUCTURED approval items (clear separation!)
            enriched_approvals = []
            for workflow_run in workflow_runs:
                proposal_data = proposals_map.get(str(workflow_run.entity_id))
                step_runs = step_runs_map.get(workflow_run.id, [])

                if not proposal_data:
                    logger.warning(f"Proposal {workflow_run.entity_id} not found in proposals_map")
                    continue

                # Build structured approval item with user permissions
                approval_item = await self._build_structured_approval_item(
                    proposal=proposal_data,  # Already enriched!
                    workflow_run=workflow_run,
                    step_runs=step_runs,
                    user_id=user_id,
                    account_id=account_id
                )

                enriched_approvals.append(approval_item)

            logger.info(f"Enriched {len(enriched_approvals)} approvals")

            # Log a sample approval item to debug frontend issues
            if enriched_approvals:
                sample = enriched_approvals[0]
                logger.info(f"Sample approval item keys: {list(sample.keys())}")
                if 'proposal' in sample:
                    logger.info(f"Sample proposal keys: {list(sample['proposal'].keys())[:10]}")
                    logger.info(f"Sample proposal.status: {sample['proposal'].get('status')}")
                    logger.info(f"Sample proposal.category: {sample['proposal'].get('category')}")
                    logger.info(f"Sample proposal.priority: {sample['proposal'].get('priority')}")
                if 'workflow' in sample:
                    logger.info(f"Sample workflow keys: {list(sample['workflow'].keys())}")
                    logger.info(f"Sample workflow.status: {sample['workflow'].get('status')}")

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

    async def _build_structured_approval_item(
        self,
        proposal: Dict[str, Any],
        workflow_run: 'WorkflowRun',
        step_runs: List['StepRun'],
        user_id: Optional[UUID] = None,
        account_id: Optional[UUID] = None
    ) -> Dict[str, Any]:
        """
        Build STRUCTURED approval item with clear domain separation.

        Structure:
        {
            "proposal": { ...all enriched proposal data... },
            "workflow": { ...workflow progress and timeline... }
        }

        This makes it very clear what data belongs to which domain!
        """
        # Calculate workflow progress
        total_steps = len(step_runs)
        completed_steps = sum(1 for s in step_runs if s.status in ['completed', 'approved'])
        progress_percentage = workflow_run.progress_percentage or 0

        # Find current step name
        current_step_name = None
        for step in step_runs:
            if step.step_id == workflow_run.current_step:
                current_step_name = step.step_name
                break

        # If no current step, use first pending
        if not current_step_name:
            for step in step_runs:
                if step.status == 'pending':
                    current_step_name = step.step_name
                    break

        return {
            # ✅ Proposal domain - ALL enriched proposal data (50+ fields!)
            "proposal": proposal,

            # ✅ Workflow domain - Progress and identification (no steps - use workflow API for that)
            "workflow": {
                "workflow_run_id": str(workflow_run.id),
                "run_number": workflow_run.run_number,
                "status": workflow_run.status,
                "started_at": workflow_run.started_at.isoformat() if workflow_run.started_at else None,
                "progress_percentage": progress_percentage,
                "total_steps": total_steps,
                "completed_steps": completed_steps,
                "current_step_id": workflow_run.current_step,
                "current_step_name": current_step_name
            }
        }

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
                assignees = step.context.get('assigned_to', [])
                assignees_strs = [str(uid) for uid in assignees]
                if str(user_id) in assignees_strs:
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

