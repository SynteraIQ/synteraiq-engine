"""
Approval Service

Business logic for managing workflow approvals.
Follows layered architecture: Service orchestrates repositories.
"""
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID
from datetime import datetime
import logging

from sqlalchemy.ext.asyncio import AsyncSession
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus

from core_platform.services.workflow import WorkflowQueryService, WorkflowExecutionService
from core_platform.services.finance.capex.proposal_service import CapExProposalService
from core_platform.services.core.user_service import UserService
from core_platform.services.core.department_service import DepartmentService
from core_platform.services.core.workspace_service import WorkspaceService

logger = logging.getLogger(__name__)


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
        self.workflow_query = WorkflowQueryService(session)
        self.workflow_execution = WorkflowExecutionService(session)
        self.proposal_service = CapExProposalService(session)
        self.user_service = UserService(session)
        self.department_service = DepartmentService(session)
        self.workspace_service = WorkspaceService(session)

    async def get_approval_requests(
        self,
        account_id: UUID,
        user_id: UUID,
        status: Optional[str] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[Dict[str, Any]]:
        """
        Get all approval requests for an account.

        Args:
            account_id: Account UUID
            user_id: User UUID
            status: Optional status filter
            limit: Maximum results
            offset: Pagination offset

        Returns:
            List of approval request dictionaries formatted for frontend
        """
        # This method is now deprecated - use the new finance approval router instead
        return []
    
    async def list_user_approvals(
        self,
        user_id: UUID,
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
            workspace_id: Workspace UUID
            status: Optional status filter
            category: Optional category filter
            limit: Maximum results to return
            offset: Number of results to skip
            
        Returns:
            Dictionary with approvals list and metadata
        """
        try:
            # Get user's account_id from workspace using service
            workspace = await self.workspace_service.get_workspace(workspace_id)
            account_id = workspace.account_id if workspace else None
            
            if not account_id:
                return ServiceResult.success_result(
                    message="No workspace found",
                    data={
                        "approvals": [],
                        "total_count": 0,
                        "has_next": False,
                        "has_prev": False
                    }
                )
            
            # Get user roles and permissions
            user_roles, user_permissions = await self.get_user_roles_and_permissions(user_id, account_id)
            
            # Get proposals using proposal service
            filters = {
                'workspace_id': workspace_id,
                'category': category
            }
            
            # For pending, we need to get multiple statuses separately
            all_proposals = []
            if status == "pending":
                # Get submitted proposals
                filters['status'] = "submitted"
                result1 = await self.proposal_service.list_proposals(**filters)
                # Handle ServiceResult object
                if hasattr(result1, 'data') and result1.data:
                    submitted = result1.data.get('proposals', [])
                elif isinstance(result1, dict):
                    submitted = result1.get('proposals', [])
                else:
                    submitted = []
                
                # Get pending_approval proposals
                filters['status'] = "pending_approval"
                result2 = await self.proposal_service.list_proposals(**filters)
                # Handle ServiceResult object
                if hasattr(result2, 'data') and result2.data:
                    pending = result2.data.get('proposals', [])
                elif isinstance(result2, dict):
                    pending = result2.get('proposals', [])
                else:
                    pending = []
                
                all_proposals = submitted + pending
            else:
                # Apply single status filter
                if status:
                    filters['status'] = status
                
                # Get all proposals from service
                result = await self.proposal_service.list_proposals(**filters)
                # Handle ServiceResult object
                if hasattr(result, 'data') and result.data:
                    all_proposals = result.data.get('proposals', [])
                elif isinstance(result, dict):
                    all_proposals = result.get('proposals', [])
                else:
                    all_proposals = []
            
            # Filter proposals based on user permissions
            visible_proposals = []
            for proposal_data in all_proposals:
                # Extract the actual proposal entity from the enriched data
                if isinstance(proposal_data, dict) and 'proposal' in proposal_data:
                    proposal = proposal_data['proposal']
                    enrichment_data = proposal_data  # Keep enrichment data for later use
                else:
                    proposal = proposal_data  # Fallback for backward compatibility
                    enrichment_data = {}
                
                # Determine current step (simplified logic)
                current_step = "Pending Approval"
                if proposal.status == "approved":
                    current_step = "Completed"
                elif proposal.status == "rejected":
                    current_step = "Rejected"
                
                # Check if user should see this approval
                should_see = await self.should_user_see_approval(
                    proposal, user_roles, user_permissions, current_step, user_id
                )
                
                if should_see:
                    visible_proposals.append({'proposal': proposal, 'enrichment': enrichment_data})
            
            # Apply pagination to visible proposals
            total_count = len(visible_proposals)
            paginated_proposals = visible_proposals[offset:offset + limit]
            
            # Format response with enhanced fields
            formatted_approvals = []
            for proposal_item in paginated_proposals:
                # Extract proposal and enrichment data
                if isinstance(proposal_item, dict):
                    proposal = proposal_item.get('proposal')
                    enrichment = proposal_item.get('enrichment', {})
                else:
                    proposal = proposal_item
                    enrichment = {}
                
                # Get workflow progress information (use enriched data if available)
                if enrichment and 'workflow_progress' in enrichment:
                    workflow_info = enrichment['workflow_progress'] or {}
                else:
                    workflow_info = await self._get_workflow_info(proposal)
                
                # Get user information (use enriched data if available)
                if enrichment and 'requester_name' in enrichment:
                    user_info = {
                        "name": enrichment.get('requester_name') or enrichment.get('submitter_name'),
                        "email": None  # Email not in enrichment data
                    }
                else:
                    user_info = await self._get_user_info(proposal.created_by if hasattr(proposal, 'created_by') else None)
                
                # Get department information (use enriched data if available)
                if enrichment and 'department_name' in enrichment:
                    department_info = {"name": enrichment.get('department_name')}
                else:
                    department_info = await self._get_department_info(proposal.department_id if hasattr(proposal, 'department_id') else None)
                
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
                    "tat_metrics": None  # TODO: Calculate TAT metrics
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
            # Parse step_id as UUID
            if step_id.startswith("STEP-"):
                # Legacy format, extract proposal ID
                proposal_id = UUID(step_id.replace("STEP-", ""))
                logger.info(f"Extracted proposal_id: {proposal_id}")

                # Get proposal using service
                proposal_result = await self.proposal_service.get_proposal_by_id(proposal_id)
                logger.info(f"Got proposal_result type: {type(proposal_result)}, has status: {hasattr(proposal_result, 'status')}")
                
                # Handle ServiceResult return type
                if hasattr(proposal_result, 'status'):
                    # It's a ServiceResult
                    logger.info(f"ServiceResult status: {proposal_result.status}")
                    if proposal_result.status != ServiceResultStatus.SUCCESS:
                        logger.warning(f"Failed to get proposal: {proposal_result.message}")
                        return ServiceResult.error_result(
                            message="Failed to get proposal",
                            errors=getattr(proposal_result, 'errors', None) or ["Proposal not found"]
                        )
                    proposal = proposal_result.data
                    logger.info(f"Got proposal from ServiceResult.data")
                else:
                    # Direct entity return
                    logger.info(f"Got direct entity, type: {type(proposal_result)}")
                    proposal = proposal_result

                logger.info(f"Checking proposal: id={proposal.id if proposal else 'None'}, workflow_run_id={proposal.workflow_run_id if proposal else 'N/A'}")
                if not proposal or not proposal.workflow_run_id:
                    logger.warning(f"No active workflow: proposal={proposal is not None}, workflow_run_id={proposal.workflow_run_id if proposal else None}")
                    return ServiceResult.error_result(
                        message="No active workflow found",
                        errors=["Proposal has no associated workflow"]
                    )

                # Get current approval step
                step_run = await self.workflow_query.get_current_approval_step(
                    proposal.workflow_run_id,
                    proposal.account_id
                )

                if not step_run:
                    return ServiceResult.error_result(
                        message="No pending approval step found",
                        errors=["No pending approval step available"]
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

                account_id = step_run.account_id

            # Update step with approval decision
            updated_step = await self.workflow_query.update_step_decision(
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
                    all_steps = await self.workflow_query.get_step_runs_for_workflow(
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

                return ServiceResult.success_result(
                    message="Approved successfully",
                    data={
                        "step_id": str(updated_step.id),
                        "workflow_run_id": str(updated_step.workflow_run_id)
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

    async def reject_step(
        self,
        step_id: str,
        user_id: UUID,
        reason: str
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Reject a workflow step.

        Args:
            step_id: Step ID or Step Run ID
            user_id: User rejecting
            reason: Rejection reason

        Returns:
            Updated approval information
        """
        try:
            # Parse step_id as UUID
            if step_id.startswith("STEP-"):
                # Legacy format, extract proposal ID
                proposal_id = UUID(step_id.replace("STEP-", ""))

                # Get proposal using service
                proposal_result = await self.proposal_service.get_proposal_by_id(proposal_id)
                
                # Handle ServiceResult return type
                if hasattr(proposal_result, 'status'):
                    # It's a ServiceResult
                    if proposal_result.status != ServiceResultStatus.SUCCESS:
                        return ServiceResult.error_result(
                            message="Failed to get proposal",
                            errors=getattr(proposal_result, 'errors', None) or ["Proposal not found"]
                        )
                    proposal = proposal_result.data
                else:
                    # Direct entity return
                    proposal = proposal_result

                if not proposal or not proposal.workflow_run_id:
                    return ServiceResult.error_result(
                        message="No active workflow found",
                        errors=["Proposal has no associated workflow"]
                    )

                # Get current approval step
                step_run = await self.workflow_query.get_current_approval_step(
                    proposal.workflow_run_id,
                    proposal.account_id
                )

                if not step_run:
                    return ServiceResult.error_result(
                        message="No pending approval step found",
                        errors=["No pending approval step available"]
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

                account_id = step_run.account_id

            # Update step with rejection decision
            updated_step = await self.workflow_query.update_step_decision(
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

                return ServiceResult.success_result(
                    message="Rejected successfully",
                    data={
                        "step_id": str(updated_step.id),
                        "workflow_run_id": str(updated_step.workflow_run_id)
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
        proposal,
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
            # Admin users can see all approvals for audit purposes
            if any(role in ['super-admin', 'admin', 'spg_admin', 'it_admin'] for role in user_roles):
                return True
            
            # If user has capex approval permissions, they can see all
            if "capex.approve" in user_permissions:
                return True
            
            # Get proposal amount to determine approval level required
            proposal_amount = float(proposal.amount) * 100000  # Convert from Lacs to actual amount
            
            # Map current step name to required role
            step_to_role_mapping = {
                "GM Approval": "gm",
                "General Manager Approval": "gm", 
                "VP Approval": "vp",
                "Vice President Approval": "vp",
                "EVP Approval": "evp", 
                "Executive Vice President Approval": "evp",
                "Deputy CEO Approval": "deputy_ceo",
                "CEO Approval": "ceo",
                "Final Approval": "ceo" if proposal_amount > 2000000 else "deputy_ceo"  # >20L goes to CEO
            }
            
            # Check if the current step matches any of the user's roles
            required_role = None
            for step_pattern, role in step_to_role_mapping.items():
                if step_pattern.lower() in current_step_name.lower():
                    required_role = role
                    break
            
            # If we found a matching role requirement
            if required_role:
                if required_role in user_roles:
                    logger.info(f"User {user_id} ({user_roles}) can see proposal {proposal.id} at step '{current_step_name}' (requires {required_role})")
                    return True
                else:
                    logger.debug(f"User {user_id} ({user_roles}) cannot see proposal {proposal.id} at step '{current_step_name}' (requires {required_role})")
                    return False
            
            # For proposals at stages we don't recognize, check general approval authority
            approver_roles = ['gm', 'vp', 'evp', 'deputy_ceo', 'ceo', 'finance-manager', 'approver']
            if any(role in approver_roles for role in user_roles):
                # Show to approvers if it's in a pending state
                if proposal.status in ["submitted", "pending_approval"]:
                    logger.info(f"User {user_id} ({user_roles}) can see proposal {proposal.id} - general approver authority")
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
    
    async def _get_workflow_info(self, proposal) -> Dict[str, Any]:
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
            from core_platform.services.workflow.execution_service import WorkflowExecutionService
            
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
    
    async def _get_department_info(self, department_id: Optional[UUID]) -> Dict[str, str]:
        """Get department information using service."""
        if not department_id:
            return {"name": None}
        
        try:
            department = await self.department_service.get_department(department_id)
            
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
        
        Args:
            user_id: User UUID
            account_id: Account UUID
            
        Returns:
            Tuple of (user_roles, user_permissions)
        """
        try:
            from core_platform.repositories.core.user_role import UserRoleRepository
            
            user_role_repo = UserRoleRepository(self.session)
            
            # Get user's roles directly
            roles = await user_role_repo.get_user_roles(user_id, account_id=account_id)
            user_roles = []
            user_permissions = []
            
            for role in roles:
                user_roles.append(role.slug)
                # Get permissions for this role
                if hasattr(role, 'role_permissions'):
                    for rp in role.role_permissions:
                        if rp.permission and rp.permission.key not in user_permissions:
                            user_permissions.append(rp.permission.key)
            
            return user_roles, user_permissions
            
        except Exception as e:
            logger.error(f"Error getting user roles and permissions: {e}")
            return [], []

    def _get_mock_approvals_with_workflows(self) -> List[Dict[str, Any]]:
        """
        Get mock approval data with complete workflow information.

        Returns:
            List of mock approval dictionaries with workflow steps
        """
        now = datetime.utcnow()

        return [
            {
                "id": "REQ-001",
                "proposal_name": "Cloud Infrastructure Upgrade",
                "requester_name": "Test User",
                "requester_email": "test@example.com",
                "amount": 450000,
                "status": "pending",
                "created_at": now.isoformat(),
                "updated_at": now.isoformat(),
                "description": "Upgrade cloud infrastructure for better performance and scalability",
                "department": "IT",
                "priority": "high",
                "due_date": now.isoformat(),
                "current_step": 2,
                "total_steps": 3,
                "workflow_run_id": "WF-REQ-001",
                "step_run_id": "STEP-REQ-001",
                "step_name": "Finance Review",
                "approval_workflow": {
                    "workflow_id": "WF-REQ-001",
                    "total_steps": 3,
                    "current_step": 2,
                    "status": "in_progress",
                    "auto_approved": False,
                    "started_at": now.isoformat(),
                    "expected_completion": now.isoformat(),
                    "completed_at": None,
                    "steps": [
                        {
                            "step_number": 1,
                            "name": "Manager Review",
                            "approval_level": "Level 1",
                            "status": "completed",
                            "required_approvers": 1,
                            "approvers": [
                                {
                                    "id": "mgr-1",
                                    "name": "John Manager",
                                    "role": "Department Manager",
                                    "email": "manager@example.com"
                                }
                            ],
                            "decisions": [
                                {
                                    "approver_id": "mgr-1",
                                    "approver_name": "John Manager",
                                    "decision": "approved",
                                    "decided_at": now.isoformat(),
                                    "comments": "Approved for business need",
                                    "approved_amount": 450000
                                }
                            ],
                            "timeout_hours": 48,
                            "started_at": now.isoformat(),
                            "completed_at": now.isoformat()
                        },
                        {
                            "step_number": 2,
                            "name": "Finance Review",
                            "approval_level": "Level 2",
                            "status": "in_progress",
                            "required_approvers": 1,
                            "approvers": [
                                {
                                    "id": "fin-1",
                                    "name": "Sarah Finance",
                                    "role": "Finance Director",
                                    "email": "finance@example.com"
                                }
                            ],
                            "decisions": [],
                            "timeout_hours": 72,
                            "started_at": now.isoformat(),
                            "completed_at": None
                        },
                        {
                            "step_number": 3,
                            "name": "Executive Approval",
                            "approval_level": "Level 3",
                            "status": "pending",
                            "required_approvers": 1,
                            "approvers": [
                                {
                                    "id": "exec-1",
                                    "name": "Mike Executive",
                                    "role": "VP Operations",
                                    "email": "executive@example.com"
                                }
                            ],
                            "decisions": [],
                            "timeout_hours": 120,
                            "started_at": None,
                            "completed_at": None
                        }
                    ]
                }
            },
            {
                "id": "REQ-002",
                "proposal_name": "Manufacturing Equipment",
                "requester_name": "Test User",
                "requester_email": "test@example.com",
                "amount": 350000,
                "status": "approved",
                "created_at": now.isoformat(),
                "updated_at": now.isoformat(),
                "description": "New manufacturing equipment for increased production capacity",
                "department": "Operations",
                "priority": "medium",
                "due_date": now.isoformat(),
                "current_step": 3,
                "total_steps": 3,
                "workflow_run_id": "WF-REQ-002",
                "step_run_id": "STEP-REQ-002",
                "step_name": "Executive Approval",
                "approval_workflow": {
                    "workflow_id": "WF-REQ-002",
                    "total_steps": 3,
                    "current_step": 3,
                    "status": "completed",
                    "auto_approved": False,
                    "started_at": now.isoformat(),
                    "expected_completion": now.isoformat(),
                    "completed_at": now.isoformat(),
                    "steps": [
                        {
                            "step_number": 1,
                            "name": "Manager Review",
                            "approval_level": "Level 1",
                            "status": "completed",
                            "required_approvers": 1,
                            "approvers": [
                                {
                                    "id": "mgr-1",
                                    "name": "Alice Manager",
                                    "role": "Operations Manager",
                                    "email": "alice@example.com"
                                }
                            ],
                            "decisions": [
                                {
                                    "approver_id": "mgr-1",
                                    "approver_name": "Alice Manager",
                                    "decision": "approved",
                                    "decided_at": now.isoformat(),
                                    "comments": "Equipment upgrade needed",
                                    "approved_amount": 350000
                                }
                            ],
                            "timeout_hours": 48,
                            "started_at": now.isoformat(),
                            "completed_at": now.isoformat()
                        },
                        {
                            "step_number": 2,
                            "name": "Finance Review",
                            "approval_level": "Level 2",
                            "status": "completed",
                            "required_approvers": 1,
                            "approvers": [
                                {
                                    "id": "fin-1",
                                    "name": "Bob Finance",
                                    "role": "Finance Director",
                                    "email": "bob@example.com"
                                }
                            ],
                            "decisions": [
                                {
                                    "approver_id": "fin-1",
                                    "approver_name": "Bob Finance",
                                    "decision": "approved",
                                    "decided_at": now.isoformat(),
                                    "comments": "Budget approved",
                                    "approved_amount": 350000
                                }
                            ],
                            "timeout_hours": 72,
                            "started_at": now.isoformat(),
                            "completed_at": now.isoformat()
                        },
                        {
                            "step_number": 3,
                            "name": "Executive Approval",
                            "approval_level": "Level 3",
                            "status": "completed",
                            "required_approvers": 1,
                            "approvers": [
                                {
                                    "id": "exec-1",
                                    "name": "Carol Executive",
                                    "role": "VP Operations",
                                    "email": "carol@example.com"
                                }
                            ],
                            "decisions": [
                                {
                                    "approver_id": "exec-1",
                                    "approver_name": "Carol Executive",
                                    "decision": "approved",
                                    "decided_at": now.isoformat(),
                                    "comments": "Final approval granted",
                                    "approved_amount": 350000
                                }
                            ],
                            "timeout_hours": 120,
                            "started_at": now.isoformat(),
                            "completed_at": now.isoformat()
                        }
                    ]
                }
            }
        ]

    # ========== High-Level Approval Methods ==========
    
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
            # Use existing get_approval_requests method
            approvals = await self.get_approval_requests(
                account_id=account_id,
                user_id=user_id, 
                status=status or "pending",
                limit=limit,
                offset=offset
            )
            
            # Calculate pagination
            total_count = len(approvals)  # For now, simple count
            has_next = len(approvals) == limit  # If we got full page, assume more exist
            has_prev = offset > 0
            
            return ServiceResult.success_result(
                message=f"Found {len(approvals)} pending approvals",
                data={
                    "approvals": approvals,
                    "total_count": total_count,
                    "has_next": has_next,
                    "has_prev": has_prev,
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
            # Get proposal
            proposal_result = await self.proposal_service.get_proposal_by_id(proposal_id)
            
            # Handle ServiceResult return type
            if hasattr(proposal_result, 'status'):
                # It's a ServiceResult
                if proposal_result.status != ServiceResultStatus.SUCCESS:
                    return ServiceResult.error_result(
                        message="Proposal not found",
                        errors=getattr(proposal_result, 'errors', None) or ["Proposal does not exist"]
                    )
                proposal = proposal_result.data
            else:
                # Direct entity return
                proposal = proposal_result
            
            if not proposal:
                return ServiceResult.error_result(
                    message="Proposal not found",
                    errors=["Proposal does not exist"]
                )
            
            # Get workflow info
            workflow_info = await self._get_workflow_info(proposal)
            
            # Get user permissions
            can_approve = await self.should_user_see_approval(
                proposal_id, user_id, account_id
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
            # Get proposal first
            proposal_result = await self.proposal_service.get_proposal_by_id(proposal_id)
            
            # Handle ServiceResult return type
            if hasattr(proposal_result, 'status'):
                # It's a ServiceResult
                if proposal_result.status != ServiceResultStatus.SUCCESS:
                    return ServiceResult.error_result(
                        message="Proposal not found",
                        errors=getattr(proposal_result, 'errors', None) or ["Proposal does not exist"]
                    )
                proposal = proposal_result.data
            else:
                # Direct entity return
                proposal = proposal_result
            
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
