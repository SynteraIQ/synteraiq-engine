"""
Simple CapEx Router for MVP

Quick and simple endpoints for CapEx approval demo.
No complex validation, just working endpoints.
"""

from typing import List, Optional
from uuid import UUID
from decimal import Decimal
from datetime import datetime
from pydantic import BaseModel

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies import get_db_session, get_current_user, CurrentUser
from core_platform.services.simple_capex_workflow import SimpleCapexWorkflow
from core_platform.services.capex_rule_evaluator import CapexRuleEvaluator
from assistants.finance.services.capex_proposal_service import CapExProposalService
from core_platform.entities.finance.capex.capex_proposal import CapexProposal
from core_platform.entities.core.workflow_types import WorkflowTemplate
from core_platform.data_layer.workflow_repository import WorkflowRepository


router = APIRouter(
    prefix="/api/v1/capex/simple",
    tags=["capex-simple"]
)


# Simple request/response models
class SubmitCapexRequest(BaseModel):
    proposal_number: str
    title: str
    description: Optional[str] = None
    amount: Decimal
    currency: str = "USD"
    department: str
    category: str = "general"
    justification: str
    

class ApprovalRequest(BaseModel):
    step_id: str
    comments: Optional[str] = None
    

class RejectionRequest(BaseModel):
    step_id: str
    reason: str


@router.post("/submit")
async def submit_capex_proposal(
    request: SubmitCapexRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session)
):
    """
    Submit a new CapEx proposal for approval.
    Uses rule-based workflow generation for dynamic approvals.
    """
    try:
        # Use service layer for proposal creation
        proposal_service = CapExProposalService(session)
        
        # Get or create CapEx workflow template
        workflow_repo = WorkflowRepository(WorkflowTemplate, session)
        templates = await workflow_repo.filter(
            account_id=current_user.account_id,
            slug="capex-approval-template"
        )
        
        if not templates:
            # Create default CapEx template if it doesn't exist
            template = WorkflowTemplate(
                account_id=current_user.account_id,
                slug="capex-approval-template",
                name="CapEx Approval Template",
                description="Template for CapEx proposal approvals",
                domain="finance",
                category="capex",
                template_schema={
                    "base_steps": [],
                    "customizable": True,
                    "rule_based": True
                },
                created_by=current_user.id
            )
            session.add(template)
            await session.flush()
        else:
            template = templates[0]
        
        # Create proposal using service
        proposal_data = {
            "proposal_no": request.proposal_number,
            "title": request.title,
            "description": request.description,
            "requested_amount": request.amount,
            "requested_currency": request.currency,
            "department": request.department,
            "category": request.category,
            "justification": request.justification,
            "workflow_template_id": template.id,
            "submitted_by": current_user.id,
            "submitted_at": datetime.utcnow()
        }
        
        proposal = await proposal_service.create_proposal(
            account_id=current_user.account_id,
            workspace_id=current_user.workspace_id,
            data=proposal_data
        )
        
        # Evaluate rules and generate workflow definition
        rule_evaluator = CapexRuleEvaluator(session)
        
        proposal_context = {
            "amount": float(request.amount),
            "department": request.department,
            "category": request.category,
            "proposal_number": request.proposal_number
        }
        
        # Generate workflow definition from template + rules
        workflow_definition = await rule_evaluator.generate_workflow_definition(
            template_id=template.id,
            proposal_data=proposal_context,
            account_id=current_user.account_id,
            user_id=current_user.id
        )
        
        # Update proposal with workflow definition
        proposal.workflow_definition_id = workflow_definition.id
        
        # Start workflow execution
        workflow = SimpleCapexWorkflow(session)
        result = await workflow.submit_for_approval(proposal.id)
        
        # Add workflow metadata
        result["workflow_definition_id"] = str(workflow_definition.id)
        result["rules_applied"] = workflow_definition.metadata.get("rules_applied", [])
        
        await session.commit()
        
        return {
            "success": True,
            "proposal_id": str(proposal.id),
            "proposal_number": proposal.proposal_no,
            "workflow": result,
            "message": f"Proposal {proposal.proposal_no} submitted with rule-based workflow"
        }
        
    except Exception as e:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.get("/proposals/{proposal_id}")
