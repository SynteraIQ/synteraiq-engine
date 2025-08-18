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
from sqlalchemy import select, and_

from core_platform.entities.core.workflow import WorkflowRun, StepRun
from core_platform.entities.finance import CapExProposal, ProposalStatus
from core_platform.repositories.workflow import WorkflowRunRepository, StepRunRepository
from core_platform.services.workflow.workflow_query_service import WorkflowQueryService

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
        logger.info(f"[APPROVAL] Getting approval requests: account={account_id}, user={user_id}, status={status}")
        # This method is now deprecated - use the new finance approval router instead
        logger.info(f"[APPROVAL] Method deprecated - returning empty list")
        return []
    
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
        logger.info(f"[APPROVAL] Approving step: step_id={step_id}, user={user_id}")
        logger.info(f"[APPROVAL] Comment: {comment[:100] if comment else 'None'}{'...' if comment and len(comment) > 100 else ''}")
        
        try:
            # Parse step_id as UUID
            if step_id.startswith("STEP-"):
                # Legacy format, extract proposal ID
                proposal_id = UUID(step_id.replace("STEP-", ""))
                
                # Get proposal to find workflow run
                stmt = select(CapExProposal).where(CapExProposal.id == proposal_id)
                result = await self.session.execute(stmt)
                proposal = result.scalar_one_or_none()
                
                if not proposal or not proposal.workflow_instance_id:
                    return {"success": False, "message": "No active workflow found"}
                
                # Get current approval step
                step_run = await self.workflow_query.get_current_approval_step(
                    proposal.workflow_instance_id,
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
                if workflow_run and workflow_run.target_type == "CapexProposal":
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
                            CapExProposal.id == workflow_run.target_id
                        )
                        result = await self.session.execute(stmt)
                        proposal = result.scalar_one_or_none()
                        
                        if proposal:
                            proposal.status = ProposalStatus.APPROVED.value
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
                
                if not proposal or not proposal.workflow_instance_id:
                    return {"success": False, "message": "No active workflow found"}
                
                # Get current approval step
                step_run = await self.workflow_query.get_current_approval_step(
                    proposal.workflow_instance_id,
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
                if workflow_run and workflow_run.target_type == "CapexProposal":
                    stmt = select(CapExProposal).where(
                        CapExProposal.id == workflow_run.target_id
                    )
                    result = await self.session.execute(stmt)
                    proposal = result.scalar_one_or_none()
                    
                    if proposal:
                        proposal.status = ProposalStatus.REJECTED.value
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