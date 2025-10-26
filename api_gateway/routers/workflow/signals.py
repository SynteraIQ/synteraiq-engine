"""
Workflow Signals Router

API endpoints for sending signals to running Temporal workflows.
Enables UI callbacks (approvals, edits, etc.) to reach workflows.

Architecture:
  UI → POST /workflows/{id}/signal → Temporal Client → UniversalWorkflow signal handler
"""

from typing import Dict, Any, List, Optional
from uuid import UUID
from datetime import datetime
from fastapi import APIRouter, Body, Depends, Path, HTTPException
from pydantic import BaseModel, Field

from api_gateway.dependencies.auth import CurrentUser, get_current_user
from flow.temporal.client import get_temporal_client

import logging

logger = logging.getLogger(__name__)


router = APIRouter(
    prefix="/workflows",
    tags=["Workflow Signals"],
    responses={
        401: {"description": "Unauthorized"},
        403: {"description": "Forbidden"},
        404: {"description": "Workflow not found"}
    }
)


# ============================================================================
# Request Models
# ============================================================================

class ApprovalDecisionRequest(BaseModel):
    """Request for standard approval decision"""
    step_id: str = Field(..., description="Workflow step ID waiting for approval")
    decision: str = Field(..., description="Decision: approved | rejected")
    comment: Optional[str] = Field(None, description="Optional comment")
    
    class Config:
        json_schema_extra = {
            "example": {
                "step_id": "approval_step_1",
                "decision": "approved",
                "comment": "Looks good, approved"
            }
        }


class SelectedSource(BaseModel):
    """A selected budget source"""
    project_id: str = Field(..., description="Source project UUID")
    amount: str = Field(..., description="Amount to allocate")
    project_name: Optional[str] = Field(None, description="Project name for display")


class EditSourcesDecisionRequest(BaseModel):
    """Request for source editing decision (e.g., HOD selecting projects)"""
    step_id: str = Field(..., description="Workflow step ID waiting for source selection")
    business_role: str = Field(..., description="Business role making the edit (for logging)")
    selected_sources: List[SelectedSource] = Field(..., description="Selected budget sources")
    comment: Optional[str] = Field(None, description="Optional comment")
    
    class Config:
        json_schema_extra = {
            "example": {
                "step_id": "hod_edit_step_1",
                "business_role": "HOD",
                "selected_sources": [
                    {"project_id": "proj-123", "amount": "50000", "project_name": "Project A"},
                    {"project_id": "proj-456", "amount": "30000", "project_name": "Project B"}
                ],
                "comment": "Selected from internal projects"
            }
        }


class ApprovedItem(BaseModel):
    """An approved item in partial approval"""
    item_id: str
    amount: Optional[str] = None
    notes: Optional[str] = None


class RejectedItem(BaseModel):
    """A rejected item in partial approval"""
    item_id: str
    reason: Optional[str] = None


class ApprovalWithEditsDecisionRequest(BaseModel):
    """Request for approval with edits (e.g., SPG partial approval)"""
    step_id: str = Field(..., description="Workflow step ID")
    decision: str = Field(..., description="Decision: approved | rejected | partial_approved")
    business_role: str = Field(..., description="Business role making the decision")
    approved_items: Optional[List[ApprovedItem]] = Field(None, description="Approved items (for partial)")
    rejected_items: Optional[List[RejectedItem]] = Field(None, description="Rejected items (for partial)")
    comment: Optional[str] = Field(None, description="Optional comment")
    
    class Config:
        json_schema_extra = {
            "example": {
                "step_id": "spg_approval_step_1",
                "decision": "partial_approved",
                "business_role": "SPG",
                "approved_items": [
                    {"item_id": "item-1", "amount": "40000"},
                    {"item_id": "item-2", "amount": "25000"}
                ],
                "rejected_items": [
                    {"item_id": "item-3", "reason": "Insufficient justification"}
                ],
                "comment": "Approved 2 out of 3 requests"
            }
        }


# ============================================================================
# Signal Endpoints
# ============================================================================

