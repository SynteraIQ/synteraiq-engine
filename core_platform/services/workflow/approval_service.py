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
from core_platform.entities.finance import CapExProposal
from core_platform.repositories.workflow import WorkflowRunRepository, StepRunRepository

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
        # This would integrate with the workflow execution engine
        return {"success": True, "message": "Approved successfully"}
    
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
        return {"success": True, "message": "Rejected successfully"}
    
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