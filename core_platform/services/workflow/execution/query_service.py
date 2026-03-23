"""
Workflow Query Service

Service for querying workflow runs and step runs.
Provides real workflow data for approval integration.
"""

from typing import Optional, List, Dict, Any
from uuid import UUID
from datetime import datetime
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.workflow import WorkflowRun, StepRun
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.services.base_service import BaseService
from core_platform.utils.transaction import transactional
from core_platform.exceptions.business import ValidationException, BusinessException
from core_platform.utils.logging import get_logger, log_timing
from core_platform.services.workflow.execution.step_query_service import StepRunQueryService
from api_gateway.mappers.workflow import WorkflowRunMapper, StepRunMapper


# Configuration constants
VALID_DECISIONS = ['approved', 'rejected']
DEFAULT_REQUIRED_APPROVERS = 1
MAX_PENDING_STEPS_QUERY = 100
STEP_QUERY_TIMEOUT_SECONDS = 30

logger = get_logger(__name__)


class WorkflowQueryService(BaseService):
    """
    Service for querying workflow execution data.

    Provides methods to:
    - Get workflow runs by target entity
    - Get current step waiting for approval
    - Get step run details
    - Update step decisions
    """

    def __init__(self, session: AsyncSession):
        super().__init__(session)
        # Initialize repositories for proper architecture
        from core_platform.repositories.workflow.run import WorkflowRunRepository
        from core_platform.repositories.workflow.step_run import StepRunRepository
        self._run_repo = WorkflowRunRepository(session)
        self._step_repo = StepRunRepository(session)

    def get_service_name(self) -> str:
        """Required by BaseService"""
        return "WorkflowQueryService"

    async def get_workflow_run(
        self,
        workflow_run_id: UUID,
        account_id: UUID
    ) -> ServiceResult[Optional[WorkflowRun]]:
        """
        Get workflow run by ID.

        Args:
            workflow_run_id: Workflow run ID
            account_id: Account ID for security

        Returns:
            ServiceResult containing WorkflowRun if found
        """
        try:
            workflow_run = await self._run_repo.get_by_id(workflow_run_id)

            # Validate account_id for security
            if workflow_run and workflow_run.account_id != account_id:
                workflow_run = None

            return ServiceResult.success_result(
                message=f"Found workflow run" if workflow_run else "Workflow run not found",
                data=workflow_run,
                metadata={
                    "workflow_run_id": str(workflow_run_id),
                    "found": workflow_run is not None
                }
            )
        except Exception as e:
            logger.error(f"Failed to get workflow run: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to retrieve workflow run",
                errors=[f"System error: {str(e)}"],
                metadata={"workflow_run_id": str(workflow_run_id)}
            )

    async def get_step_run(
        self,
        step_run_id: UUID,
        account_id: UUID
    ) -> ServiceResult[Optional[StepRun]]:
        """
        Get step run by ID.

        Args:
            step_run_id: Step run ID
            account_id: Account ID for security

        Returns:
            ServiceResult containing StepRun if found
        """
        try:
            step_run = await self._step_repo.get_by_id_with_workflow(step_run_id)

            # Validate account_id for security
            if step_run and step_run.account_id != account_id:
                step_run = None

            return ServiceResult.success_result(
                message="Found step run" if step_run else "Step run not found",
                data=step_run,
                metadata={
                    "step_run_id": str(step_run_id),
                    "found": step_run is not None
                }
            )
        except Exception as e:
            logger.error(f"Failed to get step run: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to retrieve step run",
                errors=[f"System error: {str(e)}"],
                metadata={"step_run_id": str(step_run_id)}
            )

    async def get_workflow_steps_display(
        self,
        workflow_run_id: UUID,
        account_id: UUID
    ) -> ServiceResult[List[Dict[str, Any]]]:
        """
        Get workflow steps formatted for display.

        Args:
            workflow_run_id: Workflow run ID
            account_id: Account ID for security

        Returns:
            ServiceResult containing List of step display data
        """
        try:
            workflow_run_result = await self.get_workflow_run(workflow_run_id, account_id)
            if not workflow_run_result.success or not workflow_run_result.data:
                return ServiceResult.success_result(
                    message="No workflow run found",
                    data=[],
                    metadata={"workflow_run_id": str(workflow_run_id)}
                )

            step_runs_result = await self.get_step_runs_for_workflow(workflow_run_id, account_id)
            if not step_runs_result.success:
                return step_runs_result

            step_runs = step_runs_result.data

            steps_display = []
            for idx, step_run in enumerate(step_runs, 1):
                # Map step run to display format
                step_display = {
                    'step_number': idx,
                    'step_id': str(step_run.id),
                    'name': step_run.step_name,
                    'type': step_run.step_type,
                    'status': step_run.status,
                    'started_at': step_run.started_at.isoformat() if step_run.started_at else None,
                    'completed_at': step_run.completed_at.isoformat() if step_run.completed_at else None
                }

                # Add approval-specific fields
                if step_run.step_type == 'approval':
                    step_display['approval_level'] = f"Level {idx}"
                    step_display['required_approvers'] = DEFAULT_REQUIRED_APPROVERS

                    # ✅ Use helper methods
                    assigned_to = step_run.get_resolved_users()
                    if assigned_to:
                        step_display['approvers'] = [
                            {'id': approver, 'name': f"Approver {approver}"}
                            for approver in assigned_to
                        ]

                    # Get assignment info for display
                    try:
                        assignment_info = step_run.get_assignment_info()
                        step_display['assignment'] = assignment_info
                    except Exception:
                        pass

                    # Add decisions if any
                    decisions = step_run.context.get('decisions', []) if step_run.context else []
                    if decisions:
                        step_display['decisions'] = decisions

                steps_display.append(step_display)

            return ServiceResult.success_result(
                message=f"Retrieved {len(steps_display)} workflow steps",
                data=steps_display,
                metadata={
                    "workflow_run_id": str(workflow_run_id),
                    "step_count": len(steps_display)
                }
            )

        except Exception as e:
            logger.error(f"Failed to get workflow steps display: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to retrieve workflow steps display",
                errors=[f"System error: {str(e)}"],
                metadata={"workflow_run_id": str(workflow_run_id)}
            )

    # Read-only operations don't need transactions
    async def get_pending_approval_steps(
        self,
        account_id: UUID,
        user_id: Optional[UUID] = None
    ) -> ServiceResult[List[StepRun]]:
        """
        Get all pending approval steps.

        Args:
            account_id: Account ID
            user_id: Optional user filter

        Returns:
            ServiceResult containing List of pending approval StepRuns
        """
        try:
            # Use repository (proper architecture!)
            step_runs = await self._step_repo.find_approval_steps(
                account_id=account_id,
                limit=MAX_PENDING_STEPS_QUERY,
                offset=0
            )

            # Awaiting approver action: pending (not yet active), running, waiting (signal), on_hold
            step_runs = [
                step for step in step_runs
                if step.status in ('pending', 'running', 'waiting', 'on_hold')
            ]

            # Filter by assigned user if provided
            if user_id:
                filtered_steps = []
                for step_run in step_runs:
                    # ✅ Use helper method
                    if step_run.is_assigned_to_user(user_id):
                        filtered_steps.append(step_run)
                step_runs = filtered_steps

            return ServiceResult.success_result(
                message=f"Found {len(step_runs)} pending approval steps",
                data=step_runs,
                metadata={
                    "account_id": str(account_id),
                    "user_id": str(user_id) if user_id else None,
                    "count": len(step_runs)
                }
            )

        except Exception as e:
            logger.error(f"Failed to get pending approval steps: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to retrieve pending approval steps",
                errors=[f"System error: {str(e)}"],
                metadata={"account_id": str(account_id)}
            )

    async def list_workflow_runs(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        # Filters
        status: Optional[str] = None,
        definition_id: Optional[UUID] = None,
        target_entity_id: Optional[UUID] = None,
        entity_type: Optional[str] = None,
        domain: Optional[str] = None,
        # Search
        search_term: Optional[str] = None,
        # Date range
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        # Sorting
        sort_by: str = "started_at",
        sort_order: str = "desc",
        # Pagination
        limit: int = 20,
        offset: int = 0
    ) -> ServiceResult:
        """
        List/Search workflow runs with filtering, search, and pagination.

        Single method for both listing and searching workflow runs.

        Args:
            account_id: Account ID
            workspace_id: Optional workspace ID for scoping
            status: Optional status filter
            definition_id: Optional definition ID filter
            target_entity_id: Optional target entity ID filter
            entity_type: Optional entity type filter
            domain: Optional domain filter (not yet implemented in repository)
            search_term: Text search term
            date_from: Start date filter
            date_to: End date filter
            sort_by: Sort field
            sort_order: Sort order (asc/desc)
            limit: Number of results to return
            offset: Offset for pagination

        Returns:
            ServiceResult with data containing items and total count
        """
        try:
            logger.info(
                f"Listing workflow runs for account {account_id}, "
                f"filters: status={status}, entity_type={entity_type}, "
                f"search_term={search_term}"
            )

            # Use repository's search method
            runs, total = await self._run_repo.search_workflow_runs(
                account_id=account_id,
                workspace_id=workspace_id,
                entity_type=entity_type,
                entity_id=target_entity_id,
                status=status,
                search_term=search_term,
                date_from=date_from,
                date_to=date_to,
                sort_by=sort_by,
                sort_order=sort_order,
                limit=limit,
                offset=offset
            )

            logger.info(f"Found {total} workflow runs, returning {len(runs)} items")

            return ServiceResult.success_result(
                message=f"Found {total} workflow runs",
                data={
                    "items": runs,
                    "total": total,
                    "limit": limit,
                    "offset": offset
                },
                metadata={
                    "account_id": str(account_id),
                    "filters_applied": {
                        "status": status,
                        "entity_type": entity_type,
                        "search_term": search_term is not None
                    }
                }
            )

        except Exception as e:
            logger.error(f"Failed to list workflow runs: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to list workflow runs",
                errors=[f"System error: {str(e)}"],
                metadata={"account_id": str(account_id)}
            )

    async def filter_workflow_runs_by_user_assignment(
        self,
        workflow_run_ids: List[UUID],
        user_id: UUID,
        account_id: UUID
    ) -> ServiceResult[List[UUID]]:
        """
        Filter workflow runs to only those where user is assigned to any approval step.

        Checks ApprovalStepConfig in step context to see if user matches assignment:
        - USER assignment: Direct user_id match
        - ROLE assignment: User has the required role
        - BUSINESS_ROLE assignment: User has the required business_role

        Args:
            workflow_run_ids: List of workflow run IDs to filter
            user_id: User ID to check assignments for
            account_id: Account ID for RBAC

        Returns:
            ServiceResult with list of workflow_run_ids where user is assigned
        """
        try:
            if not workflow_run_ids:
                return ServiceResult.success_result(
                    message="No workflows to filter",
                    data=[]
                )

            logger.info(f"Filtering {len(workflow_run_ids)} workflows for user {user_id}")

            # 1. Batch fetch all step runs for these workflows
            step_runs = await self._step_repo.find_by_workflow_run_ids(workflow_run_ids)
            logger.info(f"Found {len(step_runs)} total steps across workflows")

            # 2. Get user's roles and business_roles from RBAC
            from core_platform.repositories.core.user_role import UserRoleRepository
            from core_platform.repositories.playbook.role_map import RoleMapRepository

            user_role_repo = UserRoleRepository(self.session)
            role_map_repo = RoleMapRepository(self.session)

            user_roles = await user_role_repo.get_user_roles(user_id, account_id)
            user_role_names = {ur.name for ur in user_roles}

            # Get business roles (UUIDs only - clean matching by ID)
            role_maps = await role_map_repo.find_by_user(user_id, account_id)
            user_business_role_ids = set()
            for rm in role_maps:
                if rm.business_role:
                    user_business_role_ids.add(rm.business_role.id)

            logger.info(
                f"User has roles: {user_role_names}, business_role_ids: {len(user_business_role_ids)}"
            )

            # 3. Check each step's assignment
            matching_workflow_ids = set()

            for step_run in step_runs:
                if step_run.step_type != 'approval':
                    continue

                try:
                    step_config = step_run.get_config()
                except Exception as e:
                    # Log validation errors at ERROR level (not DEBUG) to make them visible
                    logger.error(
                        f"CRITICAL: Could not parse config for step {step_run.id} ({step_run.step_name}): {e}",
                        exc_info=True,
                        extra={
                            "step_id": str(step_run.id),
                            "step_name": step_run.step_name,
                            "step_type": step_run.step_type,
                            "workflow_run_id": str(step_run.workflow_run_id),
                            "error_type": type(e).__name__
                        }
                    )
                    # Continue processing - skip invalid steps but log the error
                    # This prevents breaking the entire API call while still surfacing the issue
                    continue

                if not step_config:
                    logger.debug(f"Step {step_run.id} has no config")
                    continue

                assignment = step_config.assignment
                if not assignment:
                    logger.debug(f"Step {step_run.id} has no assignment")
                    continue

                is_assigned = False

                if assignment.type == 'user':
                    # UserAssignment has 'users' (list), not 'user_id'
                    if str(user_id) in [str(uid) for uid in assignment.users]:
                        is_assigned = True
                        logger.debug(
                            f"✓ USER match: step '{step_run.step_name}' "
                            f"assigned to user {user_id}"
                        )

                elif assignment.type == 'role':
                    if assignment.role_name in user_role_names:
                        is_assigned = True
                        logger.debug(
                            f"✓ ROLE match: step '{step_run.step_name}' "
                            f"requires '{assignment.role_name}', user has it"
                        )
                    else:
                        logger.debug(
                            f"✗ ROLE no match: step requires '{assignment.role_name}', "
                            f"user has {user_role_names}"
                        )

                elif assignment.type == 'business_role':
                    # Match by role_id (UUID) only - clean matching
                    role_id = assignment.role_id
                    role_code = assignment.role_code

                    if not role_id:
                        logger.warning(
                            f"Step '{step_run.step_name}' has business_role assignment without role_id. "
                            f"role_code='{role_code}'. Step cannot be matched - skipping."
                        )
                        continue

                    try:
                        from uuid import UUID
                        role_uuid = UUID(role_id) if isinstance(role_id, str) else role_id
                        is_assigned = role_uuid in user_business_role_ids

                        if is_assigned:
                            logger.debug(
                                f"✓ BUSINESS_ROLE match: step '{step_run.step_name}' "
                                f"requires role_id={role_uuid} (code: {role_code}), user has it"
                            )
                        else:
                            logger.debug(
                                f"✗ BUSINESS_ROLE no match: step '{step_run.step_name}' requires role_id={role_uuid} "
                                f"(code: {role_code}), user has {len(user_business_role_ids)} business role(s)"
                            )
                    except (ValueError, TypeError) as e:
                        logger.warning(
                            f"Step '{step_run.step_name}' has invalid role_id format: {role_id}. "
                            f"Error: {e}. Step cannot be matched - skipping."
                        )
                        continue

                if is_assigned:
                    matching_workflow_ids.add(step_run.workflow_run_id)
                    logger.info(
                        f"→ Workflow {step_run.workflow_run_id} matched for user"
                    )

            filtered_ids = list(matching_workflow_ids)
            logger.info(f"Filtered to {len(filtered_ids)} workflows where user is assigned")

            return ServiceResult.success_result(
                message=f"Filtered to {len(filtered_ids)} workflows",
                data=filtered_ids,
                metadata={
                    "total_workflows": len(workflow_run_ids),
                    "filtered_workflows": len(filtered_ids),
                    "user_id": str(user_id)
                }
            )

        except Exception as e:
            logger.error(f"Failed to filter workflows by user assignment: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to filter workflows",
                errors=[f"System error: {str(e)}"],
                metadata={"user_id": str(user_id)}
            )

    async def get_workflow_detail(
        self,
        run_id: UUID,
        account_id: UUID,
        current_user_id: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get workflow run detail with enriched data (users, workspace, departments).

        This method returns structured data. API layer should handle presentation mapping.

        Args:
            run_id: The workflow run ID
            account_id: Account ID for tenant isolation
            current_user_id: Current user ID for permissions (optional)

        Returns:
            ServiceResult containing flattened workflow detail with:
            - All workflow_run fields at top level
            - steps: List of step runs
            - users_map: Map of user IDs to user info
        """
        try:
            from core_platform.repositories.core.user import UserRepository

            logger.info(f"Getting workflow detail for run {run_id}")

            # Get the workflow run with steps
            run_result = await self.get_workflow_run(run_id, account_id)
            if not run_result.success:
                return run_result

            workflow_run = run_result.data

            # Get all steps for the workflow
            step_service = StepRunQueryService(self.session)
            steps = await step_service.get_steps_for_run(run_id)

            # Collect all user IDs we need to resolve
            user_ids = set()

            # Add started_by user
            if workflow_run.started_by:
                user_ids.add(workflow_run.started_by)

            # Add users from steps
            for step in steps:
                if hasattr(step, 'actor_id') and step.actor_id:
                    user_ids.add(step.actor_id)

                # Check context for assigned users
                if hasattr(step, 'context') and step.context:
                    assigned_to_list = step.context.get('assigned_to', [])
                    if isinstance(assigned_to_list, list):
                        for user_id in assigned_to_list:
                            if isinstance(user_id, (str, UUID)):
                                try:
                                    user_ids.add(UUID(str(user_id)))
                                except:
                                    pass

            # Batch fetch all users via repository (proper architecture!)
            users_map = {}
            if user_ids:
                user_repo = UserRepository(self.session)
                users = await user_repo.get_by_ids(list(user_ids))

                for user in users:
                    users_map[str(user.id)] = {
                        'id': str(user.id),
                        'name': f"{user.first_name or ''} {user.last_name or ''}".strip() or "Unknown",
                        'email': user.email
                    }

            # ✅ Use centralized WorkflowPermissionResolver for consistent permission checks
            # When workflow has already terminated, no step actions are allowed — zero out permissions
            from core_platform.services.workflow.utils import WorkflowPermissionResolver

            step_permissions = {}
            if current_user_id:
                if workflow_run.is_complete:
                    terminated_reason = "Workflow has already terminated"
                    for step in steps:
                        step_permissions[str(step.id)] = {
                            'can_approve': False,
                            'can_reject': False,
                            'can_delegate': False,
                            'can_comment': True,
                            'approve_reason': terminated_reason,
                            'reject_reason': terminated_reason
                        }
                else:
                    resolver = WorkflowPermissionResolver(self.session)

                    for step in steps:
                        can_approve, approve_reason = await resolver.can_user_act_on_step(
                            user_id=current_user_id,
                            step_run=step,
                            action="approve"
                        )
                        can_reject, reject_reason = await resolver.can_user_act_on_step(
                            user_id=current_user_id,
                            step_run=step,
                            action="reject"
                        )

                        step_permissions[str(step.id)] = {
                            'can_approve': can_approve,
                            'can_reject': can_reject,
                            'can_delegate': False,  # TODO: Add delegation check to resolver
                            'can_comment': True,  # Everyone can comment
                            'approve_reason': approve_reason,
                            'reject_reason': reject_reason
                        }

            # Get account timezone for datetime formatting
            account_timezone = None
            try:
                from core_platform.repositories.core.account import AccountRepository
                account_repo = AccountRepository(self.session)
                account = await account_repo.get_by_id(account_id)  # Use account_id parameter
                if account and account.timezone:
                    account_timezone = account.timezone
                    logger.debug(f"Using account timezone: {account_timezone}")
            except Exception as e:
                logger.warning(f"Failed to load account timezone: {e}")

            # Convert entities to dicts for serialization using mappers
            workflow_run_dict = WorkflowRunMapper.to_dict(workflow_run)

            # Cache for CrossUtilizationRequest (avoid reloading same request)
            cross_util_cache = {}

            steps_dicts = []
            for step in steps:
                # Get pre-computed permissions for this step
                permissions = step_permissions.get(str(step.id), {
                    'can_approve': False,
                    'can_reject': False,
                    'can_delegate': False,
                    'can_comment': True
                })

                step_dict = StepRunMapper.to_dict(
                    step,
                    users_map=users_map,
                    current_user_id=str(current_user_id) if current_user_id else None,
                    precomputed_permissions=permissions,  # ✅ Pass pre-computed permissions
                    account_timezone=account_timezone  # ✅ Pass account timezone for datetime formatting
                )

                # Enrich cross-util steps with current_selections from CrossUtilizationRequest
                if step_dict.get('context'):
                    step_metadata = step_dict['context'].get('metadata')
                    if step_metadata and isinstance(step_metadata, dict):
                        cross_util_request_id = step_metadata.get('cross_util_request_id')

                        if cross_util_request_id:
                            logger.info(f"📦 Found cross_util_request_id={cross_util_request_id} in step {step.id}")

                            # Load CrossUtilizationRequest (use cache to avoid reloading)
                            if cross_util_request_id not in cross_util_cache:
                                try:
                                    from core_platform.repositories.finance.capex.budget.cross_utilization_request import CrossUtilizationRequestRepository
                                    request_repo = CrossUtilizationRequestRepository(self.session)
                                    cross_util_request = await request_repo.get_by_id(UUID(cross_util_request_id))
                                    cross_util_cache[cross_util_request_id] = cross_util_request
                                    if cross_util_request:
                                        logger.info(f"✅ Loaded CrossUtilizationRequest {cross_util_request_id}")
                                        logger.info(f"   current_selections exists: {cross_util_request.current_selections is not None}")
                                except Exception as e:
                                    logger.warning(f"Failed to load CrossUtilizationRequest {cross_util_request_id}: {e}")
                                    cross_util_cache[cross_util_request_id] = None

                            cross_util_request = cross_util_cache.get(cross_util_request_id)
                            if cross_util_request:
                                # Add current_selections to step metadata
                                current_selections = []
                                if cross_util_request.current_selections:
                                    current_selections = cross_util_request.current_selections.get('selections', [])
                                step_metadata['current_selections'] = current_selections
                                logger.info(f"✅ Added {len(current_selections)} selections to step metadata")

                steps_dicts.append(step_dict)

            return ServiceResult.success_result(
                message="Workflow detail retrieved successfully",
                data={
                    **workflow_run_dict,
                    'steps': steps_dicts,
                    'users_map': users_map,
                    'current_user_id': str(current_user_id) if current_user_id else None
                },
                metadata={
                    "run_id": str(run_id),
                    "status": workflow_run.status,
                    "steps_count": len(steps),
                    "users_count": len(users_map)
                }
            )

        except Exception as e:
            logger.error(f"Failed to get workflow detail: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get workflow detail",
                errors=[f"System error: {str(e)}"],
                metadata={"run_id": str(run_id), "error_type": type(e).__name__}
            )

    async def get_workflow_history(
        self,
        run_id: UUID,
        account_id: UUID,
        include_actor: bool = True
    ) -> ServiceResult[List[Dict[str, Any]]]:
        """
        Get complete audit trail / history for a workflow run.

        Returns chronological timeline of all events (workflow started, steps completed,
        approvals, status changes, etc.).

        Args:
            run_id: Workflow run ID
            account_id: Account ID for tenant isolation
            include_actor: Whether to include actor/user information

        Returns:
            ServiceResult with list of timeline events
        """
        try:
            from core_platform.repositories.workflow.tracking_event import WorkflowTrackingRepository

            logger.info(f"Getting workflow history for run {run_id}")

            # First verify the workflow run exists and belongs to account
            run_result = await self.get_workflow_run(run_id, account_id)
            if not run_result.success:
                return run_result

            # Get timeline from tracking repository
            tracking_repo = WorkflowTrackingRepository(self.session)
            events = await tracking_repo.get_workflow_timeline(
                workflow_run_id=run_id,
                include_actor=include_actor
            )

            # Transform events to API-friendly format
            timeline = []
            for event in events:
                event_data = {
                    'id': str(event.id),
                    'event_type': event.event_type.value if hasattr(event.event_type, 'value') else str(event.event_type),
                    'timestamp': event.timestamp.isoformat() if event.timestamp else None,
                    'actor_type': event.actor_type,
                    'step_id': event.step_id,
                    'step_name': event.step_name,
                    'previous_state': event.previous_state,
                    'new_state': event.new_state,
                    'metadata': event.event_metadata
                }

                # Add actor info if included
                if include_actor and hasattr(event, 'actor') and event.actor:
                    event_data['actor'] = {
                        'id': str(event.actor.id),
                        'name': f"{event.actor.first_name or ''} {event.actor.last_name or ''}".strip() or "Unknown",
                        'email': event.actor.email
                    }
                elif event.actor_id:
                    event_data['actor_id'] = str(event.actor_id)

                timeline.append(event_data)

            logger.info(f"Retrieved {len(timeline)} history events for workflow {run_id}")

            return ServiceResult.success_result(
                message=f"Retrieved {len(timeline)} history events",
                data=timeline,
                metadata={
                    "run_id": str(run_id),
                    "events_count": len(timeline)
                }
            )

        except Exception as e:
            logger.error(f"Failed to get workflow history: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get workflow history",
                errors=[f"System error: {str(e)}"],
                metadata={"run_id": str(run_id), "error_type": type(e).__name__}
            )

    async def get_pending_actions(
        self,
        account_id: UUID,
        user_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
        entity_type: Optional[str] = None,
        limit: int = 50
    ) -> ServiceResult[List[Dict[str, Any]]]:
        """
        Get all pending actions requiring user attention.

        Returns workflows and steps that are waiting for:
        - Approvals
        - Manual completions
        - User decisions

        Args:
            account_id: Account ID for tenant isolation
            user_id: Filter by specific user (if None, gets all pending for account)
            workspace_id: Optional workspace filter
            entity_type: Optional entity type filter (e.g., 'capex_proposal')
            limit: Maximum number of actions to return

        Returns:
            ServiceResult with list of pending actions
        """
        try:
            logger.info(
                f"Getting pending actions for account {account_id}, "
                f"user_id={user_id}, workspace_id={workspace_id}"
            )

            # Use repository to get pending actions (proper architecture!)
            rows = await self._step_repo.find_pending_actions(
                account_id=account_id,
                workspace_id=workspace_id,
                entity_type=entity_type,
                user_id=user_id,
                limit=limit
            )

            # Transform to pending actions
            pending_actions = []
            for step_run, workflow_run in rows:
                # Check if user is assigned (if user_id filter is specified)
                if user_id:
                    # ✅ Use helper method
                    if not step_run.is_assigned_to_user(user_id):
                        continue

                action = {
                    'id': str(step_run.id),
                    'type': 'step_action',
                    'step_id': step_run.step_id,
                    'step_name': step_run.step_name,
                    'step_type': step_run.step_type,
                    'status': step_run.status,
                    'workflow_run_id': str(workflow_run.id),
                    'workflow_run_number': workflow_run.run_number if hasattr(workflow_run, 'run_number') else None,
                    'entity_type': workflow_run.entity_type,
                    'entity_id': str(workflow_run.entity_id),
                    'created_at': step_run.created_at.isoformat() if step_run.created_at else None,
                    'context': step_run.context or {}
                }

                # Add assigned users if available
                # ✅ Use helper method
                action['assigned_to'] = step_run.get_resolved_users()

                # Add workflow context for additional info
                if workflow_run.context:
                    action['workflow_context'] = {
                        'proposal_id': workflow_run.context.get('proposal_id'),
                        'proposal_title': workflow_run.context.get('proposal_title'),
                        'amount': workflow_run.context.get('amount'),
                        'department': workflow_run.context.get('department')
                    }

                pending_actions.append(action)

            logger.info(f"Found {len(pending_actions)} pending actions")

            return ServiceResult.success_result(
                message=f"Found {len(pending_actions)} pending actions",
                data=pending_actions,
                metadata={
                    "account_id": str(account_id),
                    "user_id": str(user_id) if user_id else None,
                    "count": len(pending_actions)
                }
            )

        except Exception as e:
            logger.error(f"Failed to get pending actions: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get pending actions",
                errors=[f"System error: {str(e)}"],
                metadata={"account_id": str(account_id)}
            )
