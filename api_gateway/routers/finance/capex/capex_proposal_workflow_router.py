"""
Enhanced CapEx Proposal Router with Workflow Integration

This router extends the existing CapEx proposal functionality with
integrated workflow management using the new Flow engine.
"""
import logging
from typing import Dict, Any, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import get_async_session
from core_platform.auth.dependencies import get_current_user_account
from assistants.finance.services import CapExProposalService
from assistants.finance.schemas.capex_proposal_schema import (
    CapExProposalSubmit
)
from api_gateway.routers.finance.capex.capex_workflow_integration import CapExWorkflowIntegration
from flow.workflow_service import get_workflow_service

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/capex/workflow",
    tags=["CapEx Workflow"],
    responses={
        404: {"description": "Not found"},
        401: {"description": "Unauthorized"},
        500: {"description": "Internal server error"}
    }
)


# ============================================================================
# Request/Response Models
# ============================================================================

class WorkflowSubmitRequest(BaseModel):
    """Request model for submitting proposal with workflow."""
    submission_notes: Optional[str] = Field(None, description="Notes for submission")
    priority_override: Optional[str] = Field(None, description="Override proposal priority for workflow")
    expedite: bool = Field(False, description="Request expedited processing")
    notify_stakeholders: bool = Field(True, description="Send notifications to stakeholders")


class WorkflowSubmitResponse(BaseModel):
    """Response model for workflow submission."""
    proposal_id: str = Field(..., description="Proposal UUID")
    proposal_no: str = Field(..., description="Proposal number")
    proposal_status: str = Field(..., description="Updated proposal status")
    workflow_run_id: str = Field(..., description="Workflow run identifier")
    workflow_status: str = Field(..., description="Workflow status")
    total_steps: int = Field(..., description="Total workflow steps")
    approval_levels: list = Field(..., description="Required approval levels")
    estimated_duration_hours: int = Field(..., description="Estimated completion time")
    message: str = Field(..., description="Status message")


class WorkflowStatusResponse(BaseModel):
    """Response model for workflow status check."""
    proposal_id: str = Field(..., description="Proposal UUID")
    proposal_no: str = Field(..., description="Proposal number")
    proposal_status: str = Field(..., description="Current proposal status")
    workflow_run_id: Optional[str] = Field(None, description="Workflow run ID if exists")
    workflow_status: Optional[str] = Field(None, description="Current workflow status")
    current_step: Optional[str] = Field(None, description="Currently executing step")
    pending_approvals: list = Field(default_factory=list, description="Pending approval steps")
    progress: Optional[Dict[str, Any]] = Field(None, description="Workflow progress")
    message: str = Field(..., description="Status message")


class WorkflowApprovalRequest(BaseModel):
    """Request model for workflow approval action."""
    decision: bool = Field(..., description="True to approve, False to reject")
    comment: str = Field(..., description="Approval/rejection comment")
    delegate_to: Optional[str] = Field(None, description="Optional delegation to another user")


# ============================================================================
# Workflow Endpoints
# ============================================================================

