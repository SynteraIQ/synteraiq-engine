"""
Simple CapEx Workflow Service for MVP

Hardcoded rules, direct execution, no complexity.
Goal: Demo working CapEx approval in 2 days.
"""

from typing import List, Dict, Any, Optional
from decimal import Decimal
from uuid import UUID, uuid4
from datetime import datetime
import logging

from sqlalchemy.ext.asyncio import AsyncSession
from temporalio.client import Client as TemporalClient

from core_platform.entities.finance.capex.capex_proposal import CapexProposal

logger = logging.getLogger(__name__)


class SimpleCapexWorkflow:
    """
    Dead simple CapEx workflow for MVP.
    No complex rules, no versioning, just working approval flow.
    """
    
    def __init__(self, session: AsyncSession, temporal_client: Optional[TemporalClient] = None):
        self.session = session
        self.temporal_client = temporal_client
    
    def get_approval_steps(self, proposal: CapexProposal) -> List[Dict[str, Any]]:
        """
        Simple hardcoded approval matrix.
        
        Rules:
        - < 10K: Manager only
        - 10K-50K: Manager + Dept Head
        - 50K-100K: Manager + Dept Head + Finance
        - 100K-500K: Manager + Dept Head + Finance + CFO
        - > 500K: All above + CEO
        """
        amount = float(proposal.requested_amount)
        steps = []
        
        # Always need manager
        steps.append({
            "id": "manager_approval",
            "name": "Manager Approval",
            "approver_role": "manager",
            "approver_email": f"{proposal.department.lower()}_manager@company.com",
            "timeout_hours": 24,
            "required": True
        })
        
        # Add based on amount thresholds
        if amount >= 10000:
            steps.append({
                "id": "dept_head_approval",
                "name": "Department Head Approval",
                "approver_role": "dept_head",
                "approver_email": f"{proposal.department.lower()}_head@company.com",
                "timeout_hours": 48,
                "required": True
            })
        
        if amount >= 50000:
            steps.append({
                "id": "finance_approval",
                "name": "Finance Review",
                "approver_role": "finance_manager",
                "approver_email": "finance@company.com",
                "timeout_hours": 48,
                "required": True
            })
        
        if amount >= 100000:
            steps.append({
                "id": "cfo_approval",
                "name": "CFO Approval",
                "approver_role": "cfo",
                "approver_email": "cfo@company.com",
                "timeout_hours": 72,
                "required": True
            })
        
        if amount >= 500000:
            steps.append({
                "id": "ceo_approval",
                "name": "CEO Approval",
                "approver_role": "ceo",
                "approver_email": "ceo@company.com",
                "timeout_hours": 96,
                "required": True
            })
        
        return steps
    
    async def submit_for_approval(self, proposal_id: UUID) -> Dict[str, Any]:
        """
        Submit CapEx proposal for approval.
        Creates workflow and starts approval process.
        """
        # Get proposal
        proposal = await self.session.get(CapexProposal, proposal_id)
        if not proposal:
            raise ValueError(f"Proposal {proposal_id} not found")
        
        # Get approval steps
        steps = self.get_approval_steps(proposal)
        
        # Create simple workflow run record (if you have a table for it)
        workflow_run_id = uuid4()
        workflow_data = {
            "id": str(workflow_run_id),
            "proposal_id": str(proposal_id),
            "proposal_number": proposal.proposal_no,
            "amount": float(proposal.requested_amount),
            "department": proposal.department,
            "steps": steps,
            "current_step": 0,
            "status": "running",
            "started_at": datetime.utcnow().isoformat(),
            "created_by": str(proposal.submitted_by) if proposal.submitted_by else "system"
        }
        
        # Update proposal status
        proposal.status = "PENDING_APPROVAL"
        proposal.workflow_state = workflow_data
        
        # If Temporal is configured, start workflow there
        if self.temporal_client:
            try:
                handle = await self.temporal_client.start_workflow(
                    "CapexApprovalWorkflow",
                    workflow_data,
                    id=f"capex-{proposal.proposal_no}-{workflow_run_id}",
                    task_queue="capex-approvals"
                )
                proposal.workflow_instance_id = handle.id
                logger.info(f"Started Temporal workflow {handle.id}")
            except Exception as e:
                logger.error(f"Failed to start Temporal workflow: {e}")
                # Continue anyway for MVP demo
        
        await self.session.commit()
        
        return {
            "workflow_id": str(workflow_run_id),
            "proposal_id": str(proposal_id),
            "status": "submitted",
            "steps": steps,
            "message": f"Proposal {proposal.proposal_no} submitted for approval"
        }
    
    async def approve_step(
        self, 
        proposal_id: UUID, 
        step_id: str,
        approver_id: UUID,
        comments: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Approve a specific step in the workflow.
        """
        # Get proposal
        proposal = await self.session.get(CapexProposal, proposal_id)
        if not proposal:
            raise ValueError(f"Proposal {proposal_id} not found")
        
        workflow_state = proposal.workflow_state or {}
        steps = workflow_state.get("steps", [])
        current_step = workflow_state.get("current_step", 0)
        
        # Find and update the step
        for i, step in enumerate(steps):
            if step["id"] == step_id:
                if i != current_step:
                    return {
                        "error": f"Step {step_id} is not the current step",
                        "current_step": steps[current_step]["id"] if current_step < len(steps) else None
                    }
                
                # Mark as approved
                step["status"] = "approved"
                step["approved_by"] = str(approver_id)
                step["approved_at"] = datetime.utcnow().isoformat()
                step["comments"] = comments
                
                # Move to next step
                workflow_state["current_step"] = current_step + 1
                
                # Check if all steps completed
                if current_step + 1 >= len(steps):
                    workflow_state["status"] = "completed"
                    workflow_state["completed_at"] = datetime.utcnow().isoformat()
                    proposal.status = "APPROVED"
                    proposal.approved_by = approver_id
                    proposal.approved_at = datetime.utcnow()
                    proposal.approval_comments = "All approvals received"
                
                break
        
        # Update proposal
        proposal.workflow_state = workflow_state
        await self.session.commit()
        
        return {
            "proposal_id": str(proposal_id),
            "step_id": step_id,
            "status": "approved",
            "next_step": steps[current_step + 1]["id"] if current_step + 1 < len(steps) else None,
            "workflow_complete": workflow_state.get("status") == "completed"
        }
    
    async def reject_step(
        self,
        proposal_id: UUID,
        step_id: str,
        approver_id: UUID,
        reason: str
    ) -> Dict[str, Any]:
        """
        Reject a proposal at any step.
        """
        # Get proposal
        proposal = await self.session.get(CapexProposal, proposal_id)
        if not proposal:
            raise ValueError(f"Proposal {proposal_id} not found")
        
        workflow_state = proposal.workflow_state or {}
        steps = workflow_state.get("steps", [])
        
        # Find and update the step
        for step in steps:
            if step["id"] == step_id:
                step["status"] = "rejected"
                step["rejected_by"] = str(approver_id)
                step["rejected_at"] = datetime.utcnow().isoformat()
                step["rejection_reason"] = reason
                break
        
        # Update workflow and proposal status
        workflow_state["status"] = "rejected"
        workflow_state["completed_at"] = datetime.utcnow().isoformat()
        proposal.status = "REJECTED"
        proposal.workflow_state = workflow_state
        proposal.approval_comments = f"Rejected: {reason}"
        
        await self.session.commit()
        
        return {
            "proposal_id": str(proposal_id),
            "step_id": step_id,
            "status": "rejected",
            "reason": reason
        }
    
    async def get_pending_approvals(self, approver_email: str) -> List[Dict[str, Any]]:
        """
        Get all pending approvals for an approver.
        Simple query for MVP.
        """
        # Query proposals in PENDING_APPROVAL status
        proposals = await self.session.execute(
            select(CapexProposal).where(
                CapexProposal.status == "PENDING_APPROVAL"
            )
        )
        
        pending = []
        for proposal in proposals.scalars():
            workflow_state = proposal.workflow_state or {}
            steps = workflow_state.get("steps", [])
            current_step_idx = workflow_state.get("current_step", 0)
            
            if current_step_idx < len(steps):
                current_step = steps[current_step_idx]
                if current_step.get("approver_email") == approver_email:
                    pending.append({
                        "proposal_id": str(proposal.id),
                        "proposal_number": proposal.proposal_no,
                        "title": proposal.title,
                        "amount": float(proposal.requested_amount),
                        "department": proposal.department,
                        "submitted_at": proposal.submitted_at.isoformat() if proposal.submitted_at else None,
                        "step_id": current_step["id"],
                        "step_name": current_step["name"]
                    })
        
        return pending


# Simple API usage example
async def quick_demo(session: AsyncSession):
    """
    Quick demo of the simple workflow.
    """
    workflow = SimpleCapexWorkflow(session)
    
    # Create a proposal
    proposal = CapexProposal(
        account_id=uuid4(),
        proposal_no="CPX-2024-001",
        title="New Laptops for Engineering",
        requested_amount=75000,
        requested_currency="USD",
        department="Engineering",
        category="IT Equipment",
        justification="Team expansion requires new equipment"
    )
    session.add(proposal)
    await session.flush()
    
    # Submit for approval
    result = await workflow.submit_for_approval(proposal.id)
    print(f"Submitted: {result}")
    
    # Check pending approvals
    pending = await workflow.get_pending_approvals("engineering_manager@company.com")
    print(f"Pending approvals: {pending}")
    
    # Approve first step
    approval = await workflow.approve_step(
        proposal_id=proposal.id,
        step_id="manager_approval",
        approver_id=uuid4(),
        comments="Approved, necessary for team productivity"
    )
    print(f"Approval result: {approval}")