@router.post(
    "/{workflow_run_id}/signal/approval",
    summary="Send approval decision",
    description="Send standard approval/rejection decision to workflow"
)
async def send_approval_signal(
    workflow_run_id: str = Path(..., description="Workflow run ID (UUID)"),
    request: ApprovalDecisionRequest = Body(...),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Send approval decision signal to workflow.
    
    Used for standard approval steps where user approves or rejects.
    
    Workflow must be waiting on the specified step_id.
    """
    try:
        logger.info(
            f"Sending approval signal | "
            f"workflow={workflow_run_id} | "
            f"step={request.step_id} | "
            f"decision={request.decision} | "
            f"user={current_user.id}"
        )
        
        # Get Temporal client
        client = await get_temporal_client()
        
        # Prepare signal data
        signal_data = {
            "step_id": request.step_id,
            "decision": request.decision,
            "user_id": str(current_user.id),
            "comment": request.comment,
            "timestamp": datetime.utcnow().isoformat()
        }
        
        # Send signal to workflow
        workflow_handle = client.get_workflow_handle(workflow_run_id)
        await workflow_handle.signal("approval_decision", signal_data)
        
        logger.info(f"✅ Approval signal sent successfully")
        
        return {
            "success": True,
            "message": f"Approval decision sent to workflow",
            "data": {
                "workflow_run_id": workflow_run_id,
                "step_id": request.step_id,
                "decision": request.decision
            }
        }
    
    except Exception as e:
        logger.error(f"Failed to send approval signal: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to send approval signal: {str(e)}"
        )


@router.post(
    "/{workflow_run_id}/signal/edit-sources",
    summary="Send source editing decision",
    description="Send source selection/editing decision to workflow (e.g., HOD selecting projects)"
)
async def send_edit_sources_signal(
    workflow_run_id: str = Path(..., description="Workflow run ID (UUID)"),
    request: EditSourcesDecisionRequest = Body(...),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Send source editing decision signal to workflow.
    
    Used for steps where user selects/edits budget sources.
    Generic - works with any business role (HOD, Manager, etc.).
    
    Workflow must be waiting on the specified step_id.
    """
    try:
        logger.info(
            f"Sending edit sources signal | "
            f"workflow={workflow_run_id} | "
            f"step={request.step_id} | "
            f"role={request.business_role} | "
            f"sources={len(request.selected_sources)} | "
            f"user={current_user.id}"
        )
        
        # Get Temporal client
        client = await get_temporal_client()
        
        # Prepare signal data
        signal_data = {
            "step_id": request.step_id,
            "decision": "approved",  # Editing and submitting means approval
            "user_id": str(current_user.id),
            "business_role": request.business_role,
            "selected_sources": [
                {
                    "project_id": source.project_id,
                    "amount": source.amount,
                    "project_name": source.project_name
                }
                for source in request.selected_sources
            ],
            "comment": request.comment,
            "timestamp": datetime.utcnow().isoformat()
        }
        
        # Send signal to workflow
        workflow_handle = client.get_workflow_handle(workflow_run_id)
        await workflow_handle.signal("edit_sources_decision", signal_data)
        
        logger.info(f"✅ Edit sources signal sent successfully")
        
        return {
            "success": True,
            "message": f"Source editing decision sent to workflow",
            "data": {
                "workflow_run_id": workflow_run_id,
                "step_id": request.step_id,
                "sources_count": len(request.selected_sources),
                "business_role": request.business_role
            }
        }
    
    except Exception as e:
        logger.error(f"Failed to send edit sources signal: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to send edit sources signal: {str(e)}"
        )


@router.post(
    "/{workflow_run_id}/signal/approval-with-edits",
    summary="Send approval with edits decision",
    description="Send approval decision with optional modifications (e.g., SPG partial approval)"
)
async def send_approval_with_edits_signal(
    workflow_run_id: str = Path(..., description="Workflow run ID (UUID)"),
    request: ApprovalWithEditsDecisionRequest = Body(...),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Send approval with edits decision signal to workflow.
    
    Used for steps where user can approve with modifications.
    Supports: full approval, rejection, or partial approval.
    Generic - works with any business role (SPG, VP, CEO, etc.).
    
    Workflow must be waiting on the specified step_id.
    """
    try:
        logger.info(
            f"Sending approval with edits signal | "
            f"workflow={workflow_run_id} | "
            f"step={request.step_id} | "
            f"decision={request.decision} | "
            f"role={request.business_role} | "
            f"user={current_user.id}"
        )
        
        # Get Temporal client
        client = await get_temporal_client()
        
        # Prepare signal data
        signal_data = {
            "step_id": request.step_id,
            "decision": request.decision,
            "user_id": str(current_user.id),
            "business_role": request.business_role,
            "comment": request.comment,
            "timestamp": datetime.utcnow().isoformat()
        }
        
        # Add approved/rejected items for partial approval
        if request.decision == "partial_approved":
            signal_data["approved_items"] = [
                {
                    "item_id": item.item_id,
                    "amount": item.amount,
                    "notes": item.notes
                }
                for item in (request.approved_items or [])
            ]
            signal_data["rejected_items"] = [
                {
                    "item_id": item.item_id,
                    "reason": item.reason
                }
                for item in (request.rejected_items or [])
            ]
        
        # Send signal to workflow
        workflow_handle = client.get_workflow_handle(workflow_run_id)
        await workflow_handle.signal("approval_with_edits_decision", signal_data)
        
        logger.info(f"✅ Approval with edits signal sent successfully")
        
        return {
            "success": True,
            "message": f"Approval with edits decision sent to workflow",
            "data": {
                "workflow_run_id": workflow_run_id,
                "step_id": request.step_id,
                "decision": request.decision,
                "business_role": request.business_role,
                "approved_count": len(request.approved_items or []),
                "rejected_count": len(request.rejected_items or [])
            }
        }
    
    except Exception as e:
        logger.error(f"Failed to send approval with edits signal: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to send approval with edits signal: {str(e)}"
        )


@router.post(
    "/{workflow_run_id}/signal/pause",
    summary="Pause workflow",
    description="Pause workflow execution"
)
async def pause_workflow(
    workflow_run_id: str = Path(..., description="Workflow run ID (UUID)"),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Pause workflow execution"""
    try:
        logger.info(f"Pausing workflow | workflow={workflow_run_id} | user={current_user.id}")
        
        client = await get_temporal_client()
        workflow_handle = client.get_workflow_handle(workflow_run_id)
        await workflow_handle.signal("pause")
        
        return {
            "success": True,
            "message": "Workflow paused",
            "data": {"workflow_run_id": workflow_run_id}
        }
    
    except Exception as e:
        logger.error(f"Failed to pause workflow: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to pause workflow: {str(e)}"
        )


@router.post(
    "/{workflow_run_id}/signal/resume",
    summary="Resume workflow",
    description="Resume paused workflow execution"
)
async def resume_workflow(
    workflow_run_id: str = Path(..., description="Workflow run ID (UUID)"),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Resume paused workflow execution"""
    try:
        logger.info(f"Resuming workflow | workflow={workflow_run_id} | user={current_user.id}")
        
        client = await get_temporal_client()
        workflow_handle = client.get_workflow_handle(workflow_run_id)
        await workflow_handle.signal("resume")
        
        return {
            "success": True,
            "message": "Workflow resumed",
            "data": {"workflow_run_id": workflow_run_id}
        }
    
    except Exception as e:
        logger.error(f"Failed to resume workflow: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to resume workflow: {str(e)}"
        )


@router.post(
    "/{workflow_run_id}/signal/cancel",
    summary="Cancel workflow",
    description="Cancel workflow execution"
)
async def cancel_workflow(
    workflow_run_id: str = Path(..., description="Workflow run ID (UUID)"),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Cancel workflow execution"""
    try:
        logger.info(f"Cancelling workflow | workflow={workflow_run_id} | user={current_user.id}")
        
        client = await get_temporal_client()
        workflow_handle = client.get_workflow_handle(workflow_run_id)
        await workflow_handle.signal("cancel")
        
        return {
            "success": True,
            "message": "Workflow cancelled",
            "data": {"workflow_run_id": workflow_run_id}
        }
    
    except Exception as e:
        logger.error(f"Failed to cancel workflow: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to cancel workflow: {str(e)}"
        )