@router.post(
    "/proposals/{proposal_id}/submit",
    response_model=WorkflowSubmitResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit Proposal with Workflow",
    description="Submit a CapEx proposal for approval using the new workflow engine"
)
async def submit_proposal_with_workflow(
    proposal_id: UUID,
    request: WorkflowSubmitRequest,
    session: AsyncSession = Depends(get_async_session),
    current_user = Depends(get_current_user_account)
) -> WorkflowSubmitResponse:
    """
    Submit a CapEx proposal for approval with integrated workflow.
    
    This endpoint:
    1. Validates the proposal can be submitted
    2. Creates a dynamic approval workflow based on amount and rules
    3. Starts the workflow execution
    4. Updates proposal status to SUBMITTED
    5. Returns workflow tracking information
    
    The workflow will automatically:
    - Route to appropriate approvers based on amount thresholds
    - Handle multi-level approvals
    - Send notifications at each step
    - Update proposal status throughout the process
    
    Args:
        proposal_id: Proposal UUID to submit
        request: Submission parameters
        session: Database session
        current_user: Current authenticated user
        
    Returns:
        WorkflowSubmitResponse with workflow details
        
    Raises:
        HTTPException 400: If proposal cannot be submitted
        HTTPException 404: If proposal not found
        HTTPException 500: If workflow creation fails
    """
    try:
        account_id = UUID(current_user["account"]["id"])
        user_id = UUID(current_user["user"]["id"])
        
        logger.info(
            f"Submitting proposal {proposal_id} with workflow",
            extra={
                "proposal_id": str(proposal_id),
                "account_id": str(account_id),
                "user_id": str(user_id),
                "expedite": request.expedite
            }
        )
        
        # Initialize services
        proposal_service = CapExProposalService(session)
        workflow_integration = CapExWorkflowIntegration(session)
        
        # Get the proposal
        proposal = await proposal_service.get_proposal(proposal_id, account_id)
        if not proposal:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Proposal {proposal_id} not found"
            )
        
        # Check if already has active workflow
        if proposal.metadata and proposal.metadata.get("workflow_run_id"):
            # Check if workflow is still active
            workflow_service = await get_workflow_service()
            existing_status = await workflow_service.get_workflow_status(
                proposal.metadata["workflow_run_id"]
            )
            
            if existing_status.get("status") in ["running", "pending"]:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Proposal already has an active workflow"
                )
        
        # Override priority if requested
        if request.priority_override:
            original_priority = proposal.priority
            proposal.priority = request.priority_override
            logger.info(f"Priority overridden from {original_priority} to {request.priority_override}")
        
        # Create and start workflow
        workflow_result = await workflow_integration.create_approval_workflow(
            proposal_id=proposal_id,
            account_id=account_id,
            user_id=user_id,
            submission_notes=request.submission_notes
        )
        
        if not workflow_result.get("run_id"):
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=workflow_result.get("message", "Failed to create workflow")
            )
        
        # Update proposal status to SUBMITTED
        submission_data = CapExProposalSubmit(
            submission_notes=request.submission_notes,
            notify_stakeholders=request.notify_stakeholders
        )
        
        updated_proposal = await proposal_service.submit_proposal(
            proposal_id=proposal_id,
            account_id=account_id,
            user_id=user_id,
            data=submission_data
        )
        
        # Get approval levels for response
        approval_levels = workflow_integration._get_approval_levels(float(proposal.budget_base))
        estimated_hours = workflow_integration._estimate_duration(
            float(proposal.budget_base),
            proposal.priority
        )
        
        response = WorkflowSubmitResponse(
            proposal_id=str(proposal_id),
            proposal_no=proposal.proposal_no,
            proposal_status=updated_proposal.status.value,
            workflow_run_id=workflow_result["run_id"],
            workflow_status=workflow_result["status"],
            total_steps=workflow_result.get("total_steps", 0),
            approval_levels=approval_levels,
            estimated_duration_hours=estimated_hours,
            message=f"Proposal {proposal.proposal_no} submitted successfully with workflow"
        )
        
        logger.info(
            f"Successfully submitted proposal {proposal_id} with workflow {response.workflow_run_id}",
            extra={
                "proposal_id": str(proposal_id),
                "workflow_run_id": response.workflow_run_id,
                "approval_levels": approval_levels
            }
        )
        
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to submit proposal with workflow: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to submit proposal with workflow: {str(e)}"
        )


@router.get(
    "/proposals/{proposal_id}/workflow-status",
    response_model=WorkflowStatusResponse,
    summary="Get Proposal Workflow Status",
    description="Get the workflow status for a proposal"
)
async def get_proposal_workflow_status(
    proposal_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user = Depends(get_current_user_account)
) -> WorkflowStatusResponse:
    """
    Get the workflow status for a CapEx proposal.
    
    Returns detailed workflow information including:
    - Current workflow state
    - Active/pending approval steps
    - Progress through the workflow
    - Synchronized proposal status
    
    Args:
        proposal_id: Proposal UUID
        session: Database session
        current_user: Current authenticated user
        
    Returns:
        WorkflowStatusResponse with current status
        
    Raises:
        HTTPException 404: If proposal not found
    """
    try:
        account_id = UUID(current_user["account"]["id"])
        
        # Get proposal
        proposal_service = CapExProposalService(session)
        proposal = await proposal_service.get_proposal(proposal_id, account_id)
        
        if not proposal:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Proposal {proposal_id} not found"
            )
        
        # Check if proposal has workflow
        workflow_run_id = None
        workflow_status = None
        current_step = None
        pending_approvals = []
        progress = None
        
        if proposal.metadata and proposal.metadata.get("workflow_run_id"):
            workflow_run_id = proposal.metadata["workflow_run_id"]
            
            # Get workflow status
            workflow_service = await get_workflow_service()
            workflow_result = await workflow_service.get_workflow_status(workflow_run_id)
            
            if workflow_result.get("status") != "not_found":
                workflow_status = workflow_result.get("status")
                current_step = workflow_result.get("current_step")
                pending_approvals = workflow_result.get("pending_approvals", [])
                progress = workflow_result.get("progress")
                
                # Sync proposal status with workflow
                workflow_integration = CapExWorkflowIntegration(session)
                await workflow_integration.sync_workflow_status(proposal_id, account_id)
        
        response = WorkflowStatusResponse(
            proposal_id=str(proposal_id),
            proposal_no=proposal.proposal_no,
            proposal_status=proposal.status.value,
            workflow_run_id=workflow_run_id,
            workflow_status=workflow_status,
            current_step=current_step,
            pending_approvals=pending_approvals,
            progress=progress,
            message=_get_status_message(proposal.status.value, workflow_status)
        )
        
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get proposal workflow status: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get workflow status: {str(e)}"
        )