async def get_proposal_status(
    proposal_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session)
):
    """Get proposal status with workflow state."""
    proposal = await session.get(CapexProposal, proposal_id)
    
    if not proposal:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Proposal not found"
        )
    
    # Check access
    if proposal.account_id != current_user.account_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied"
        )
    
    workflow_state = proposal.workflow_state or {}
    steps = workflow_state.get("steps", [])
    current_step_idx = workflow_state.get("current_step", 0)
    
    return {
        "proposal_id": str(proposal.id),
        "proposal_number": proposal.proposal_no,
        "title": proposal.title,
        "amount": float(proposal.requested_amount),
        "status": proposal.status,
        "workflow_status": workflow_state.get("status", "not_started"),
        "current_step": steps[current_step_idx] if current_step_idx < len(steps) else None,
        "completed_steps": steps[:current_step_idx],
        "pending_steps": steps[current_step_idx:],
        "submitted_at": proposal.submitted_at.isoformat() if proposal.submitted_at else None,
        "approved_at": proposal.approved_at.isoformat() if proposal.approved_at else None
    }


@router.post("/proposals/{proposal_id}/approve")
async def approve_proposal_step(
    proposal_id: UUID,
    request: ApprovalRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session)
):
    """Approve current step of the proposal."""
    try:
        workflow = SimpleCapexWorkflow(session)
        result = await workflow.approve_step(
            proposal_id=proposal_id,
            step_id=request.step_id,
            approver_id=current_user.id,
            comments=request.comments
        )
        
        return {
            "success": True,
            **result
        }
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.post("/proposals/{proposal_id}/reject")
async def reject_proposal(
    proposal_id: UUID,
    request: RejectionRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session)
):
    """Reject the proposal."""
    try:
        workflow = SimpleCapexWorkflow(session)
        result = await workflow.reject_step(
            proposal_id=proposal_id,
            step_id=request.step_id,
            approver_id=current_user.id,
            reason=request.reason
        )
        
        return {
            "success": True,
            **result
        }
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.get("/my-approvals")
async def get_my_pending_approvals(
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session)
):
    """Get all pending approvals for current user."""
    workflow = SimpleCapexWorkflow(session)
    
    # For MVP, use email from current user
    # In production, would look up based on role
    pending = await workflow.get_pending_approvals(current_user.email)
    
    return {
        "count": len(pending),
        "approvals": pending
    }


@router.get("/test-flow")
async def test_approval_flow():
    """
    Quick test endpoint to verify the flow works.
    Returns the approval matrix for different amounts.
    """
    workflow = SimpleCapexWorkflow(None, None)
    
    test_cases = [
        {"amount": 5000, "department": "IT"},
        {"amount": 25000, "department": "Engineering"},
        {"amount": 75000, "department": "Marketing"},
        {"amount": 250000, "department": "Operations"},
        {"amount": 750000, "department": "Executive"}
    ]
    
    results = []
    for case in test_cases:
        # Create dummy proposal
        proposal = type('obj', (object,), {
            'requested_amount': case['amount'],
            'department': case['department']
        })()
        
        steps = workflow.get_approval_steps(proposal)
        results.append({
            "amount": case['amount'],
            "department": case['department'],
            "approval_steps": [s['name'] for s in steps],
            "total_steps": len(steps)
        })
    
    return {
        "test_results": results,
        "rules": {
            "< 10K": "Manager only",
            "10K-50K": "Manager + Dept Head",
            "50K-100K": "Manager + Dept Head + Finance",
            "100K-500K": "Manager + Dept Head + Finance + CFO",
            "> 500K": "All above + CEO"
        }
    }