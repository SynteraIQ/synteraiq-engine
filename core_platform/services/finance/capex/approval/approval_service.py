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

from core_platform.services.workflow import WorkflowQueryService, WorkflowExecutionService
from core_platform.services.finance.capex.proposal_service import CapExProposalService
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
        self.workflow_execution = WorkflowExecutionService(session)
        self.proposal_service = CapExProposalService(session)
        self.user_service = UserService(session)
        self.department_service = DepartmentService(session)
        self.workspace_service = WorkspaceService(session)
        self.permission_service = PermissionService(session)
        self.user_role_service = UserRoleService(session)

    # REMOVED: get_approval_requests() method (12 lines)
    # ❌ DEPRECATED - was returning empty list
    # ✅ Use: list_user_approvals() instead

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
        List/Search approval workflow runs with filters.

        Single method for both listing and searching approvals.
        Searches WorkflowRun entities (approval workflows).

        Args:
            account_id: Account ID
            workspace_id: Optional workspace filter
            status: Workflow status filter
            level: Approval level filter
            approver_id: Filter by approver
            entity_type: Filter by entity type (e.g., 'capex_proposal')
            entity_id: Filter by specific entity ID
            search_term: Text search
            date_from: Start date filter
            date_to: End date filter
            sort_by: Sort field
            sort_order: Sort direction
            limit: Page size
            offset: Page offset

        Returns:
            ServiceResult with enriched approval data
        """
        from sqlalchemy import select, and_, or_
        from sqlalchemy.orm import selectinload
        from core_platform.entities.workflow import WorkflowRun
        from core_platform.entities.finance.capex import CapExProposal

        try:
            logger.info(f"Listing approvals for account={account_id}, workspace={workspace_id}")

            # Build query for WorkflowRun entities (approval workflows)
            stmt = select(WorkflowRun).where(
                and_(
                    WorkflowRun.account_id == account_id,
                    WorkflowRun.entity_type == (entity_type or 'capex_proposal')
                )
            )

            # Apply filters
            if workspace_id:
                stmt = stmt.where(WorkflowRun.workspace_id == workspace_id)

            if status:
                stmt = stmt.where(WorkflowRun.status == status)

            if entity_id:
                stmt = stmt.where(WorkflowRun.entity_id == entity_id)

            if date_from:
                stmt = stmt.where(WorkflowRun.started_at >= date_from)

            if date_to:
                stmt = stmt.where(WorkflowRun.started_at <= date_to)

            # Text search
            if search_term:
                stmt = stmt.where(
                    or_(
                        WorkflowRun.current_step.ilike(f"%{search_term}%"),
                        WorkflowRun.status.ilike(f"%{search_term}%")
                    )
                )

            # Count total before pagination
            from sqlalchemy import func
            count_stmt = select(func.count()).select_from(stmt.subquery())
            total_result = await self.session.execute(count_stmt)
            total_count = total_result.scalar()

            # Sorting
            if hasattr(WorkflowRun, sort_by):
                sort_column = getattr(WorkflowRun, sort_by)
                if sort_order.lower() == "asc":
                    stmt = stmt.order_by(sort_column.asc())
                else:
                    stmt = stmt.order_by(sort_column.desc())
            else:
                stmt = stmt.order_by(WorkflowRun.started_at.desc())

            # Pagination
            stmt = stmt.limit(limit).offset(offset)

            # Execute query
            result = await self.session.execute(stmt)
            workflow_runs = result.scalars().all()

            logger.info(f"Found {len(workflow_runs)} workflow runs, total={total_count}")

            # TODO: Add enrichment similar to ApprovalSearchService.transform_result()
            # For now, return workflow runs as-is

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

        Args:
            user_id: User UUID
            account_id: Account UUID (from authenticated user)
            workspace_id: Workspace UUID
            status: Optional status filter
            category: Optional category filter
            limit: Maximum results to return
            offset: Number of results to skip

        Returns:
            Dictionary with approvals list and metadata
        """
        try:
            # Get user roles and permissions using RBAC service
            # Check user permissions
            has_permission = await self.permission_service.check_permission(user_id, "approval.approve", account_id)

            # Get user roles using service (maintains proper abstraction)
            roles_result = await self.user_role_service.get_user_roles(
                user_id=user_id,
                account_id=account_id
            )

            # Extract role slugs from the result
            user_roles = []
            if roles_result and hasattr(roles_result, 'data'):
                roles_data = roles_result.data.get('roles', [])
                user_roles = [role.get('slug') for role in roles_data if role.get('slug')]
            elif isinstance(roles_result, list):
                # If it returns a list of role objects directly
                user_roles = [role.slug if hasattr(role, 'slug') else str(role) for role in roles_result]

            # Convert role slugs to simplified role names for approval logic
            simplified_roles = []
            for role_slug in user_roles:
                if role_slug == 'finance-manager':
                    simplified_roles.append('finance-manager')
                elif role_slug == 'super-admin':
                    simplified_roles.append('super-admin')
                elif role_slug == 'account-admin':
                    simplified_roles.append('admin')
                else:
                    simplified_roles.append(role_slug)

            user_roles = simplified_roles
            user_permissions = ["approval.approve"] if has_permission else []

            # Get proposals using proposal service
            filters = {
                'workspace_id': workspace_id,
                'category': category
            }

            # Use lightweight internal method instead of heavy list_proposals
            if status == "pending":
                # Get proposals that need approval using lightweight method
                all_proposals = await self.proposal_service._get_proposals_for_approval_internal(
                    workspace_id=workspace_id,
                    category=category
                )
            else:
                # Get proposals by specific status using lightweight method
                all_proposals = await self.proposal_service._get_proposals_by_status_internal(
                    workspace_id=workspace_id,
                    statuses=[status] if status else [],  # Empty list instead of None
                    limit=DEFAULT_APPROVAL_LIMIT  # Use configuration constant
                )

            # Filter proposals based on user permissions
            visible_proposals = []
            logger.info(f"Filtering {len(all_proposals)} proposals for user {user_id} with roles: {user_roles}")

            for proposal in all_proposals:
                # all_proposals now contains CapExProposal entities directly (lightweight)

                # Determine current step (simplified logic)
                current_step = "Pending Approval"
                if proposal.status == "approved":
                    current_step = "Completed"
                elif proposal.status == "rejected":
                    current_step = "Rejected"

                logger.info(f"Checking proposal {proposal.id} (status: {proposal.status}, step: {current_step})")

                # Check if user should see this approval
                should_see = await self.should_user_see_approval(
                    proposal, user_roles, user_permissions, current_step, user_id
                )

                logger.info(f"Proposal {proposal.id} visibility: {should_see}")

                if should_see:
                    visible_proposals.append(proposal)  # Now just append the proposal entity directly

            # Apply pagination to visible proposals
            total_count = len(visible_proposals)
            paginated_proposals = visible_proposals[offset:offset + limit]

            # Format response - now working with lightweight proposal entities
            formatted_approvals = []
            for proposal in paginated_proposals:
                # Get basic workflow and user information (lightweight)
                workflow_info = await self._get_workflow_info(proposal)
                user_info = await self._get_user_info(proposal.created_by if hasattr(proposal, 'created_by') else None)

                # Get department information (lightweight)
                department_info = await self._get_department_info(
                    proposal.department_id if hasattr(proposal, 'department_id') else None,
                    proposal.account_id if hasattr(proposal, 'account_id') else account_id
                )

                approval_data = {
                    "id": str(proposal.id),
                    "proposal_name": proposal.name,
                    "requester_name": user_info.get("name"),  # Let it be None if missing
                    "requester_email": user_info.get("email"),  # Let it be None if missing
                    "amount": float(proposal.amount) if proposal.amount else 0.0,
                    "amount_display": f"₹{float(proposal.amount) if proposal.amount else 0.0}L",
                    "status": proposal.status,
                    "status_display": self._get_status_display(proposal.status),
                    "priority": proposal.priority,
                    "priority_display": self._get_priority_display(proposal.priority),
                    "department": department_info.get("name"),  # Let it be None if no department
                    "created_at": proposal.created_at.isoformat() if proposal.created_at else None,
                    "submitted_at": proposal.submitted_at.isoformat() if hasattr(proposal, 'submitted_at') and proposal.submitted_at else None,
                    "description": proposal.description if hasattr(proposal, 'description') else None,
                    "workflow_run_id": str(proposal.workflow_run_id) if proposal.workflow_run_id else None,
                    "current_step": workflow_info.get("current_step", 0),
                    "total_steps": workflow_info.get("total_steps", 0),
                    "current_step_name": workflow_info.get("current_step_name"),
                    "step_run_id": workflow_info.get("step_run_id"),
                    "next_approver": workflow_info.get("next_approver"),
                    "proposal_entity": proposal,  # Pass the entity for mapper to use ProposalMapper
                    "tat_metrics": self._calculate_tat_metrics(proposal)
                }
                formatted_approvals.append(approval_data)

            return ServiceResult.success_result(
                message=f"Retrieved {len(formatted_approvals)} approval requests",
                data={
                    "approvals": formatted_approvals,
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

    @audit_event(
        event_type="approval_step.approved",
        entity_type="approval_step",
        extract_entity_id=lambda result: result.data.get("step_id") if result.data else None,
        extract_payload=lambda args, kwargs, result: {
            "step_id": result.data.get("step_id"),
            "workflow_run_id": result.data.get("workflow_run_id"),
            "proposal_id": result.data.get("proposal_id"),
            "approved_by": str(kwargs.get("user_id")),
            "comment": kwargs.get("comment"),
            "action": "approved"
        } if result.data else {},
        extract_account_id=lambda args, kwargs, result: result.data.get("account_id") if result.data else None,
        extract_actor_id=lambda args, kwargs: kwargs.get("user_id")
    )
    @transactional()
    async def approve_step(
        self,
        step_id: str,
        user_id: UUID,
        comment: Optional[str] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Approve a workflow step.

        Args:
            step_id: Step ID or Step Run ID
            user_id: User approving
            comment: Optional approval comment

        Returns:
            Updated approval information
        """
        try:
            logger.info(f"approve_step called with step_id: {step_id}, user_id: {user_id}")

            # Extract account_id for validation
            account_id = None
            if step_id.startswith("STEP-"):
                proposal_id = UUID(step_id.replace("STEP-", ""))
                proposal = await self.proposal_service.get_proposal_by_id(proposal_id)
                if proposal:
                    account_id = proposal.account_id
            else:
                step_run = await self.workflow_execution.get_step_run_by_id(UUID(step_id))
                if step_run:
                    account_id = step_run.account_id

            # Validate user has permission to approve
            if account_id and not await self._validate_user_can_approve(user_id, step_id, account_id):
                # Log security event for unauthorized approval attempt
                self.logger.warning(
                    "Unauthorized approval attempt blocked",
                    extra={
                        'event_type': 'SECURITY_UNAUTHORIZED_APPROVAL_ATTEMPT',
                        'user_id': str(user_id),
                        'step_id': step_id,
                        'account_id': str(account_id) if account_id else None,
                        'attempted_action': 'approve',
                        'security_event': True,
                        'requires_investigation': True
                    }
                )
                return ServiceResult.error_result(
                    message="User not authorized to approve",
                    errors=["UNAUTHORIZED"]
                )
            # Parse step_id as UUID
            if step_id.startswith("STEP-"):
                # Legacy format, extract proposal ID
                proposal_id = UUID(step_id.replace("STEP-", ""))
                logger.info(f"Extracted proposal_id: {proposal_id}")

                # Get proposal using service (service-to-service call returns entity directly)
                proposal = await self.proposal_service.get_proposal_by_id(proposal_id)
                logger.info(f"Got proposal: {proposal}, type: {type(proposal)}")

                logger.info(f"Checking proposal: id={proposal.id if proposal else 'None'}, workflow_run_id={proposal.workflow_run_id if proposal else 'N/A'}")
                if not proposal or not proposal.workflow_run_id:
                    logger.warning(f"No active workflow: proposal={proposal is not None}, workflow_run_id={proposal.workflow_run_id if proposal else None}")
                    return ServiceResult.error_result(
                        message="No active workflow found",
                        errors=["Proposal has no associated workflow"]
                    )

                # Get current approval step for this specific user (internal call)
                step_run = await self.workflow_query._get_current_approval_step_internal(
                    proposal.workflow_run_id,
                    proposal.account_id,
                    user_id  # Pass user_id to get step assigned to this user
                )

                if not step_run:
                    self.logger.warning(
                        "No pending approval step found for proposal approval",
                        extra={
                            'proposal_id': str(proposal.id),
                            'workflow_run_id': str(proposal.workflow_run_id),
                            'user_id': str(user_id),
                            'validation_error': 'no_pending_step',
                            'approval_comment': comment
                        }
                    )
                    return ServiceResult.error_result(
                        message="No pending approval step found",
                        errors=["No pending approval step available"]
                    )

                # Check if step is already processed (prevent race condition)
                if step_run.status in ['completed', 'approved', 'rejected']:
                    self.logger.warning(
                        "Step already processed, preventing duplicate approval",
                        extra={
                            'step_id': str(step_run.id),
                            'current_status': step_run.status,
                            'user_id': str(user_id),
                            'race_condition_prevented': True
                        }
                    )
                    return ServiceResult.error_result(
                        message=f"Step already {step_run.status}",
                        errors=[f"STEP_ALREADY_{step_run.status.upper()}"]
                    )

                step_run_id = step_run.id
                account_id = proposal.account_id
            else:
                # Real step run ID
                step_run_id = UUID(step_id)

                # Get step run using workflow service
                step_run = await self.workflow_execution.get_step_run_by_id(step_run_id)

                if not step_run:
                    return ServiceResult.error_result(
                        message="Step not found",
                        errors=["Step run does not exist"]
                    )

                # Check if step is already processed (prevent race condition)
                if step_run.status in ['completed', 'approved', 'rejected']:
                    self.logger.warning(
                        "Step already processed, preventing duplicate approval",
                        extra={
                            'step_id': str(step_run.id),
                            'current_status': step_run.status,
                            'user_id': str(user_id),
                            'race_condition_prevented': True
                        }
                    )
                    return ServiceResult.error_result(
                        message=f"Step already {step_run.status}",
                        errors=[f"STEP_ALREADY_{step_run.status.upper()}"]
                    )

                account_id = step_run.account_id

            # Update step with approval decision (internal call)
            updated_step = await self.workflow_query._update_step_decision_internal(
                step_run_id=step_run_id,
                account_id=account_id,
                user_id=user_id,
                decision="approved",
                comment=comment
            )

            if updated_step:
                # Update proposal status if this was the final approval
                workflow_run = updated_step.workflow_run
                if workflow_run and workflow_run.entity_type == "capex_proposal":
                    # Check if all approval steps are complete
                    all_steps = await self.workflow_query._get_step_runs_for_workflow_internal(
                        workflow_run.id,
                        account_id
                    )

                    all_approvals_complete = all(
                        step.status == "completed"
                        for step in all_steps
                        if step.step_type == "approval"
                    )

                    if all_approvals_complete:
                        # Update proposal status using service
                        await self.proposal_service.update_proposal_status(
                            proposal_id=workflow_run.entity_id,
                            status="approved",
                            approved_by=user_id,
                            approved_at=datetime.utcnow(),
                            approval_notes=comment
                        )

                    # Send approval decision signal to Temporal workflow
                    signal_sent = await self.workflow_execution.send_approval_decision(
                        workflow_run_id=workflow_run.id,
                        step_run_id=step_run_id,
                        user_id=user_id,
                        decision="approved",
                        comment=comment
                    )

                    if not signal_sent:
                        logger.warning(
                            f"Approval signal not sent to Temporal for workflow {workflow_run.id}",
                            extra={
                                'step_run_id': str(step_run_id),
                                'workflow_run_id': str(workflow_run.id),
                                'decision': 'approved'
                            }
                        )

                # Log successful approval business event
                self.logger.info(
                    "Proposal approval step completed successfully",
                    extra={
                        'event_type': 'PROPOSAL_APPROVAL_COMPLETED',
                        'step_id': str(updated_step.id),
                        'workflow_run_id': str(updated_step.workflow_run_id),
                        'approved_by': str(user_id),
                        'approval_comment': comment,
                        'approval_timestamp': datetime.utcnow().isoformat(),
                        'step_status': updated_step.status,
                        'business_impact': 'high',
                        'audit_event': True
                    }
                )

                return ServiceResult.success_result(
                    message="Approved successfully",
                    data={
                        "step_id": str(updated_step.id),
                        "workflow_run_id": str(updated_step.workflow_run_id),
                        "proposal_id": str(workflow_run.entity_id) if workflow_run else None,
                        "account_id": str(account_id)  # For audit event extraction
                    }
                )
            else:
                return ServiceResult.error_result(
                    message="Failed to update step",
                    errors=["Could not update approval step"]
                )

        except Exception as e:
            logger.error(f"Error approving step {step_id}: {e}")
            return ServiceResult.error_result(
                message="Failed to approve step",
                errors=[f"Error approving step: {str(e)}"]
            )

    @audit_event(
        event_type="approval_step.rejected",
        entity_type="approval_step",
        extract_entity_id=lambda result: result.data.get("step_id") if result.data else None,
        extract_payload=lambda args, kwargs, result: {
            "step_id": result.data.get("step_id"),
            "workflow_run_id": result.data.get("workflow_run_id"),
            "proposal_id": result.data.get("proposal_id"),
            "rejected_by": str(kwargs.get("user_id")),
            "reason": kwargs.get("reason"),
            "action": "rejected"
        } if result.data else {},
        extract_account_id=lambda args, kwargs, result: result.data.get("account_id") if result.data else None,
        extract_actor_id=lambda args, kwargs: kwargs.get("user_id")
    )
    @transactional()
    async def reject_step(
        self,
        step_id: str,
        user_id: UUID,
        reason: str
    ) -> ServiceResult[Dict[str, Any]]:
        """
        # Validate rejection reason if provided
        if reason and len(reason) > 1000:
            return ServiceResult.error_result(
                message="Rejection reason is too long (max 1000 characters)",
                errors=["REASON_TOO_LONG"]
            )
        Reject a workflow step.

        Args:
            step_id: Step ID or Step Run ID
            user_id: User rejecting
            reason: Rejection reason

        Returns:
            Updated approval information
        """
        try:
            logger.info(f"reject_step called with step_id: {step_id}, user_id: {user_id}")

            # Extract account_id for validation
            account_id = None
            if step_id.startswith("STEP-"):
                proposal_id = UUID(step_id.replace("STEP-", ""))
                proposal = await self.proposal_service.get_proposal_by_id(proposal_id)
                if proposal:
                    account_id = proposal.account_id
            else:
                step_run = await self.workflow_execution.get_step_run_by_id(UUID(step_id))
                if step_run:
                    account_id = step_run.account_id

            # Validate user has permission to reject
            if account_id and not await self._validate_user_can_reject(user_id, step_id, account_id):
                # Log security event for unauthorized rejection attempt
                self.logger.warning(
                    "Unauthorized rejection attempt blocked",
                    extra={
                        'event_type': 'SECURITY_UNAUTHORIZED_REJECTION_ATTEMPT',
                        'user_id': str(user_id),
                        'step_id': step_id,
                        'account_id': str(account_id) if account_id else None,
                        'attempted_action': 'reject',
                        'rejection_reason': reason,
                        'security_event': True,
                        'requires_investigation': True
                    }
                )
                return ServiceResult.error_result(
                    message="User not authorized to reject",
                    errors=["UNAUTHORIZED"]
                )

            # Parse step_id as UUID
            if step_id.startswith("STEP-"):
                # Legacy format, extract proposal ID
                proposal_id = UUID(step_id.replace("STEP-", ""))

                # Get proposal using service (service-to-service call returns entity directly)
                proposal = await self.proposal_service.get_proposal_by_id(proposal_id)

                if not proposal or not proposal.workflow_run_id:
                    return ServiceResult.error_result(
                        message="No active workflow found",
                        errors=["Proposal has no associated workflow"]
                    )

                # Get current approval step for this specific user (internal call)
                step_run = await self.workflow_query._get_current_approval_step_internal(
                    proposal.workflow_run_id,
                    proposal.account_id,
                    user_id  # Pass user_id to get step assigned to this user
                )

                if not step_run:
                    self.logger.warning(
                        "No pending approval step found for proposal rejection",
                        extra={
                            'proposal_id': str(proposal.id),
                            'workflow_run_id': str(proposal.workflow_run_id),
                            'user_id': str(user_id),
                            'validation_error': 'no_pending_step',
                            'rejection_reason': reason
                        }
                    )
                    return ServiceResult.error_result(
                        message="No pending approval step found",
                        errors=["No pending approval step available"]
                    )

                # Check if step is already processed (prevent race condition)
                if step_run.status in ['completed', 'approved', 'rejected']:
                    self.logger.warning(
                        "Step already processed, preventing duplicate rejection",
                        extra={
                            'step_id': str(step_run.id),
                            'current_status': step_run.status,
                            'user_id': str(user_id),
                            'race_condition_prevented': True
                        }
                    )
                    return ServiceResult.error_result(
                        message=f"Step already {step_run.status}",
                        errors=[f"STEP_ALREADY_{step_run.status.upper()}"]
                    )

                step_run_id = step_run.id
                account_id = proposal.account_id
            else:
                # Real step run ID
                step_run_id = UUID(step_id)

                # Get step run using workflow service
                step_run = await self.workflow_execution.get_step_run_by_id(step_run_id)

                if not step_run:
                    return ServiceResult.error_result(
                        message="Step not found",
                        errors=["Step run does not exist"]
                    )

                # Check if step is already processed (prevent race condition)
                if step_run.status in ['completed', 'approved', 'rejected']:
                    self.logger.warning(
                        "Step already processed, preventing duplicate rejection",
                        extra={
                            'step_id': str(step_run.id),
                            'current_status': step_run.status,
                            'user_id': str(user_id),
                            'race_condition_prevented': True
                        }
                    )
                    return ServiceResult.error_result(
                        message=f"Step already {step_run.status}",
                        errors=[f"STEP_ALREADY_{step_run.status.upper()}"]
                    )

                account_id = step_run.account_id

            # Update step with rejection decision (internal call)
            updated_step = await self.workflow_query._update_step_decision_internal(
                step_run_id=step_run_id,
                account_id=account_id,
                user_id=user_id,
                decision="rejected",
                comment=reason
            )

            if updated_step:
                # Update proposal status to rejected
                workflow_run = updated_step.workflow_run
                if workflow_run and workflow_run.entity_type == "capex_proposal":
                    # Update proposal status using service
                    await self.proposal_service.update_proposal_status(
                        proposal_id=workflow_run.entity_id,
                        status="rejected",
                        rejection_reason=reason,
                        workflow_state={
                            'rejected_by': str(user_id),
                            'rejected_at': datetime.utcnow().isoformat()
                        }
                    )

                # Send rejection decision signal to Temporal workflow
                if workflow_run:
                    signal_sent = await self.workflow_execution.send_approval_decision(
                        workflow_run_id=workflow_run.id,
                        step_run_id=step_run_id,
                        user_id=user_id,
                        decision="rejected",
                        comment=reason
                    )

                    if not signal_sent:
                        # Log but don't fail the rejection
                        self.logger.warning(
                            "Failed to send rejection signal to Temporal",
                            extra={
                                'workflow_run_id': str(workflow_run.id),
                                'step_run_id': str(step_run_id),
                                'user_id': str(user_id)
                            }
                        )

                # Log successful rejection business event
                self.logger.info(
                    "Proposal rejection step completed successfully",
                    extra={
                        'event_type': 'PROPOSAL_REJECTION_COMPLETED',
                        'step_id': str(updated_step.id),
                        'workflow_run_id': str(updated_step.workflow_run_id),
                        'rejected_by': str(user_id),
                        'rejection_reason': reason,
                        'rejection_timestamp': datetime.utcnow().isoformat(),
                        'step_status': updated_step.status,
                        'business_impact': 'high',
                        'audit_event': True
                    }
                )

                return ServiceResult.success_result(
                    message="Rejected successfully",
                    data={
                        "step_id": str(updated_step.id),
                        "workflow_run_id": str(updated_step.workflow_run_id),
                        "proposal_id": str(workflow_run.entity_id) if workflow_run else None,
                        "account_id": str(account_id)  # For audit event extraction
                    }
                )
            else:
                return ServiceResult.error_result(
                    message="Failed to update step",
                    errors=["Could not update approval step"]
                )

        except Exception as e:
            logger.error(f"Error rejecting step {step_id}: {e}")
            return ServiceResult.error_result(
                message="Failed to reject step",
                errors=[f"Error rejecting step: {str(e)}"]
            )

    async def should_user_see_approval(
        self,
        proposal: CapExProposal,
        user_roles: List[str],
        user_permissions: List[str],
        current_step_name: str,
        user_id: UUID
    ) -> bool:
        """
        Determine if user should see this approval based on their role and the current workflow step.
        Only show approvals that are pending at the user's level.
        """
        try:
            logger.info(f"should_user_see_approval: proposal={proposal.id}, user={user_id}, roles={user_roles}, permissions={user_permissions}, step={current_step_name}")

            # Admin users can see all approvals for audit purposes
            if any(role in ['super-admin', 'admin', 'spg_admin', 'it_admin'] for role in user_roles):
                logger.info(f"User {user_id} has admin role, can see proposal {proposal.id}")
                return True

            # If user has capex approval permissions, they can see all
            if "capex.approve" in user_permissions:
                logger.info(f"User {user_id} has capex.approve permission, can see proposal {proposal.id}")
                return True

            # Get proposal amount to determine approval level required
            proposal_amount = float(proposal.amount) * AMOUNT_CONVERSION_FACTOR  # Convert from Lacs to actual amount

            # Map current step name to required permission level
            from core_platform.constants import (
                APPROVAL_PERMISSION_LEVEL_3, APPROVAL_PERMISSION_LEVEL_4,
                APPROVAL_PERMISSION_LEVEL_5, APPROVAL_PERMISSION_LEVEL_6,
                APPROVAL_PERMISSION_LEVEL_7
            )

            step_to_permission_mapping = {
                "GM Approval": APPROVAL_PERMISSION_LEVEL_3,
                "General Manager Approval": APPROVAL_PERMISSION_LEVEL_3,
                "VP Approval": APPROVAL_PERMISSION_LEVEL_4,
                "Vice President Approval": APPROVAL_PERMISSION_LEVEL_4,
                "EVP Approval": APPROVAL_PERMISSION_LEVEL_5,
                "Executive Vice President Approval": APPROVAL_PERMISSION_LEVEL_5,
                "Deputy CEO Approval": APPROVAL_PERMISSION_LEVEL_6,
                "CEO Approval": APPROVAL_PERMISSION_LEVEL_7,
                "Final Approval": APPROVAL_PERMISSION_LEVEL_7 if proposal_amount > CEO_APPROVAL_THRESHOLD else APPROVAL_PERMISSION_LEVEL_6
            }

            # Check if the current step matches any permission level
            required_permission = None
            for step_pattern, permission in step_to_permission_mapping.items():
                if step_pattern.lower() in current_step_name.lower():
                    required_permission = permission
                    break

            # If we found a matching permission requirement
            if required_permission:
                if required_permission in user_permissions:
                    logger.info(f"User {user_id} has permission {required_permission} to see proposal {proposal.id} at step '{current_step_name}'")
                    return True
                else:
                    logger.debug(f"User {user_id} lacks permission {required_permission} to see proposal {proposal.id} at step '{current_step_name}'")
                    return False

            # For proposals at stages we don't recognize, check general approval permissions
            from core_platform.constants import APPROVAL_PERMISSION_VIEW
            if APPROVAL_PERMISSION_VIEW in user_permissions:
                # Show to users with view permission if it's in a pending state
                if proposal.status in ["submitted", "pending_approval"]:
                    logger.info(f"User {user_id} has permission to view proposal {proposal.id} - general approval authority")
                    return True

            # For initiators, only show if they created the proposal (for tracking purposes)
            if "initiator" in user_roles and proposal.created_by == user_id:
                logger.info(f"User {user_id} can see own proposal {proposal.id}")
                return True

            # Default deny
            logger.debug(f"User {user_id} ({user_roles}) cannot see proposal {proposal.id} - no matching authority")
            return False

        except Exception as e:
            logger.error(f"Error checking approval visibility: {e}")
            return False

    async def _get_workflow_info(self, proposal: CapExProposal) -> Dict[str, Any]:
        """Get workflow information for a proposal using workflow service."""
        try:
            # Handle different proposal statuses when no workflow
            if not proposal.workflow_run_id:
                # No workflow yet - check proposal status
                if proposal.status == "draft":
                    return {
                        "current_step": 0,
                        "total_steps": 0,
                        "current_step_name": "Draft",
                        "step_run_id": None,
                        "next_approver": None
                    }
                elif proposal.status == "submitted":
                    return {
                        "current_step": 0,
                        "total_steps": 0,
                        "current_step_name": "Awaiting Workflow",
                        "step_run_id": None,
                        "next_approver": None
                    }
                else:
                    return {
                        "current_step": 0,
                        "total_steps": 0,
                        "current_step_name": self._get_status_display(proposal.status),
                        "step_run_id": None,
                        "next_approver": None
                    }

            # Use WorkflowExecutionService to get workflow details
            from core_platform.services.workflow.execution.execution_service import WorkflowExecutionService

            workflow_service = WorkflowExecutionService(self.session)

            # Get the workflow run and steps
            workflow_run = await workflow_service.get_workflow_run_by_id(proposal.workflow_run_id)
            if not workflow_run:
                return {
                    "current_step": 0,
                    "total_steps": 0,
                    "current_step_name": "Unknown",
                    "step_run_id": None,
                    "next_approver": None
                }

            # Get steps for the workflow
            steps = await workflow_service.get_steps_for_run(proposal.workflow_run_id)

            # Return raw workflow data - mapping should be done in the router/mapper layer
            workflow_response = {
                "workflow_run": workflow_run,
                "steps": steps
            }

            # Extract the fields we need for approval context
            current_step_name = workflow_response.get("current_step_name")

            # Find the current step details
            current_step_id = None
            next_approver = None
            if steps:
                for step in steps:
                    if hasattr(step, 'status') and step.status in ["pending", "in_progress", "running"]:
                        current_step_id = str(step.id) if hasattr(step, 'id') else None
                        # Get assigned users from step context
                        if hasattr(step, 'context') and step.context:
                            next_approver = step.context.get('assigned_to')
                        break

            return {
                "current_step": workflow_response.get("current_step", 0),
                "total_steps": workflow_response.get("total_steps", 0),
                "current_step_name": current_step_name,
                "step_run_id": current_step_id,
                "next_approver": next_approver
            }

        except Exception as e:
            logger.error(f"Error getting workflow info: {e}")
            # Return empty workflow info on error
            return {
                "current_step": 0,
                "total_steps": 0,
                "current_step_name": "Unknown",
                "step_run_id": None,
                "next_approver": None
            }

    async def _get_user_info(self, user_id: Optional[UUID]) -> Dict[str, str]:
        """Get user information using service."""
        if not user_id:
            return {"name": None, "email": None}

        try:
            user = await self.user_service.get_user_by_id(user_id)

            if user:
                full_name = f"{user.first_name or ''} {user.last_name or ''}".strip()
                return {
                    "name": full_name if full_name else None,
                    "email": user.email
                }

        except Exception as e:
            logger.error(f"Error getting user info for {user_id}: {e}")

        return {"name": None, "email": None}

    async def _get_department_info(self, department_id: Optional[UUID], account_id: UUID) -> Dict[str, str]:
        """Get department information using service."""
        if not department_id:
            return {"name": None}

        try:
            department = await self.department_service.get_department(department_id, account_id)

            if department:
                return {"name": department.name}

        except Exception as e:
            logger.error(f"Error getting department info for {department_id}: {e}")

        return {"name": None}

    def _get_status_display(self, status: str) -> str:
        """Get display name for status."""
        status_map = {
            "draft": "Draft",
            "submitted": "Submitted",
            "pending_approval": "Pending Approval",
            "approved": "Approved",
            "rejected": "Rejected",
            "on_hold": "On Hold",
            "cancelled": "Cancelled"
        }
        return status_map.get(status, status.title())

    def _get_priority_display(self, priority: str) -> str:
        """Get display name for priority."""
        priority_map = {
            "low": "Low",
            "medium": "Medium",
            "high": "High",
            "critical": "Critical"
        }
        return priority_map.get(priority, priority.title())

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

    # ========================================
    # Validation Methods
    # ========================================

    async def _check_previous_steps_completed(
        self,
        workflow_run_id: UUID,
        current_step_id: UUID,
        account_id: UUID
    ) -> bool:
        """
        Check if all previous steps in the workflow are completed.

        Args:
            workflow_run_id: The workflow run ID
            current_step_id: The current step being acted upon
            account_id: Account ID for security

        Returns:
            True if all previous steps are completed, False otherwise
        """
        try:
            # Get all steps for the workflow
            steps_result = await self.workflow_query._get_step_runs_for_workflow_internal(
                workflow_run_id, account_id
            )

            if not steps_result:
                return True  # No steps found, allow action

            # Sort steps by created_at to get chronological order
            sorted_steps = sorted(steps_result, key=lambda x: x.created_at)

            # Find the current step index
            current_step_index = None
            for i, step in enumerate(sorted_steps):
                if str(step.id) == str(current_step_id):
                    current_step_index = i
                    break

            if current_step_index is None:
                logger.warning(f"Current step {current_step_id} not found in workflow steps")
                return False

            # Check if all previous steps are completed successfully
            for i in range(current_step_index):
                previous_step = sorted_steps[i]
                # Check if the step is complete (only approved, completed, or explicitly skipped)
                # Note: 'rejected' is NOT considered as allowing continuation
                if previous_step.status not in ['completed', 'approved', 'skipped']:
                    # Special case: if a previous step was rejected, workflow cannot continue
                    if previous_step.status == 'rejected':
                        logger.warning(
                            f"Previous step {previous_step.id} ({previous_step.step_name}) "
                            f"was rejected. Workflow cannot continue until resolved."
                        )
                    else:
                        logger.warning(
                            f"Previous step {previous_step.id} ({previous_step.step_name}) "
                            f"is not yet completed. Status: {previous_step.status}"
                        )
                    return False

            return True

        except Exception as e:
            logger.error(f"Error checking previous steps: {e}")
            return False

    async def _validate_user_can_approve(
        self,
        user_id: UUID,
        step_id: str,
        account_id: UUID
    ) -> bool:
        """
        Validate if user has permission to approve a step.
        This includes checking:
        1. If all previous steps are completed
        2. If the user is assigned to the step
        3. If the user has the approval permission

        Args:
            user_id: User attempting to approve
            step_id: Step to approve
            account_id: Account context

        Returns:
            True if user can approve, False otherwise
        """
        try:
            step_run = None
            workflow_run_id = None

            # First, get the step run and check if user is assigned
            if step_id.startswith("STEP-"):
                # Legacy format, need to get the actual step run
                proposal_id = UUID(step_id.replace("STEP-", ""))
                proposal = await self.proposal_service.get_proposal_by_id(proposal_id)
                if proposal and proposal.workflow_run_id:
                    workflow_run_id = proposal.workflow_run_id
                    step_run = await self.workflow_query._get_current_approval_step_internal(
                        proposal.workflow_run_id,
                        account_id,
                        user_id  # Pass user_id to get step assigned to this user
                    )
                    if step_run and hasattr(step_run, 'context') and step_run.context:
                        assigned_to = step_run.context.get('assigned_to', [])
                        # Check if user is in the assigned list
                        # IMPORTANT: If no one is assigned, no one can approve (fail-safe)
                        if not assigned_to:
                            logger.warning(
                                f"Step {step_id} has no assigned approvers. Cannot proceed."
                            )
                            return False
                        if str(user_id) not in assigned_to:
                            logger.warning(
                                f"User {user_id} not assigned to step {step_id}. "
                                f"Step is assigned to: {assigned_to}"
                            )
                            return False
            else:
                # Direct step run ID
                step_run = await self.workflow_execution.get_step_run_by_id(UUID(step_id))
                if step_run:
                    workflow_run_id = step_run.workflow_run_id
                    if hasattr(step_run, 'context') and step_run.context:
                        assigned_to = step_run.context.get('assigned_to', [])
                        # Check if user is in the assigned list
                        # IMPORTANT: If no one is assigned, no one can approve (fail-safe)
                        if not assigned_to:
                            logger.warning(
                                f"Step {step_id} has no assigned approvers. Cannot proceed."
                            )
                            return False
                        if str(user_id) not in assigned_to:
                            logger.warning(
                                f"User {user_id} not assigned to step {step_id}. "
                                f"Step is assigned to: {assigned_to}"
                            )
                            return False

            # Verify the step is in a pending/running state that can be approved
            # Include 'waiting' for approval steps that are waiting for signals
            if step_run:
                if hasattr(step_run, 'status') and step_run.status not in ['pending', 'running', 'in_progress', 'waiting']:
                    logger.warning(
                        f"Step {step_id} is not in an approvable state. Current status: {step_run.status}"
                    )
                    return False

            # Check if all previous steps are completed
            if step_run and workflow_run_id:
                if not await self._check_previous_steps_completed(
                    workflow_run_id, step_run.id, account_id
                ):
                    logger.warning(
                        f"Cannot approve step {step_id} - previous steps not completed"
                    )
                    return False

            # Check user permissions
            has_permission = await self.permission_service.check_permission(user_id, "approval.approve", account_id)

            # If user has basic approval permission and is assigned (or no assignment exists), they can approve
            if has_permission:
                return True

            # Get user roles for additional checks
            user_details = await self.user_service.get_user_by_id(user_id)
            if not user_details:
                return False

            user_roles = await self.user_service.get_user_roles(user_id, account_id)
            user_role_slugs = [role.slug for role in user_roles] if user_roles else []

            # Check if user has any approval permission level
            from core_platform.constants import (
                APPROVAL_PERMISSION_LEVEL_1, APPROVAL_PERMISSION_LEVEL_2,
                APPROVAL_PERMISSION_LEVEL_3, APPROVAL_PERMISSION_LEVEL_4,
                APPROVAL_PERMISSION_LEVEL_5, APPROVAL_PERMISSION_LEVEL_6,
                APPROVAL_PERMISSION_LEVEL_7, APPROVAL_PERMISSION_OVERRIDE
            )

            approval_permissions = [
                APPROVAL_PERMISSION_LEVEL_1, APPROVAL_PERMISSION_LEVEL_2,
                APPROVAL_PERMISSION_LEVEL_3, APPROVAL_PERMISSION_LEVEL_4,
                APPROVAL_PERMISSION_LEVEL_5, APPROVAL_PERMISSION_LEVEL_6,
                APPROVAL_PERMISSION_LEVEL_7, APPROVAL_PERMISSION_OVERRIDE
            ]

            # Check user permissions
            from core_platform.services.core.permission_service import PermissionService
            permission_service = PermissionService(self.session)

            for permission in approval_permissions:
                result = await permission_service.check_permission(
                    user_id=user_id,
                    permission_key=permission,
                    account_id=account_id
                )
                if result.success and result.data:
                    logger.info(f"User {user_id} has approval permission {permission}")
                    return True

            logger.warning(f"User {user_id} lacks permission to approve step {step_id}")
            return False

        except Exception as e:
            logger.error(f"Error validating approval permission: {e}")
            return False

    async def _validate_user_can_reject(
        self,
        user_id: UUID,
        step_id: str,
        account_id: UUID
    ) -> bool:
        """
        Validate if user has permission to reject a step.

        Args:
            user_id: User attempting to reject
            step_id: Step to reject
            account_id: Account context

        Returns:
            True if user can reject, False otherwise
        """
        # For now, same permissions as approve
        return await self._validate_user_can_approve(user_id, step_id, account_id)

    async def _validate_user_can_hold(
        self,
        user_id: UUID,
        workflow_run_id: UUID,
        account_id: UUID
    ) -> bool:
        """
        Validate if user has permission to hold (pause) a workflow.
        User must be assigned to the current approval step and all previous steps must be completed.

        Args:
            user_id: User attempting to hold
            workflow_run_id: Workflow to hold
            account_id: Account context

        Returns:
            True if user can hold, False otherwise
        """
        try:
            # Get current approval step for this user
            step_run = await self.workflow_query._get_current_approval_step_internal(
                workflow_run_id,
                account_id,
                user_id  # Check if user is assigned to current step
            )

            if not step_run:
                logger.warning(f"User {user_id} not assigned to any current step in workflow {workflow_run_id}")
                return False

            # Check if all previous steps are completed
            if not await self._check_previous_steps_completed(
                workflow_run_id, step_run.id, account_id
            ):
                logger.warning(
                    f"Cannot hold workflow {workflow_run_id} - previous steps not completed"
                )
                return False

            return True
        except Exception as e:
            logger.error(f"Error validating hold permission: {e}")
            return False

    async def _validate_user_can_release(
        self,
        user_id: UUID,
        workflow_run_id: UUID,
        account_id: UUID
    ) -> bool:
        """
        Validate if user has permission to release (resume) a workflow.
        User must be assigned to the current approval step and all previous steps must be completed.

        Args:
            user_id: User attempting to release
            workflow_run_id: Workflow to release
            account_id: Account context

        Returns:
            True if user can release, False otherwise
        """
        try:
            # Get current approval step for this user
            step_run = await self.workflow_query._get_current_approval_step_internal(
                workflow_run_id,
                account_id,
                user_id  # Check if user is assigned to current step
            )

            if not step_run:
                logger.warning(f"User {user_id} not assigned to any current step in workflow {workflow_run_id}")
                return False

            # Check if all previous steps are completed
            if not await self._check_previous_steps_completed(
                workflow_run_id, step_run.id, account_id
            ):
                logger.warning(
                    f"Cannot release workflow {workflow_run_id} - previous steps not completed"
                )
                return False

            return True
        except Exception as e:
            logger.error(f"Error validating release permission: {e}")
            return False

    # ========================================
    # Batch Operations for Performance
    # ========================================

    async def _batch_check_visibility(
        self,
        proposals: List[CapExProposal],
        user_id: UUID,
        user_roles: List[str],
        user_permissions: List[str]
    ) -> Dict[UUID, bool]:
        """
        Batch check visibility for multiple proposals.

        Args:
            proposals: List of proposals to check
            user_id: User ID
            user_roles: User's roles
            user_permissions: User's permissions

        Returns:
            Dictionary mapping proposal ID to visibility boolean
        """
        visibility_map = {}

        # Admin users can see all
        if any(role in ['super-admin', 'admin', 'spg_admin', 'it_admin'] for role in user_roles):
            return {p.id: True for p in proposals}

        # If user has capex approval permissions, they can see all
        if "capex.approve" in user_permissions:
            return {p.id: True for p in proposals}

        # Check each proposal
        for proposal in proposals:
            # For now, use existing method - could be optimized further
            visibility_map[proposal.id] = await self.should_user_see_approval(
                proposal,
                user_roles,
                user_permissions,
                "Pending Approval",  # Default step name
                user_id
            )

        return visibility_map

    # ========================================
    # High-Level Approval Methods
    # ========================================

    async def get_pending_approvals(
        self,
        account_id: UUID,
        user_id: UUID,
        status: Optional[str] = None,
        limit: int = 100,
        offset: int = 0
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get pending approvals for a user (high-level wrapper).

        Returns ServiceResult with paginated approval data.
        """
        try:
            # FIXED: Call list_user_approvals instead of deprecated get_approval_requests
            # Note: get_pending_approvals needs workspace_id - use first accessible workspace
            from core_platform.middleware.rbac_access_middleware import RBACAccessMiddleware
            rbac = RBACAccessMiddleware(self.session)
            workspaces = await rbac.get_user_accessible_workspaces(user_id)

            if not workspaces:
                return ServiceResult.success_result(
                    message="No pending approvals",
                    data={
                        "approvals": [],
                        "total_count": 0,
                        "has_next": False,
                        "has_prev": False,
                        "page_size": limit,
                        "offset": offset
                    }
                )

            # Use first workspace
            workspace_id = workspaces[0]

            result = await self.list_user_approvals(
                user_id=user_id,
                account_id=account_id,
                workspace_id=workspace_id,
                status=status or "pending",
                limit=limit,
                offset=offset
            )

            if not result.success:
                return result

            approvals = result.data.get("approvals", [])
            total_count = result.data.get("total_count", 0)

            return ServiceResult.success_result(
                message=f"Found {len(approvals)} pending approvals",
                data={
                    "approvals": approvals,
                    "total_count": total_count,
                    "has_next": len(approvals) == limit,
                    "has_prev": offset > 0,
                    "page_size": limit,
                    "offset": offset
                }
            )

        except Exception as e:
            logger.error(f"Error getting pending approvals: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get pending approvals",
                errors=[str(e)]
            )

    async def get_approval_details(
        self,
        proposal_id: UUID,
        user_id: UUID,
        account_id: UUID
    ) -> ServiceResult[Dict[str, Any]]:
        """Get detailed approval information for a specific proposal."""
        try:
            # Get proposal (service-to-service call returns entity directly)
            proposal = await self.proposal_service.get_proposal_by_id(proposal_id)

            if not proposal:
                return ServiceResult.error_result(
                    message="Proposal not found",
                    errors=["Proposal does not exist"]
                )

            # Get workflow info
            workflow_info = await self._get_workflow_info(proposal)

            # Get user permissions (fix incorrect parameters)
            # Check user permissions
            has_permission = await self.permission_service.check_permission(user_id, "approval.approve", account_id)
            can_approve = await self.should_user_see_approval(
                proposal,
                user_roles,
                user_permissions,
                workflow_info.get("current_step_name", ""),
                user_id
            )

            return ServiceResult.success_result(
                message="Approval details retrieved",
                data={
                    "proposal": proposal,
                    "workflow_info": workflow_info,
                    "can_approve": can_approve,
                    "approval_details": {
                        "current_step": workflow_info.get("current_step"),
                        "pending_approvers": workflow_info.get("pending_approvers", []),
                        "approval_history": workflow_info.get("approval_history", [])
                    }
                }
            )

        except Exception as e:
            logger.error(f"Error getting approval details: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get approval details",
                errors=[str(e)]
            )

    async def reject_workflow_step(
        self,
        workflow_run_id: UUID,
        user_id: UUID,
        reason: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Reject the current pending step in a workflow.

        This method delegates to WorkflowExecutionService for the actual workflow operations.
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

            # Delegate to WorkflowExecutionService for the actual rejection
            result = await self.workflow_execution.reject_workflow_step(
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

        This method delegates to WorkflowExecutionService for the actual workflow operations.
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

            # Delegate to WorkflowExecutionService for the actual approval
            result = await self.workflow_execution.approve_workflow_step(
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

    async def reject_proposal(
        self,
        proposal_id: UUID,
        user_id: UUID,
        reason: str,
        return_to_step: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """Reject a proposal (high-level wrapper)."""
        try:
            # Convert proposal_id to step_id format for reject_step
            step_id = f"STEP-{proposal_id}"

            # Use existing reject_step method
            result = await self.reject_step(
                step_id=step_id,
                user_id=user_id,
                reason=reason
            )

            if result.status != ServiceResultStatus.SUCCESS:
                return result  # Return the error result from reject_step

            # Extract data from the result
            result_data = result.data or {}

            return ServiceResult.success_result(
                message="Proposal rejected successfully",
                data={
                    "proposal_id": str(proposal_id),
                    "rejected_by": str(user_id),
                    "rejected_at": datetime.now().isoformat(),
                    "reason": reason,
                    "return_to_step": return_to_step,
                    "next_step": result_data.get("next_step"),
                    "workflow_status": result_data.get("workflow_status", "rejected")
                }
            )

        except Exception as e:
            logger.error(f"Error rejecting proposal: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to reject proposal",
                errors=[str(e)]
            )

    async def return_proposal(
        self,
        proposal_id: UUID,
        user_id: UUID,
        reason: str,
        return_to_user_id: Optional[UUID] = None,
        required_changes: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """Return a proposal for changes (high-level wrapper)."""
        try:
            # Convert proposal_id to step_id format
            step_id = f"STEP-{proposal_id}"

            # For now, treat as rejection with return reason
            result = await self.reject_step(
                step_id=step_id,
                user_id=user_id,
                reason=f"Returned for changes: {reason}"
            )

            if result.status != ServiceResultStatus.SUCCESS:
                return ServiceResult.error_result(
                    message="Failed to return proposal",
                    errors=["Return step failed"]
                )

            return ServiceResult.success_result(
                message="Proposal returned for changes",
                data={
                    "proposal_id": str(proposal_id),
                    "returned_by": str(user_id),
                    "returned_at": datetime.now().isoformat(),
                    "reason": reason,
                    "return_to_user_id": str(return_to_user_id) if return_to_user_id else None,
                    "required_changes": required_changes or [],
                    "workflow_status": "returned"
                }
            )

        except Exception as e:
            logger.error(f"Error returning proposal: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to return proposal",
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
        proposal_id: UUID
    ) -> ServiceResult[List[Dict[str, Any]]]:
        """Get approval history for a proposal."""
        try:
            # Get proposal first (service-to-service call returns entity directly)
            proposal = await self.proposal_service.get_proposal_by_id(proposal_id)

            if not proposal:
                return ServiceResult.error_result(
                    message="Proposal not found",
                    errors=["Proposal does not exist"]
                )

            # Get workflow info which includes history
            workflow_info = await self._get_workflow_info(proposal)
            approval_history = workflow_info.get("approval_history", [])

            return ServiceResult.success_result(
                message=f"Found {len(approval_history)} approval history entries",
                data=approval_history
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

        This method delegates to WorkflowExecutionService to pause the workflow.
        """
        try:
            logger.info(f"ApprovalService: Processing workflow hold for {workflow_run_id}")

            # Get the proposal using service (maintains proper abstraction)
            proposal = await self.proposal_service.get_proposal_by_workflow_run_id(workflow_run_id)

            if not proposal:
                return ServiceResult.error_result(
                    message="No proposal found for this workflow",
                    errors=["PROPOSAL_NOT_FOUND"]
                )

            # Check user permissions - user must be assigned to current approval step
            account_id = proposal.account_id
            can_hold = await self._validate_user_can_hold(
                user_id, workflow_run_id, account_id
            )

            if not can_hold:
                logger.warning(
                    f"User {user_id} not authorized to hold workflow {workflow_run_id} - "
                    f"not assigned to current approval step or previous steps incomplete"
                )
                return ServiceResult.error_result(
                    message="User not authorized to hold workflow - must be assigned to current approval step and all previous steps must be completed",
                    errors=["UNAUTHORIZED"]
                )

            # Delegate to WorkflowExecutionService (returns boolean)
            success = await self.workflow_execution.pause_workflow(
                workflow_run_id=workflow_run_id,
                user_id=user_id,
                reason=reason
            )

            if not success:
                return ServiceResult.error_result(
                    message="Failed to pause workflow",
                    errors=["PAUSE_FAILED"]
                )

            # Update proposal status to on_hold
            proposal.status = "on_hold"
            await self.session.flush()

            return ServiceResult.success_result(
                message="Workflow put on hold",
                data={
                    "workflow_run_id": str(workflow_run_id),
                    "proposal_id": str(proposal.id),
                    "proposal_no": proposal.proposal_no,
                    "proposal_name": proposal.name,
                    "status": "on_hold",
                    "held_by": str(user_id),
                    "held_at": datetime.now().isoformat(),
                    "account_id": str(account_id)  # For audit event extraction
                }
            )

        except Exception as e:
            logger.error(f"Error in hold_workflow: {e}")
            return ServiceResult.error_result(
                message="Failed to hold workflow",
                errors=[str(e)]
            )

    async def hold_proposal(
        self,
        proposal_id: UUID,
        user_id: UUID,
        reason: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """DEPRECATED: Use hold_workflow instead."""
        # Keep for backward compatibility
        proposal = await self.proposal_service.get_proposal_by_id(proposal_id)
        if not proposal or not proposal.workflow_run_id:
            return ServiceResult.error_result(
                message="Proposal not found or has no workflow",
                errors=["PROPOSAL_NOT_FOUND"]
            )
        return await self.hold_workflow(proposal.workflow_run_id, user_id, reason)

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

        This method delegates to WorkflowExecutionService to resume the workflow.
        """
        try:
            logger.info(f"ApprovalService: Processing workflow release for {workflow_run_id}")

            # Get the proposal using service (maintains proper abstraction)
            proposal = await self.proposal_service.get_proposal_by_workflow_run_id(workflow_run_id)

            if not proposal:
                return ServiceResult.error_result(
                    message="No proposal found for this workflow",
                    errors=["PROPOSAL_NOT_FOUND"]
                )

            if proposal.status != "on_hold":
                return ServiceResult.error_result(
                    message="Workflow is not on hold",
                    errors=["NOT_ON_HOLD"]
                )

            # Check user permissions - user must be assigned to current approval step
            account_id = proposal.account_id
            can_release = await self._validate_user_can_release(
                user_id, workflow_run_id, account_id
            )

            if not can_release:
                logger.warning(
                    f"User {user_id} not authorized to release workflow {workflow_run_id} - "
                    f"not assigned to current approval step or previous steps incomplete"
                )
                return ServiceResult.error_result(
                    message="User not authorized to release workflow - must be assigned to current approval step and all previous steps must be completed",
                    errors=["UNAUTHORIZED"]
                )

            # Delegate to WorkflowExecutionService (returns boolean)
            success = await self.workflow_execution.resume_workflow(
                workflow_run_id=workflow_run_id,
                user_id=user_id
            )

            if not success:
                return ServiceResult.error_result(
                    message="Failed to resume workflow",
                    errors=["RESUME_FAILED"]
                )

            # Update proposal status back to pending_approval
            proposal.status = "pending_approval"
            await self.session.flush()

            return ServiceResult.success_result(
                message="Workflow released from hold",
                data={
                    "workflow_run_id": str(workflow_run_id),
                    "proposal_id": str(proposal.id),
                    "proposal_no": proposal.proposal_no,
                    "proposal_name": proposal.name,
                    "status": "pending_approval",
                    "released_by": str(user_id),
                    "released_at": datetime.now().isoformat(),
                    "account_id": str(account_id)  # For audit event extraction
                }
            )

        except Exception as e:
            logger.error(f"Error in release_workflow: {e}")
            return ServiceResult.error_result(
                message="Failed to release workflow",
                errors=[str(e)]
            )

    async def release_proposal(
        self,
        proposal_id: UUID,
        user_id: UUID,
        reason: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """DEPRECATED: Use release_workflow instead."""
        # Keep for backward compatibility
        proposal = await self.proposal_service.get_proposal_by_id(proposal_id)
        if not proposal or not proposal.workflow_run_id:
            return ServiceResult.error_result(
                message="Proposal not found or has no workflow",
                errors=["PROPOSAL_NOT_FOUND"]
            )
        return await self.release_workflow(proposal.workflow_run_id, user_id, reason)

    @transactional()
    async def escalate_approval(
        self,
        proposal_id: UUID,
        user_id: UUID,
        escalate_to_role: str,
        reason: str,
        urgent: bool = False,
        metadata: Optional[Dict[str, Any]] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """Escalate an approval to a higher authority."""
        try:
            # Validate escalation permission level
            from core_platform.constants import (
                APPROVAL_PERMISSION_LEVEL_3, APPROVAL_PERMISSION_LEVEL_4,
                APPROVAL_PERMISSION_LEVEL_5, APPROVAL_PERMISSION_LEVEL_6,
                APPROVAL_PERMISSION_LEVEL_7
            )

            # Map escalation role to permission level for backward compatibility
            escalation_mapping = {
                'gm': APPROVAL_PERMISSION_LEVEL_3,
                'vp': APPROVAL_PERMISSION_LEVEL_4,
                'evp': APPROVAL_PERMISSION_LEVEL_5,
                'deputy_ceo': APPROVAL_PERMISSION_LEVEL_6,
                'ceo': APPROVAL_PERMISSION_LEVEL_7,
                'cfo': APPROVAL_PERMISSION_LEVEL_7,
                'board': APPROVAL_PERMISSION_LEVEL_7
            }

            if escalate_to_role.lower() not in escalation_mapping:
                return ServiceResult.error_result(
                    message=f"Invalid escalation level. Must be one of: {', '.join(escalation_mapping.keys())}",
                    errors=["INVALID_ESCALATION_LEVEL"]
                )

            escalation_permission = escalation_mapping[escalate_to_role.lower()]

            # Get the proposal
            proposal = await self.proposal_service.get_proposal_by_id(proposal_id)
            if not proposal:
                return ServiceResult.error_result(
                    message="Proposal not found",
                    errors=["PROPOSAL_NOT_FOUND"]
                )

            # Implement escalation logic through workflow service
            # First, get the current workflow run
            workflow_run = None
            if proposal.workflow_run_id:
                workflow_run = await self.workflow_query.get_workflow_run(proposal.workflow_run_id)

            if not workflow_run:
                return ServiceResult.error_result(
                    message="No active workflow found for this proposal",
                    errors=["NO_ACTIVE_WORKFLOW"]
                )

            # Create escalation notification
            escalation_data = {
                "proposal_id": str(proposal_id),
                "escalated_by": str(user_id),
                "escalated_to_role": escalate_to_role,
                "escalated_at": datetime.now(timezone.utc),
                "reason": reason,
                "urgent": urgent,
                "original_approver": workflow_run.get("current_approver"),
                "workflow_step": workflow_run.get("current_step_name")
            }

            # Try to reassign the workflow step to the escalated role
            try:
                # Get users with the escalated role
                role_service = UserRoleService(self.session)
                users_with_role = await role_service.get_users_by_role_name(
                    role_name=escalate_to_role,
                    workspace_id=proposal.workspace_id
                )

                if users_with_role:
                    # Assign to the first available user with the role
                    new_approver_id = users_with_role[0].id

                    # Update workflow step assignment
                    if workflow_run.get("current_step_run_id"):
                        await self.workflow_execution.reassign_step(
                            step_run_id=workflow_run["current_step_run_id"],
                            new_assignee_id=new_approver_id,
                            reason=f"Escalation: {reason}"
                        )

                    escalation_data["new_approver_id"] = str(new_approver_id)
                    escalation_data["status"] = "escalated_and_reassigned"
                else:
                    escalation_data["status"] = "escalated_pending_assignment"
                    logger.warning(f"No users found with role {escalate_to_role} for escalation")

            except Exception as reassign_error:
                logger.warning(f"Could not reassign workflow step during escalation: {reassign_error}")
                escalation_data["status"] = "escalated_notification_only"

            # Log the escalation for audit trail
            logger.info(
                f"Approval escalated for proposal {proposal_id}",
                extra={
                    "proposal_id": str(proposal_id),
                    "escalated_by": str(user_id),
                    "escalated_to": escalate_to_role,
                    "urgent": urgent,
                    "operation": "escalate_approval"
                }
            )

            return ServiceResult.success_result(
                message="Approval escalated successfully",
                data=escalation_data
            )
        except Exception as e:
            logger.error(f"Error escalating approval: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to escalate approval",
                errors=[str(e)]
            )

    def _calculate_tat_metrics(self, proposal) -> Optional[Dict[str, Any]]:
        """
        Calculate Turn Around Time (TAT) metrics for a proposal.

        Args:
            proposal: CapEx proposal entity

        Returns:
            Dictionary with TAT metrics or None
        """
        try:
            if not proposal:
                return None

            now = datetime.now(timezone.utc)
            metrics = {}

            # Calculate time since creation
            if hasattr(proposal, 'created_at') and proposal.created_at:
                created_at = proposal.created_at
                if created_at.tzinfo is None:
                    created_at = created_at.replace(tzinfo=timezone.utc)
                time_since_creation = now - created_at
                metrics['days_since_creation'] = time_since_creation.days
                metrics['hours_since_creation'] = int(time_since_creation.total_seconds() / 3600)

            # Calculate time since submission
            if hasattr(proposal, 'submitted_at') and proposal.submitted_at:
                submitted_at = proposal.submitted_at
                if submitted_at.tzinfo is None:
                    submitted_at = submitted_at.replace(tzinfo=timezone.utc)
                time_since_submission = now - submitted_at
                metrics['days_since_submission'] = time_since_submission.days
                metrics['hours_since_submission'] = int(time_since_submission.total_seconds() / 3600)

                # Calculate SLA status (default 72 hours)
                sla_hours = getattr(proposal, 'sla_hours', DEFAULT_SLA_HOURS)
                hours_remaining = sla_hours - metrics['hours_since_submission']
                metrics['sla_hours'] = sla_hours
                metrics['sla_hours_remaining'] = max(0, hours_remaining)
                metrics['sla_status'] = 'on_time' if hours_remaining > 0 else 'overdue'

                # SLA percentage
                if sla_hours > 0:
                    metrics['sla_percentage'] = min(100, int((metrics['hours_since_submission'] / sla_hours) * 100))
                else:
                    metrics['sla_percentage'] = 100

            # Add estimated completion time based on historical average (placeholder)
            # In production, this would query historical data
            metrics['estimated_hours_to_complete'] = 48  # Default estimate

            # Add urgency level
            if metrics.get('sla_hours_remaining', float('inf')) <= 0:
                metrics['urgency'] = 'critical'
            elif metrics.get('sla_hours_remaining', float('inf')) <= 12:
                metrics['urgency'] = 'high'
            elif metrics.get('sla_hours_remaining', float('inf')) <= 24:
                metrics['urgency'] = 'medium'
            else:
                metrics['urgency'] = 'low'

            return metrics

        except Exception as e:
            logger.warning(f"Error calculating TAT metrics: {e}")
            return None

    async def get_approval_metadata(
        self,
        workspace_id: UUID,
        user_id: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get comprehensive metadata for approval filtering and analytics.

        This method encapsulates all business logic for calculating:
        - Approval statuses, categories, priorities
        - Unique departments and approvers
        - Amount ranges and totals
        - Summary statistics
        - Workflow levels and statuses

        Args:
            workspace_id: Workspace UUID
            user_id: Optional user filter for personal approvals

        Returns:
            ServiceResult containing metadata dictionary
        """
        try:
            logger.info(
                f"Calculating approval metadata",
                extra={
                    'workspace_id': str(workspace_id),
                    'user_id': str(user_id) if user_id else None,
                    'operation': 'get_approval_metadata'
                }
            )

            # Get all user approvals for metadata calculation
            approvals_result = await self.list_user_approvals(
                user_id=user_id,
                workspace_id=workspace_id,
                limit=1000  # Get all for metadata
            )

            if not approvals_result.success:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.ERROR,
                    message="Failed to retrieve approvals for metadata",
                    errors=approvals_result.errors
                )

            # Extract approvals from ServiceResult
            approvals_data = approvals_result.data.get("items", []) if approvals_result.data else []

            # Calculate metadata components
            status_counts = self._calculate_approval_status_counts(approvals_data)
            statuses = self._format_approval_status_options(status_counts)

            category_counts = self._calculate_category_counts(approvals_data)
            categories = self._format_count_options(category_counts, "category")

            priority_counts = self._calculate_priority_counts(approvals_data)
            priorities = self._format_count_options(priority_counts, "priority")

            departments = self._extract_unique_departments(approvals_data)
            approvers = await self._get_approver_information(approvals_data)

            amount_range = self._calculate_amount_range(approvals_data)
            fiscal_years = self._extract_fiscal_years(approvals_data)
            time_ranges = self._get_approval_time_ranges()

            approval_levels = self._get_approval_levels()
            workflow_statuses = self._calculate_workflow_status_counts(approvals_data)

            # Calculate summary statistics
            summary = self._calculate_approval_summary(
                approvals_data,
                status_counts
            )

            return ServiceResult(
                success=True,
                status=ServiceResultStatus.SUCCESS,
                message="Approval metadata calculated successfully",
                data={
                    "statuses": statuses,
                    "categories": categories,
                    "priorities": priorities,
                    "departments": departments,
                    "approvers": approvers,
                    "amount_range": amount_range,
                    "fiscal_years": fiscal_years,
                    "time_ranges": time_ranges,
                    "approval_levels": approval_levels,
                    "workflow_statuses": workflow_statuses,
                    "summary": summary
                }
            )

        except Exception as e:
            logger.error(f"Error calculating approval metadata: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.SERVER_ERROR,
                message="Failed to calculate approval metadata",
                errors=[str(e)]
            )

    # Private helper methods for metadata calculation

    def _calculate_approval_status_counts(self, approvals: List[Dict]) -> Dict[str, int]:
        """Calculate counts by approval status."""
        counts = {}
        for approval in approvals:
            status = approval.get('status', 'unknown')
            counts[status] = counts.get(status, 0) + 1
        return counts

    def _format_approval_status_options(self, counts: Dict[str, int]) -> List[Dict[str, Any]]:
        """Format status counts into UI-friendly options."""
        status_labels = {
            'pending': 'Not Started',  # Changed from 'Pending' to be clearer
            'pending_approval': 'Awaiting Approval',
            'in_progress': 'In Progress',
            'approved': 'Approved',
            'rejected': 'Rejected',
            'on_hold': 'On Hold',
            'returned': 'Returned for Revision',
            'delegated': 'Delegated',
            'escalated': 'Escalated',
            'expired': 'Expired',
            'cancelled': 'Cancelled',
            'draft': 'Draft',
            'submitted': 'Submitted',
            'running': 'Processing',
            'completed': 'Completed',
            'failed': 'Failed'
        }

        return [
            {
                "value": status,
                "label": status_labels.get(status, status.title()),
                "count": count
            }
            for status, count in counts.items()
        ]

    def _calculate_category_counts(self, approvals: List[Dict]) -> Dict[str, int]:
        """Calculate counts by proposal category."""
        counts = {}
        for approval in approvals:
            category = approval.get('category', 'unknown')
            counts[category] = counts.get(category, 0) + 1
        return counts

    def _calculate_priority_counts(self, approvals: List[Dict]) -> Dict[str, int]:
        """Calculate counts by proposal priority."""
        counts = {}
        for approval in approvals:
            priority = approval.get('priority', 'medium')
            counts[priority] = counts.get(priority, 0) + 1
        return counts

    def _format_count_options(self, counts: Dict[str, int], field_type: str) -> List[Dict[str, Any]]:
        """Format generic count data into UI options."""
        return [
            {
                "value": value,
                "label": value.title() if value else "Unknown",
                "count": count
            }
            for value, count in counts.items()
        ]

    def _extract_unique_departments(self, approvals: List[Dict]) -> List[str]:
        """Extract unique departments from approvals."""
        departments = set()
        for approval in approvals:
            dept = approval.get('department')
            if dept:
                departments.add(dept)
        return sorted(list(departments))

    async def _get_approver_information(self, approvals: List[Dict]) -> List[Dict[str, Any]]:
        """Get unique approver information with roles."""
        approver_ids = set()
        for approval in approvals:
            approver_id = approval.get('assigned_to_id')
            if approver_id:
                approver_ids.add(approver_id)

        approvers = []
        for approver_id in approver_ids:
            try:
                user_info = await self.user_service.get_user_by_id(UUID(approver_id))
                if user_info:
                    approvers.append({
                        "id": approver_id,
                        "name": f"{user_info.first_name} {user_info.last_name}".strip(),
                        "email": user_info.email,
                        "role": getattr(user_info, 'role', 'User'),
                        "level": 1  # Default level, could be enhanced
                    })
            except Exception as e:
                logger.warning(f"Could not get user info for {approver_id}: {e}")

        return approvers

    def _calculate_amount_range(self, approvals: List[Dict]) -> Dict[str, float]:
        """Calculate min and max amounts from approvals."""
        amounts = []
        for approval in approvals:
            amount = approval.get('amount')
            if amount:
                try:
                    amounts.append(float(amount))
                except (ValueError, TypeError):
                    continue

        if not amounts:
            return {"min": 0, "max": 0}

        return {
            "min": min(amounts),
            "max": max(amounts)
        }

    def _extract_fiscal_years(self, approvals: List[Dict]) -> List[int]:
        """Extract unique fiscal years from approvals."""
        years = set()
        current_year = datetime.now().year

        # Add current and next year as defaults
        years.add(current_year)
        years.add(current_year + 1)

        # Extract from approval data if available
        for approval in approvals:
            submitted_at = approval.get('submitted_at')
            if submitted_at:
                try:
                    if isinstance(submitted_at, str):
                        year = datetime.fromisoformat(submitted_at.replace('Z', '+00:00')).year
                    else:
                        year = submitted_at.year
                    years.add(year)
                except (ValueError, TypeError):
                    continue

        return sorted(list(years))

    def _get_approval_time_ranges(self) -> List[Dict[str, str]]:
        """Get predefined time range options."""
        return [
            {"value": "today", "label": "Today"},
            {"value": "week", "label": "This Week"},
            {"value": "month", "label": "This Month"},
            {"value": "quarter", "label": "This Quarter"},
            {"value": "year", "label": "This Year"},
            {"value": "custom", "label": "Custom Range"}
        ]

    def _get_approval_levels(self) -> List[Dict[str, Any]]:
        """Get standard approval levels."""
        return [
            {"level": 1, "label": "Level 1 - Manager", "role": "manager"},
            {"level": 2, "label": "Level 2 - Director", "role": "director"},
            {"level": 3, "label": "Level 3 - VP", "role": "vp"},
            {"level": 4, "label": "Level 4 - EVP", "role": "evp"},
            {"level": 5, "label": "Level 5 - CEO", "role": "ceo"}
        ]

    def _calculate_workflow_status_counts(self, approvals: List[Dict]) -> List[Dict[str, Any]]:
        """Calculate workflow status counts."""
        counts = {}
        for approval in approvals:
            workflow_status = approval.get('workflow_status', 'unknown')
            counts[workflow_status] = counts.get(workflow_status, 0) + 1

        return [
            {
                "value": status,
                "label": status.title(),
                "count": count
            }
            for status, count in counts.items()
        ]

    def _calculate_approval_summary(
        self,
        approvals: List[Dict],
        status_counts: Dict[str, int]
    ) -> Dict[str, Any]:
        """Calculate summary statistics for approvals."""
        total = len(approvals)
        pending = status_counts.get('pending', 0)
        approved = status_counts.get('approved', 0)
        rejected = status_counts.get('rejected', 0)

        approval_rate = (approved / total * 100) if total > 0 else 0

        # Calculate average approval time (mock for now)
        avg_approval_time = 48  # hours - could be calculated from actual data

        return {
            "total_approvals": total,
            "pending_approvals": pending,
            "approved_approvals": approved,
            "rejected_approvals": rejected,
            "approval_rate": round(approval_rate, 1),
            "avg_approval_time_hours": avg_approval_time
        }