@router.post(
    "/proposals/{proposal_id}/workflow-approve",
    response_model=Dict[str, Any],
    summary="Approve Proposal via Workflow",
    description="Approve a proposal step in the workflow"
)
async def approve_proposal_workflow_step(
    proposal_id: UUID,
    request: WorkflowApprovalRequest,
    session: AsyncSession = Depends(get_async_session),
    current_user = Depends(get_current_user_account)
) -> Dict[str, Any]:
    """
    Approve or reject a proposal through the workflow system.
    
    This endpoint handles approval decisions for workflow steps,
    automatically progressing the workflow to the next step.
    
    Args:
        proposal_id: Proposal UUID
        request: Approval decision and comment
        session: Database session
        current_user: Current authenticated user
        
    Returns:
        Approval result with updated status
        
    Raises:
        HTTPException 404: If proposal or workflow not found
        HTTPException 400: If no pending approval
    """
    try:
        account_id = UUID(current_user["account"]["id"])
        user_id = UUID(current_user["user"]["id"])
        
        # Get proposal
        proposal_service = CapExProposalService(session)
        proposal = await proposal_service.get_proposal(proposal_id, account_id)
        
        if not proposal:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Proposal {proposal_id} not found"
            )
        
        # Check if proposal has workflow
        if not proposal.metadata or not proposal.metadata.get("workflow_run_id"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Proposal does not have an active workflow"
            )
        
        workflow_run_id = proposal.metadata["workflow_run_id"]
        
        # Get current workflow status to find pending approval step
        workflow_service = await get_workflow_service()
        workflow_status = await workflow_service.get_workflow_status(workflow_run_id)
        
        if workflow_status.get("status") == "not_found":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Workflow not found"
            )
        
        # Find the current approval step
        current_step = workflow_status.get("current_step")
        if not current_step:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No pending approval step found"
            )
        
        # Process approval through workflow service
        approval_result = await workflow_service.approve_step(
            step_id=current_step,
            user_id=str(user_id),
            decision=request.decision,
            comment=request.comment
        )
        
        if not approval_result.get("success"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=approval_result.get("message", "Failed to process approval")
            )
        
        # Sync proposal status
        workflow_integration = CapExWorkflowIntegration(session)
        await workflow_integration.sync_workflow_status(proposal_id, account_id)
        
        # Get updated proposal status
        updated_proposal = await proposal_service.get_proposal(proposal_id, account_id)
        
        return {
            "success": True,
            "proposal_id": str(proposal_id),
            "proposal_no": proposal.proposal_no,
            "proposal_status": updated_proposal.status.value,
            "workflow_step": current_step,
            "decision": "approved" if request.decision else "rejected",
            "decided_by": current_user["user"]["email"],
            "comment": request.comment,
            "next_step": _get_next_step_info(workflow_status, current_step),
            "message": f"Proposal {'approved' if request.decision else 'rejected'} successfully"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to process workflow approval: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process approval: {str(e)}"
        )


@router.post(
    "/proposals/{proposal_id}/sync-status",
    response_model=Dict[str, Any],
    summary="Sync Proposal with Workflow",
    description="Synchronize proposal status with workflow status"
)
async def sync_proposal_workflow(
    proposal_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user = Depends(get_current_user_account)
) -> Dict[str, Any]:
    """
    Synchronize proposal status with its workflow status.
    
    Useful for ensuring proposal status reflects the current
    workflow state, especially after external workflow updates.
    
    Args:
        proposal_id: Proposal UUID
        session: Database session
        current_user: Current authenticated user
        
    Returns:
        Synchronization result
    """
    try:
        account_id = UUID(current_user["account"]["id"])
        
        # Perform synchronization
        workflow_integration = CapExWorkflowIntegration(session)
        result = await workflow_integration.sync_workflow_status(proposal_id, account_id)
        
        return result
        
    except Exception as e:
        logger.error(f"Failed to sync proposal workflow: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to sync status: {str(e)}"
        )


# ============================================================================
# Helper Methods
# ============================================================================

def _get_status_message(proposal_status: str, workflow_status: Optional[str]) -> str:
    """Generate descriptive status message."""
    if not workflow_status:
        return f"Proposal is {proposal_status.lower().replace('_', ' ')}"
    
    if workflow_status == "running":
        return f"Proposal is in approval process"
    elif workflow_status == "completed":
        if proposal_status == "approved":
            return "Proposal has been approved"
        elif proposal_status == "rejected":
            return "Proposal has been rejected"
        else:
            return "Workflow completed, awaiting final processing"
    elif workflow_status == "failed":
        return "Workflow encountered an error"
    elif workflow_status == "cancelled":
        return "Workflow was cancelled"
    else:
        return f"Proposal is {proposal_status.lower().replace('_', ' ')}"


def _get_next_step_info(workflow_status: Dict[str, Any], current_step: str) -> Optional[Dict[str, Any]]:
    """Get information about the next workflow step."""
    steps = workflow_status.get("steps", [])
    
    # Find current step index
    current_index = -1
    for i, step in enumerate(steps):
        if step.get("step_id") == current_step:
            current_index = i
            break
    
    # Get next pending step
    if current_index >= 0 and current_index < len(steps) - 1:
        for i in range(current_index + 1, len(steps)):
            if steps[i].get("status") in ["pending", "pending_approval"]:
                return {
                    "step_id": steps[i].get("step_id"),
                    "step_name": steps[i].get("name"),
                    "step_type": steps[i].get("type", "").replace("_", " ").title()
                }
    
    return None