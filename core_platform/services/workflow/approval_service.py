"""
Approval Service

Business logic for managing workflow approvals.
Follows layered architecture: Service orchestrates repositories.
"""
from typing import List, Optional, Dict, Any
from uuid import UUID
from datetime import datetime
import logging

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from core_platform.entities.workflow import StepRun
from core_platform.entities.finance import CapExProposal
from core_platform.constants import PROPOSAL_STATUS_APPROVED, PROPOSAL_STATUS_REJECTED
from core_platform.repositories.workflow import WorkflowRunRepository, StepRunRepository
from core_platform.services.workflow.query_service import WorkflowQueryService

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
        self.workflow_run_repo = WorkflowRunRepository(session)
        self.step_run_repo = StepRunRepository(session)
        self.workflow_query = WorkflowQueryService(session)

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
    ) -> Dict[str, Any]:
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
            # Get user's account_id from workspace  
            from core_platform.entities.core.workspace import Workspace
            stmt = select(Workspace.account_id).where(Workspace.id == workspace_id)
            result = await self.session.execute(stmt)
            account_id = result.scalar_one_or_none()
            
            if not account_id:
                return {
                    "approvals": [],
                    "total_count": 0,
                    "has_next": False,
                    "has_prev": False
                }
            
            # Get user roles and permissions
            user_roles, user_permissions = await self.get_user_roles_and_permissions(user_id, account_id)
            
            # Query for CapEx proposals that need approval
            from core_platform.entities.finance.capex.capex_proposal import CapExProposal
            
            # Base query for proposals in this workspace
            base_query = select(CapExProposal).where(
                CapExProposal.workspace_id == workspace_id,
                CapExProposal.deleted_at.is_(None)
            )
            
            # Apply status filter
            if status:
                if status == "pending":
                    base_query = base_query.where(
                        CapExProposal.status.in_(["submitted", "pending_approval"])
                    )
                elif status == "approved":
                    base_query = base_query.where(CapExProposal.status == "approved")
                elif status == "rejected":
                    base_query = base_query.where(CapExProposal.status == "rejected")
            
            # Apply category filter
            if category:
                base_query = base_query.where(CapExProposal.category == category)
            
            # Get total count for pagination
            total_result = await self.session.execute(base_query)
            all_proposals = total_result.scalars().all()
            
            # Filter proposals based on user permissions
            visible_proposals = []
            for proposal in all_proposals:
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
                    visible_proposals.append(proposal)
            
            # Apply pagination to visible proposals
            total_count = len(visible_proposals)
            paginated_proposals = visible_proposals[offset:offset + limit]
            
            # Format response
            formatted_approvals = []
            for proposal in paginated_proposals:
                approval_data = {
                    "id": str(proposal.id),
                    "proposal_id": str(proposal.id),
                    "proposal_no": proposal.proposal_no,
                    "name": proposal.name,
                    "description": proposal.description,
                    "amount": float(proposal.amount) if proposal.amount else 0.0,
                    "category": proposal.category,
                    "status": proposal.status,
                    "priority": proposal.priority,
                    "created_at": proposal.created_at.isoformat() if proposal.created_at else None,
                    "submitted_at": proposal.submitted_at.isoformat() if proposal.submitted_at else None,
                    "workflow_run_id": str(proposal.workflow_run_id) if proposal.workflow_run_id else None,
                    "current_step": "Pending Approval" if proposal.status in ["submitted", "pending_approval"] else proposal.status.title(),
                    "requester_name": "Unknown",  # TODO: Get from user lookup
                    "department": "Unknown"  # TODO: Get from department lookup
                }
                formatted_approvals.append(approval_data)
            
            return {
                "approvals": formatted_approvals,
                "total_count": total_count,
                "has_next": offset + limit < total_count,
                "has_prev": offset > 0
            }
            
        except Exception as e:
            logger.error(f"Error listing user approvals: {e}")
            return {
                "approvals": [],
                "total_count": 0,
                "has_next": False,
                "has_prev": False
            }

    async def approve_step(
        self,
        step_id: str,
        user_id: UUID,
        comment: Optional[str] = None
    ) -> Dict[str, Any]:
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
            # Parse step_id as UUID
            if step_id.startswith("STEP-"):
                # Legacy format, extract proposal ID
                proposal_id = UUID(step_id.replace("STEP-", ""))

                # Get proposal to find workflow run
                stmt = select(CapExProposal).where(CapExProposal.id == proposal_id)
                result = await self.session.execute(stmt)
                proposal = result.scalar_one_or_none()

                if not proposal or not proposal.workflow_run_id:
                    return {"success": False, "message": "No active workflow found"}

                # Get current approval step
                step_run = await self.workflow_query.get_current_approval_step(
                    proposal.workflow_run_id,
                    proposal.account_id
                )

                if not step_run:
                    return {"success": False, "message": "No pending approval step found"}

                step_run_id = step_run.id
                account_id = proposal.account_id
            else:
                # Real step run ID
                step_run_id = UUID(step_id)

                # Get step run to get account ID
                stmt = select(StepRun).where(StepRun.id == step_run_id)
                result = await self.session.execute(stmt)
                step_run = result.scalar_one_or_none()

                if not step_run:
                    return {"success": False, "message": "Step not found"}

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
                        # Update proposal status to approved
                        stmt = select(CapExProposal).where(
                            CapExProposal.id == workflow_run.entity_id
                        )
                        result = await self.session.execute(stmt)
                        proposal = result.scalar_one_or_none()

                        if proposal:
                            proposal.status = PROPOSAL_STATUS_APPROVED
                            proposal.approved_by = user_id
                            proposal.approved_at = datetime.utcnow()
                            proposal.approval_notes = comment
                            await self.session.commit()

                return {
                    "success": True,
                    "message": "Approved successfully",
                    "step_id": str(updated_step.id),
                    "workflow_run_id": str(updated_step.workflow_run_id)
                }
            else:
                return {"success": False, "message": "Failed to update step"}

        except Exception as e:
            logger.error(f"Error approving step {step_id}: {e}")
            return {"success": False, "message": str(e)}

    async def reject_step(
        self,
        step_id: str,
        user_id: UUID,
        reason: str
    ) -> Dict[str, Any]:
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

                # Get proposal to find workflow run
                stmt = select(CapExProposal).where(CapExProposal.id == proposal_id)
                result = await self.session.execute(stmt)
                proposal = result.scalar_one_or_none()

                if not proposal or not proposal.workflow_run_id:
                    return {"success": False, "message": "No active workflow found"}

                # Get current approval step
                step_run = await self.workflow_query.get_current_approval_step(
                    proposal.workflow_run_id,
                    proposal.account_id
                )

                if not step_run:
                    return {"success": False, "message": "No pending approval step found"}

                step_run_id = step_run.id
                account_id = proposal.account_id
            else:
                # Real step run ID
                step_run_id = UUID(step_id)

                # Get step run to get account ID
                stmt = select(StepRun).where(StepRun.id == step_run_id)
                result = await self.session.execute(stmt)
                step_run = result.scalar_one_or_none()

                if not step_run:
                    return {"success": False, "message": "Step not found"}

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
                    stmt = select(CapExProposal).where(
                        CapExProposal.id == workflow_run.entity_id
                    )
                    result = await self.session.execute(stmt)
                    proposal = result.scalar_one_or_none()

                    if proposal:
                        proposal.status = PROPOSAL_STATUS_REJECTED
                        proposal.rejection_reason = reason
                        proposal.workflow_state = proposal.workflow_state or {}
                        proposal.workflow_state['rejected_by'] = str(user_id)
                        proposal.workflow_state['rejected_at'] = datetime.utcnow().isoformat()
                        await self.session.commit()

                return {
                    "success": True,
                    "message": "Rejected successfully",
                    "step_id": str(updated_step.id),
                    "workflow_run_id": str(updated_step.workflow_run_id)
                }
            else:
                return {"success": False, "message": "Failed to update step"}

        except Exception as e:
            logger.error(f"Error rejecting step {step_id}: {e}")
            return {"success": False, "message": str(e)}
    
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
    
    async def get_user_roles_and_permissions(self, user_id: UUID, account_id: UUID) -> tuple[List[str], List[str]]:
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
