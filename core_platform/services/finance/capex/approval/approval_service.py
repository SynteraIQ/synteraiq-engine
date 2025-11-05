"""
Approval Service

Business logic for managing workflow approvals.
Follows layered architecture: Service orchestrates repositories.
"""
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID
from datetime import datetime, timezone
from decimal import Decimal
import logging

from sqlalchemy.ext.asyncio import AsyncSession
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.utils.transaction import transactional
from core_platform.services.audit.decorators import audit_event
from core_platform.entities.finance.capex import CapExProposal
from core_platform.entities.workflow import WorkflowRun

from core_platform.services.workflow import (
    WorkflowQueryService,
    WorkflowApprovalService,
    WorkflowOrchestrationService
)
from core_platform.repositories.workflow import WorkflowRunRepository
from ..proposal import CapExProposalService
from core_platform.services.core.user_service import UserService
from core_platform.services.core.department_service import DepartmentService
from core_platform.services.core.workspace_service import WorkspaceService
from core_platform.services.core.permission_service import PermissionService
from core_platform.services.core.user_role_service import UserRoleService

logger = logging.getLogger(__name__)

# Configuration constants
AMOUNT_CONVERSION_FACTOR = 100000  # Convert Lacs to actual amount
CEO_APPROVAL_THRESHOLD = 2000000   # Amount requiring CEO approval (20 Lacs)
DEFAULT_APPROVAL_LIMIT = 50        # Default limit for approval queries
DEFAULT_SLA_HOURS = 72             # Default SLA in hours (3 days)


