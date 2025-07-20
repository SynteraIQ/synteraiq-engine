"""
CapEx Workflow API Endpoints

API endpoints for managing CapEx approval workflows using Temporal.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import Dict, List, Optional, Any
from uuid import UUID

from ..db.database import get_db
from ..services.capex_workflow_service import CapExWorkflowService
from ..models.capex import CapExProposal
from ..schemas.capex import CapExProposalResponse
from ..dependencies import get_current_user

router = APIRouter(prefix="/capex/workflow", tags=["CapEx Workflow"])


@router.post("/start/{proposal_id}")
async def start_approval_workflow(
    proposal_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
) -> Dict[str, Any]:
    """Start an approval workflow for a CapEx proposal"""
    try:
        # Get the proposal
        proposal = db.query(CapExProposal).filter(CapExProposal.id == proposal_id).first()
        if not proposal:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="CapEx proposal not found"
            )
        
        # Check if workflow already exists
        if proposal.workflow_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Workflow already exists for this proposal"
            )
        
        # Create workflow service and start workflow
        workflow_service = CapExWorkflowService(db)
        result = await workflow_service.start_approval_workflow(proposal)
        
        return {
            "message": "Approval workflow started successfully",
            "data": result
        }
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to start approval workflow: {str(e)}"
        )


@router.get("/status/{workflow_id}")
async def get_workflow_status(
    workflow_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get the status of a workflow"""
    try:
        workflow_service = CapExWorkflowService(db)
        status_data = await workflow_service.get_workflow_status(workflow_id)
        
        return {
            "message": "Workflow status retrieved successfully",
            "data": status_data
        }
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get workflow status: {str(e)}"
        )


@router.post("/approve/{workflow_id}")
async def submit_approval_decision(
    workflow_id: str,
    step_number: int,
    decision: str,
    comments: Optional[str] = None,
    approved_amount: Optional[float] = None,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
) -> Dict[str, Any]:
    """Submit an approval decision to a workflow"""
    try:
        workflow_service = CapExWorkflowService(db)
        result = await workflow_service.submit_approval_decision(
            workflow_id=workflow_id,
            step_number=step_number,
            approver_id=str(current_user["id"]),
            approver_name=current_user["name"],
            decision=decision,
            comments=comments,
            approved_amount=approved_amount
        )
        
        return {
            "message": "Approval decision submitted successfully",
            "data": result
        }
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to submit approval decision: {str(e)}"
        )


@router.post("/cancel/{workflow_id}")
async def cancel_workflow(
    workflow_id: str,
    reason: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
) -> Dict[str, Any]:
    """Cancel a workflow"""
    try:
        workflow_service = CapExWorkflowService(db)
        result = await workflow_service.cancel_workflow(workflow_id, reason)
        
        return {
            "message": "Workflow cancelled successfully",
            "data": result
        }
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to cancel workflow: {str(e)}"
        )


@router.post("/escalate/{workflow_id}")
async def escalate_workflow(
    workflow_id: str,
    reason: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
) -> Dict[str, Any]:
    """Escalate a workflow"""
    try:
        workflow_service = CapExWorkflowService(db)
        result = await workflow_service.escalate_workflow(workflow_id, reason)
        
        return {
            "message": "Workflow escalated successfully",
            "data": result
        }
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to escalate workflow: {str(e)}"
        )


@router.get("/history/{workflow_id}")
async def get_workflow_history(
    workflow_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get workflow execution history"""
    try:
        workflow_service = CapExWorkflowService(db)
        history = await workflow_service.get_workflow_history(workflow_id)
        
        return {
            "message": "Workflow history retrieved successfully",
            "data": history
        }
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get workflow history: {str(e)}"
        )


@router.get("/active")
async def list_active_workflows(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
) -> Dict[str, Any]:
    """List all active CapEx approval workflows"""
    try:
        workflow_service = CapExWorkflowService(db)
        workflows = await workflow_service.list_active_workflows()
        
        return {
            "message": "Active workflows retrieved successfully",
            "data": workflows
        }
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to list active workflows: {str(e)}"
        )


@router.post("/sync/{proposal_id}")
async def sync_workflow_status(
    proposal_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
) -> Dict[str, Any]:
    """Sync workflow status with proposal status"""
    try:
        workflow_service = CapExWorkflowService(db)
        result = await workflow_service.sync_workflow_status(proposal_id)
        
        return {
            "message": "Workflow status synced successfully",
            "data": result
        }
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to sync workflow status: {str(e)}"
        )


@router.get("/proposal/{proposal_id}/workflow")
async def get_proposal_workflow_info(
    proposal_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get workflow information for a specific proposal"""
    try:
        # Get the proposal
        proposal = db.query(CapExProposal).filter(CapExProposal.id == proposal_id).first()
        if not proposal:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="CapEx proposal not found"
            )
        
        if not proposal.workflow_id:
            return {
                "message": "No workflow associated with this proposal",
                "data": {
                    "proposal_id": str(proposal_id),
                    "workflow_id": None,
                    "workflow_status": None
                }
            }
        
        # Get workflow status
        workflow_service = CapExWorkflowService(db)
        workflow_status = await workflow_service.get_workflow_status(proposal.workflow_id)
        
        return {
            "message": "Proposal workflow info retrieved successfully",
            "data": {
                "proposal_id": str(proposal_id),
                "proposal_status": proposal.status,
                "workflow_id": proposal.workflow_id,
                "workflow_status": workflow_status
            }
        }
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get proposal workflow info: {str(e)}"
        )


@router.post("/proposal/{proposal_id}/start-workflow")
async def start_workflow_for_proposal(
    proposal_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
) -> Dict[str, Any]:
    """Start a workflow for a proposal and create approval request"""
    try:
        # Get the proposal
        proposal = db.query(CapExProposal).filter(CapExProposal.id == proposal_id).first()
        if not proposal:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="CapEx proposal not found"
            )
        
        workflow_service = CapExWorkflowService(db)
        
        # Start workflow
        workflow_result = await workflow_service.start_approval_workflow(proposal)
        
        # Create approval request
        approval_request = await workflow_service.create_approval_request_from_proposal(proposal)
        
        return {
            "message": "Workflow started and approval request created successfully",
            "data": {
                "workflow": workflow_result,
                "approval_request": {
                    "id": str(approval_request.id),
                    "title": approval_request.title,
                    "status": approval_request.status,
                    "current_step": approval_request.current_step
                }
            }
        }
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to start workflow for proposal: {str(e)}"
        ) 