class ApprovalService:
    """
    Service for managing workflow approvals.

    Handles:
    - Fetching approval requests
    - Processing approval decisions
    - Tracking approval status
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self.logger = logging.getLogger(__name__)
        self.workflow_query = WorkflowQueryService(session)
        self.workflow_approval = WorkflowApprovalService(session)
        self.workflow_orchestration = WorkflowOrchestrationService(session)
        self.workflow_run_repo = WorkflowRunRepository(session)
        self.proposal_service = CapExProposalService(session)
        self.user_service = UserService(session)
        self.department_service = DepartmentService(session)
        self.workspace_service = WorkspaceService(session)
        self.permission_service = PermissionService(session)
        self.user_role_service = UserRoleService(session)


    async def list_approvals(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        # Filters
        status: Optional[str] = None,
        level: Optional[str] = None,
        approver_id: Optional[UUID] = None,
        entity_type: Optional[str] = None,
        entity_id: Optional[UUID] = None,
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
    ) -> ServiceResult[Dict[str, Any]]:
        """
        List/Search approval workflow runs with minimal data.

        Returns basic workflow run data - UI should fetch additional
        details (proposal, user, department) separately as needed.

        Args:
            account_id: Account ID
            workspace_id: Optional workspace filter
            status: Workflow status filter
            level: Approval level filter (unused for now)
            approver_id: Filter by approver (unused for now)
            entity_type: Filter by entity type (e.g., 'capex_proposal')
            entity_id: Filter by specific entity ID
            search_term: Text search in workflow fields
            date_from: Start date filter
            date_to: End date filter
            sort_by: Sort field
            sort_order: Sort order (asc/desc)
            limit: Page size
            offset: Page offset

        Returns:
            ServiceResult with minimal workflow run data
        """
        try:
            logger.info(f"Listing approvals for account={account_id}, workspace={workspace_id}")

            # Delegate to repository for all query building
            workflow_runs, total_count = await self.workflow_run_repo.search_workflow_runs(
                account_id=account_id,
                entity_type=entity_type or 'capex_proposal',
                workspace_id=workspace_id,
                entity_id=entity_id,
                status=status,
                search_term=search_term,
                date_from=date_from,
                date_to=date_to,
                sort_by=sort_by,
                sort_order=sort_order,
                limit=limit,
                offset=offset
            )

            logger.info(f"Found {len(workflow_runs)} workflow runs, total={total_count}")

            return ServiceResult.success_result(
                message=f"Found {len(workflow_runs)} approvals",
                data={
                    'items': workflow_runs,
                    'total': total_count
                }
            )

        except Exception as e:
            logger.error(f"Error listing approvals: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to list approvals",
                errors=[str(e)]
            )

    async def list_user_approvals(
        self,
        user_id: UUID,
        account_id: UUID,
        workspace_id: UUID,
        status: Optional[str] = None,
        category: Optional[str] = None,
        limit: int = 20,
        offset: int = 0
    ) -> ServiceResult[Dict[str, Any]]:
        """
        List approval requests for a specific user in a workspace.

        Returns minimal workflow run data - UI should fetch proposal/user/department
        details separately as needed.

        Args:
            user_id: User UUID
            account_id: Account UUID (from authenticated user)
            workspace_id: Workspace UUID
            status: Optional status filter
            category: Optional category filter
            limit: Maximum results to return
            offset: Number of results to skip

        Returns:
            Dictionary with minimal workflow run data
        """
        try:
            logger.info(f"Listing user approvals for user={user_id}, workspace={workspace_id}")

            # Use the same repository method as list_approvals
            # Filter by entity_type='capex_proposal' for CapEx approvals
            workflow_runs, total_count = await self.workflow_run_repo.search_workflow_runs(
                account_id=account_id,
                workspace_id=workspace_id,
                entity_type='capex_proposal',
                status=status,
                limit=limit,
                offset=offset
            )

            logger.info(f"Found {len(workflow_runs)} workflow runs for user")

            # Enrich with proposal and workflow progress
            enriched_approvals = []

            for workflow_run in workflow_runs:
                enriched = await self._enrich_approval_for_list(workflow_run)
                enriched_approvals.append(enriched)

            logger.info(f"Enriched {len(enriched_approvals)} approvals")

            return ServiceResult.success_result(
                message=f"Retrieved {len(workflow_runs)} approval requests",
                data={
                    "approvals": enriched_approvals,
                    "total_count": total_count,
                    "has_next": offset + limit < total_count,
                    "has_prev": offset > 0
                }
            )

        except Exception as e:
            logger.error(f"Error listing user approvals: {e}")
            return ServiceResult.error_result(
                message="Failed to retrieve approval requests",
                errors=[f"Error listing user approvals: {str(e)}"]
            )


    async def _enrich_approval_for_list(self, workflow_run: 'WorkflowRun') -> Dict[str, Any]:
        """
        Enrich workflow run with proposal and workflow progress for list display.

        Args:
            workflow_run: WorkflowRun entity

        Returns:
            Enriched dict with proposal summary + workflow progress
        """
        from core_platform.repositories.finance.capex import CapExProposalRepository
        from core_platform.repositories.workflow import StepRunRepository

        enriched = {
            "workflow_run_id": str(workflow_run.id),
            "status": workflow_run.status,
            "run_number": workflow_run.run_number,
        }

        # Get proposal details
        if workflow_run.entity_type == 'capex_proposal':
            proposal_repo = CapExProposalRepository(self.session)
            proposal = await proposal_repo.get_by_id(workflow_run.entity_id)

            if proposal:
                enriched.update({
                    "proposal_id": str(proposal.id),
                    "proposal_no": proposal.proposal_no,
                    "proposal_name": proposal.name,
                    "amount": float(proposal.amount),
                    "amount_display": f"₹{proposal.amount} {proposal.currency}",
                    "category": proposal.category,
                    "department_name": proposal.department_name if hasattr(proposal, 'department_name') else None,
                    "submitted_by_name": proposal.submitted_by_name if hasattr(proposal, 'submitted_by_name') else None,
                    "submitted_at": proposal.submitted_at.isoformat() if proposal.submitted_at else None,
                })

        # Get workflow progress
        step_run_repo = StepRunRepository(self.session)
        step_runs = await step_run_repo.find_by_workflow_run_id(workflow_run.id)

        if step_runs:
            total_steps = len(step_runs)
            completed_steps = sum(1 for s in step_runs if s.status in ['completed', 'approved'])

            enriched.update({
                "total_steps": total_steps,
                "completed_steps": completed_steps,
                "progress_percentage": workflow_run.progress_percentage or 0,
                "current_step_name": workflow_run.current_step
            })

        return enriched

    async def get_user_roles_and_permissions(self, user_id: UUID, account_id: UUID) -> Tuple[List[str], List[str]]:
        """
        Get user roles and permissions.

        DEPRECATED: Use rbac_service.get_user_roles_and_permissions directly.
        Kept for backward compatibility.

        Args:
            user_id: User UUID
            account_id: Account UUID

        Returns:
            Tuple of (user_roles, user_permissions)
        """
        # Check if user has approve permission
        return await self.permission_service.check_permission(user_id, "approval.approve", account_id)




    async def reject_workflow_step(
        self,
        workflow_run_id: UUID,
        user_id: UUID,
        reason: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Reject the current pending step in a workflow.

        This method delegates to WorkflowApprovalService for the actual workflow operations.
        ApprovalService handles business logic like permissions and proposal-specific concerns.

        Args:
            workflow_run_id: The workflow run ID
            user_id: User performing the rejection
            reason: Rejection reason
            metadata: Optional metadata

        Returns:
            ServiceResult with step rejection details
        """
        try:
            logger.info(f"ApprovalService: Processing workflow rejection for {workflow_run_id}")

            # Validate user has permission to reject
            # Get the proposal using service (maintains proper abstraction)
            proposal = await self.proposal_service.get_proposal_by_workflow_run_id(workflow_run_id)

            if not proposal:
                return ServiceResult.error_result(
                    message="No proposal found for this workflow",
                    errors=["PROPOSAL_NOT_FOUND"]
                )

            # Check user permissions (same as approve permission for now)
            account_id = proposal.account_id
            has_permission = await self.permission_service.check_permission(
                user_id, "approval.approve", account_id
            )

            if not has_permission:
                logger.warning(f"User {user_id} lacks permission to reject")
                return ServiceResult.error_result(
                    message="User not authorized to reject",
                    errors=["UNAUTHORIZED"]
                )

            # Delegate to WorkflowApprovalService for the actual rejection
            result = await self.workflow_approval.reject_workflow_step(
                workflow_run_id=workflow_run_id,
                user_id=user_id,
                reason=reason or "Rejected"
            )

            if not result.success:
                return result

            # Enrich the response with proposal information
            result.data["proposal_id"] = str(proposal.id)
            result.data["proposal_no"] = proposal.proposal_no
            result.data["proposal_name"] = proposal.name

            return result

        except Exception as e:
            logger.error(f"Error in reject_workflow_step: {e}")
            return ServiceResult.error_result(
                message="Failed to reject workflow step",
                errors=[str(e)]
            )

    async def approve_workflow_step(
        self,
        workflow_run_id: UUID,
        user_id: UUID,
        comment: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Approve the current pending step in a workflow.

        This method delegates to WorkflowApprovalService for the actual workflow operations.
        ApprovalService handles business logic like permissions and proposal-specific concerns.

        Args:
            workflow_run_id: The workflow run ID
            user_id: User performing the approval
            comment: Optional approval comment
            metadata: Optional metadata

        Returns:
            ServiceResult with step approval details
        """
        try:
            logger.info(f"ApprovalService: Processing workflow approval for {workflow_run_id}")

            # Validate user has permission to approve
            # Get the proposal using service (maintains proper abstraction)
            proposal = await self.proposal_service.get_proposal_by_workflow_run_id(workflow_run_id)

            if not proposal:
                logger.error(f"No proposal found with workflow_run_id={workflow_run_id}")
                logger.info("Attempting to find proposal by querying workflow_runs table...")

                # Try alternative approach - query workflow_run to get entity_id
                from core_platform.repositories.workflow import WorkflowRunRepository
                workflow_repo = WorkflowRunRepository(self.session)
                workflow_run = await workflow_repo.get_by_id(workflow_run_id)

                if workflow_run and workflow_run.entity_type == "capex_proposal":
                    logger.info(f"Found workflow_run: entity_id={workflow_run.entity_id}")
                    proposal = await self.proposal_service.get_proposal_by_id(workflow_run.entity_id)

                    if proposal:
                        logger.info(f"Found proposal via workflow_run: {proposal.id}")
                    else:
                        logger.error(f"Proposal {workflow_run.entity_id} not found!")

                if not proposal:
                    return ServiceResult.error_result(
                        message="No proposal found for this workflow",
                        errors=["PROPOSAL_NOT_FOUND"]
                    )

            # Check user permissions
            account_id = proposal.account_id
            has_permission = await self.permission_service.check_permission(
                user_id, "approval.approve", account_id
            )

            if not has_permission:
                logger.warning(f"User {user_id} lacks permission to approve")
                return ServiceResult.error_result(
                    message="User not authorized to approve",
                    errors=["UNAUTHORIZED"]
                )

            # Delegate to WorkflowApprovalService for the actual approval
            result = await self.workflow_approval.approve_workflow_step(
                workflow_run_id=workflow_run_id,
                user_id=user_id,
                comment=comment
            )

            if not result.success:
                return result

            # Enrich the response with proposal information
            result.data["proposal_id"] = str(proposal.id)
            result.data["proposal_no"] = proposal.proposal_no
            result.data["proposal_name"] = proposal.name

            return result

        except Exception as e:
            logger.error(f"Error in approve_workflow_step: {e}")
            return ServiceResult.error_result(
                message="Failed to approve workflow step",
                errors=[str(e)]
            )

    async def approve_proposal(
        self,
        proposal_id: UUID,
        user_id: UUID,
        reason: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """Approve a proposal (high-level wrapper)."""
        try:
            # Convert proposal_id to step_id format for approve_step
            # The approve_step method handles both formats
            step_id = f"STEP-{proposal_id}"

            # Use existing approve_step method
            result = await self.approve_step(
                step_id=step_id,
                user_id=user_id,
                comment=reason or "Approved"
            )

            if result.status != ServiceResultStatus.SUCCESS:
                return result  # Return the error result from approve_step

            # Extract data from the result
            result_data = result.data or {}

            return ServiceResult.success_result(
                message="Proposal approved successfully",
                data={
                    "proposal_id": str(proposal_id),
                    "approved_by": str(user_id),
                    "approved_at": datetime.now().isoformat(),
                    "reason": reason,
                    "next_step": result_data.get("next_step"),
                    "is_complete": result_data.get("workflow_complete", False)
                }
            )

        except Exception as e:
            logger.error(f"Error approving proposal: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to approve proposal",
                errors=[str(e)]
            )



    async def delegate_approval(
        self,
        proposal_id: UUID,
        from_user_id: UUID,
        to_user_id: UUID,
        reason: Optional[str] = None,
        expires_at: Optional[datetime] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """Delegate an approval to another user."""
        try:
            # This is a placeholder implementation
            # In a real system, this would update the workflow to assign approval to new user
            logger.info(f"Delegating approval for proposal {proposal_id} from {from_user_id} to {to_user_id}")

            return ServiceResult.success_result(
                message="Approval delegated successfully",
                data={
                    "proposal_id": str(proposal_id),
                    "delegated_from": str(from_user_id),
                    "delegated_to": str(to_user_id),
                    "delegated_at": datetime.now().isoformat(),
                    "reason": reason,
                    "expires_at": expires_at.isoformat() if expires_at else None,
                    "status": "delegated"
                }
            )

        except Exception as e:
            logger.error(f"Error delegating approval: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to delegate approval",
                errors=[str(e)]
            )

    async def get_approval_history(
        self,
        proposal_id: UUID,
        account_id: UUID
    ) -> ServiceResult[List[Dict[str, Any]]]:
        """
        Get approval history for a proposal.

        Delegates to WorkflowQueryService to get step history.
        """
        try:
            # Get proposal first
            proposal = await self.proposal_service.get_proposal_by_id(proposal_id)

            if not proposal:
                return ServiceResult.error_result(
                    message="Proposal not found",
                    errors=["Proposal does not exist"]
                )

            if not proposal.workflow_run_id:
                return ServiceResult.success_result(
                    message="No workflow history - proposal not yet submitted",
                    data=[]
                )

            # Delegate to WorkflowQueryService for step runs
            steps_result = await self.workflow_query.get_step_runs_for_workflow(
                workflow_run_id=proposal.workflow_run_id,
                account_id=account_id
            )

            if not steps_result.success:
                return ServiceResult.error_result(
                    message="Failed to get workflow history",
                    errors=steps_result.errors
                )

            # Extract step runs from result
            step_runs = steps_result.data if isinstance(steps_result.data, list) else []

            return ServiceResult.success_result(
                message=f"Found {len(step_runs)} approval history entries",
                data=step_runs
            )

        except Exception as e:
            logger.error(f"Error getting approval history: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get approval history",
                errors=[str(e)]
            )

    @audit_event(
        event_type="proposal.held",
        entity_type="proposal",
        extract_entity_id=lambda result: result.data.get("proposal_id") if result.data else None,
        extract_payload=lambda args, kwargs, result: {
            "proposal_no": result.data.get("proposal_no"),
            "proposal_name": result.data.get("proposal_name"),
            "status": result.data.get("status"),
            "held_by": result.data.get("held_by"),
            "reason": kwargs.get("reason")
        } if result.data else {},
        extract_account_id=lambda args, kwargs, result: result.data.get("account_id") if result.data else None,
        extract_actor_id=lambda args, kwargs: kwargs.get("user_id")
    )
    @transactional()
    async def hold_workflow(
        self,
        workflow_run_id: UUID,
        user_id: UUID,
        reason: Optional[str] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Put a workflow on hold (pause it).

        This method delegates to WorkflowOrchestrationService to pause the workflow.
        """
        try:
            logger.info(f"ApprovalService: Pausing workflow {workflow_run_id}")

            # Delegate entirely to WorkflowOrchestrationService
            # It handles validation, permission checks, and state updates
            success = await self.workflow_orchestration.pause_workflow(
                workflow_run_id=workflow_run_id,
                user_id=user_id,
                reason=reason
            )

            if not success:
                return ServiceResult.error_result(
                    message="Failed to pause workflow",
                    errors=["PAUSE_FAILED"]
                )

            return ServiceResult.success_result(
                message="Workflow paused successfully",
                data={
                    "workflow_run_id": str(workflow_run_id),
                    "paused_by": str(user_id),
                    "paused_at": datetime.now().isoformat()
                }
            )

        except Exception as e:
            logger.error(f"Error in hold_workflow: {e}")
            return ServiceResult.error_result(
                message="Failed to hold workflow",
                errors=[str(e)]
            )

    # REMOVED: hold_proposal() - Line 1467 (16 lines) ❌ DELETED

    @audit_event(
        event_type="proposal.released",
        entity_type="proposal",
        extract_entity_id=lambda result: result.data.get("proposal_id") if result.data else None,
        extract_payload=lambda args, kwargs, result: {
            "proposal_no": result.data.get("proposal_no"),
            "proposal_name": result.data.get("proposal_name"),
            "status": result.data.get("status"),
            "released_by": result.data.get("released_by"),
            "reason": kwargs.get("reason")
        } if result.data else {},
        extract_account_id=lambda args, kwargs, result: result.data.get("account_id") if result.data else None,
        extract_actor_id=lambda args, kwargs: kwargs.get("user_id")
    )
    @transactional()
    async def release_workflow(
        self,
        workflow_run_id: UUID,
        user_id: UUID,
        reason: Optional[str] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Release a workflow from hold (resume it).

        This method delegates to WorkflowOrchestrationService to resume the workflow.
        """
        try:
            logger.info(f"ApprovalService: Resuming workflow {workflow_run_id}")

            # Delegate entirely to WorkflowOrchestrationService
            # It handles validation, permission checks, and state updates
            success = await self.workflow_orchestration.resume_workflow(
                workflow_run_id=workflow_run_id,
                user_id=user_id
            )

            if not success:
                return ServiceResult.error_result(
                    message="Failed to resume workflow",
                    errors=["RESUME_FAILED"]
                )

            return ServiceResult.success_result(
                message="Workflow resumed successfully",
                data={
                    "workflow_run_id": str(workflow_run_id),
                    "resumed_by": str(user_id),
                    "resumed_at": datetime.now().isoformat()
                }
            )

        except Exception as e:
            logger.error(f"Error in release_workflow: {e}")
            return ServiceResult.error_result(
                message="Failed to release workflow",
                errors=[str(e)]
            )

