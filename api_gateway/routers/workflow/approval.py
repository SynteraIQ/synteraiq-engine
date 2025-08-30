"""
API router for handling workflow approvals.

This module provides endpoints for:
- Getting pending approvals
- Submitting approval decisions
- Checking approval status
- Managing approval delegation
"""
from typing import Optional, List, Dict, Any
from datetime import datetime
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import get_async_session
from core_platform.auth.dependencies import get_current_user_account
# from flow.agents.approval_enhanced import approval_state_manager, handle_approval_decision
# from flow.core.executor import resume_workflow_after_approval, execution_manager

router = APIRouter(
    prefix="/approvals",
    tags=["workflow-approvals"]
)

# --- Request/Response Models ---

class ApprovalDecisionRequest(BaseModel):
    """Request model for approval decision."""
    approved: bool = Field(..., description="Whether to approve or reject")
    comment: Optional[str] = Field(None, description="Optional comment for the decision")

class ApprovalResponse(BaseModel):
    """Response model for approval information."""
    request_id: str
    workflow_run_id: str
    step_id: str
    approver: str
    amount: float
    currency: str
    status: str
    created_at: str
    timeout_at: str
    decision: Optional[bool] = None
    decision_by: Optional[str] = None
    decision_at: Optional[str] = None
    decision_comment: Optional[str] = None
    context: Dict[str, Any] = Field(default_factory=dict)

class PendingApprovalSummary(BaseModel):
    """Summary of pending approvals for a user."""
    total_pending: int
    urgent_count: int  # Approvals expiring in next 24 hours
    approvals: List[ApprovalResponse]

class ApprovalDelegationRequest(BaseModel):
    """Request to delegate an approval to another user."""
    delegate_to: str = Field(..., description="User ID or email to delegate to")
    reason: Optional[str] = Field(None, description="Reason for delegation")

# --- API Endpoints ---

@router.get("/requests", response_model=List[Dict[str, Any]])
async def get_approval_requests(
    current_user: Dict = Depends(get_current_user_account),
    session: AsyncSession = Depends(get_async_session),
    status: Optional[str] = Query(None, description="Filter by status"),
    limit: int = Query(100, description="Maximum number of results"),
    offset: int = Query(0, description="Offset for pagination")
) -> List[Dict[str, Any]]:
    """
    Get all approval requests (for frontend approval list).
    
    Returns approvals in a format compatible with the frontend.
    FOLLOWS LAYERED ARCHITECTURE: Router -> Service -> Repository -> Entity
    """
    from core_platform.services.workflow.approval_service import ApprovalService
    
    user = current_user.get("user")
    account_id = current_user.get("account_id")
    user_id = current_user.get("user_id")
    
    # Use service layer - NO direct DB access in router!
    approval_service = ApprovalService(session)
    approvals = await approval_service.get_approval_requests(
        account_id=account_id,
        user_id=user_id,
        status=status,
        limit=limit,
        offset=offset
    )
    
    return approvals

@router.post("/requests/{request_id}/approve")
async def approve_request(
    request_id: str,
    current_user: Dict = Depends(get_current_user_account),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Approve an approval request.
    
    FOLLOWS LAYERED ARCHITECTURE: Router -> Service
    """
    from core_platform.services.workflow.approval_service import ApprovalService
    
    user_id = current_user.get("user_id")
    
    approval_service = ApprovalService(session)
    result = await approval_service.approve_step(
        step_id=request_id,
        user_id=user_id,
        comment="Approved via UI"
    )
    
    return {"success": True, "message": "Approval successful", "data": result}

@router.post("/requests/{request_id}/reject")
async def reject_request(
    request_id: str,
    reason: Optional[str] = Query("Rejected via UI", description="Rejection reason"),
    current_user: Dict = Depends(get_current_user_account),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Reject an approval request.
    
    FOLLOWS LAYERED ARCHITECTURE: Router -> Service
    """
    from core_platform.services.workflow.approval_service import ApprovalService
    
    user_id = current_user.get("user_id")
    
    approval_service = ApprovalService(session)
    result = await approval_service.reject_step(
        step_id=request_id,
        user_id=user_id,
        reason=reason
    )
    
    return {"success": True, "message": "Rejection successful", "data": result}

# TEMPORARILY DISABLED - approval_state_manager not implemented
# @router.get("/pending", response_model=PendingApprovalSummary)
# async def get_pending_approvals(
#     current_user: Dict = Depends(get_current_user_account),
#     urgent_only: bool = Query(False, description="Only show urgent approvals"),
#     workflow_id: Optional[str] = Query(None, description="Filter by workflow run ID")
# ) -> PendingApprovalSummary:
#     """
#     Get all pending approvals for the current user.
#     
#     Returns approvals where the user is the designated approver.
#     """
#     user_id = current_user["user_id"]
#     user_email = current_user.get("email", "")
#     
#     # Get all pending approvals for this user
#     # In production, this would query the database
#     all_approvals = []
#     urgent_approvals = []
#     
#     # For now, using in-memory state manager
#     # In production, filter by user in database query
#     for request_id, approval in approval_state_manager._approvals.items():
        # Check if user is the approver
        if approval.approver in [user_id, user_email]:
            if approval.status.value == "pending":
                # Check if workflow filter applies
                if workflow_id and approval.workflow_run_id != workflow_id:
                    continue
                
                approval_dict = {
                    "request_id": approval.request_id,
                    "workflow_run_id": approval.workflow_run_id,
                    "step_id": approval.step_id,
                    "approver": approval.approver,
                    "amount": approval.amount,
                    "currency": approval.currency,
                    "status": approval.status.value,
                    "created_at": approval.created_at.isoformat(),
                    "timeout_at": approval.timeout_at.isoformat(),
                    "context": approval.context
                }
                
                # Check if urgent (expires in next 24 hours)
                hours_until_timeout = (approval.timeout_at - datetime.now(approval.timeout_at.tzinfo)).total_seconds() / 3600
                if hours_until_timeout <= 24:
                    urgent_approvals.append(ApprovalResponse(**approval_dict))
                
                if not urgent_only:
                    all_approvals.append(ApprovalResponse(**approval_dict))
    
    # If urgent_only, return only urgent approvals
    approvals_to_return = urgent_approvals if urgent_only else all_approvals
    
    return PendingApprovalSummary(
        total_pending=len(all_approvals),
        urgent_count=len(urgent_approvals),
        approvals=approvals_to_return
    )

# TEMPORARILY DISABLED - approval_state_manager not implemented
# @router.get("/{request_id}", response_model=ApprovalResponse)
# async def get_approval_details(
#     request_id: str,
#     current_user: Dict = Depends(get_current_user_account)
# ) -> ApprovalResponse:
#     """
#     Get details of a specific approval request.
#     
#     Users can only view approvals they are involved with.
#     """
#     approval = await approval_state_manager.get_approval_request(request_id)
    
    if not approval:
        raise HTTPException(status_code=404, detail="Approval request not found")
    
    # Check authorization - user must be approver or requester
    user_id = current_user["user_id"]
    user_email = current_user.get("email", "")
    
    # Check if user is authorized to view this approval
    is_approver = approval.approver in [user_id, user_email]
    is_requester = approval.context.get("user_id") == user_id
    
    if not (is_approver or is_requester or current_user.get("is_admin")):
        raise HTTPException(status_code=403, detail="Not authorized to view this approval")
    
    return ApprovalResponse(
        request_id=approval.request_id,
        workflow_run_id=approval.workflow_run_id,
        step_id=approval.step_id,
        approver=approval.approver,
        amount=approval.amount,
        currency=approval.currency,
        status=approval.status.value,
        created_at=approval.created_at.isoformat(),
        timeout_at=approval.timeout_at.isoformat(),
        decision=approval.decision,
        decision_by=approval.decision_by,
        decision_at=approval.decision_at.isoformat() if approval.decision_at else None,
        decision_comment=approval.decision_comment,
        context=approval.context
    )

# TEMPORARILY DISABLED - approval_state_manager not implemented
# @router.post("/{request_id}/decide")
# async def submit_approval_decision(
#     request_id: str,
#     decision: ApprovalDecisionRequest,
#     current_user: Dict = Depends(get_current_user_account),
#     auto_resume: bool = Query(True, description="Automatically resume workflow after decision")
# ) -> Dict[str, Any]:
#     """
#     Submit an approval decision (approve or reject).
#     
#     Only the designated approver can make decisions.
#     """
#     # Get the approval request
#     approval = await approval_state_manager.get_approval_request(request_id)
    
    if not approval:
        raise HTTPException(status_code=404, detail="Approval request not found")
    
    # Check authorization - must be the approver
    user_id = current_user["user_id"]
    user_email = current_user.get("email", "")
    
    if approval.approver not in [user_id, user_email]:
        raise HTTPException(
            status_code=403,
            detail=f"Only {approval.approver} can make decisions on this approval"
        )
    
    # Check if already decided
    if approval.status.value != "pending":
        raise HTTPException(
            status_code=400,
            detail=f"Approval already {approval.status.value}"
        )
    
    # Update the approval decision
    success = await approval_state_manager.update_approval_decision(
        request_id=request_id,
        approved=decision.approved,
        decided_by=user_email or user_id,
        comment=decision.comment
    )
    
    if not success:
        raise HTTPException(status_code=500, detail="Failed to update approval decision")
    
    result = {
        "success": True,
        "message": f"Approval {'approved' if decision.approved else 'rejected'}",
        "request_id": request_id,
        "workflow_run_id": approval.workflow_run_id
    }
    
    # Optionally resume the workflow
    if auto_resume:
        try:
            # Resume workflow execution
            workflow_run, context, state = await resume_workflow_after_approval(
                workflow_run_id=approval.workflow_run_id,
                approval_request_id=request_id,
                approved=decision.approved,
                decided_by=user_email or user_id,
                comment=decision.comment
            )
            
            result["workflow_resumed"] = True
            result["workflow_state"] = state.value if state else None
            
        except Exception as e:
            # Log error but don't fail the approval
            result["workflow_resumed"] = False
            result["resume_error"] = str(e)
    
    return result

# TEMPORARILY DISABLED - approval_state_manager not implemented
# @router.post("/{request_id}/delegate")
# async def delegate_approval(
#     request_id: str,
#     delegation: ApprovalDelegationRequest,
#     current_user: Dict = Depends(get_current_user_account)
# ) -> Dict[str, Any]:
#     """
#     Delegate an approval to another user.
#     
#     Only the current approver can delegate.
#     """
#     # Get the approval request
#     approval = await approval_state_manager.get_approval_request(request_id)
    
    if not approval:
        raise HTTPException(status_code=404, detail="Approval request not found")
    
    # Check authorization - must be current approver
    user_id = current_user["user_id"]
    user_email = current_user.get("email", "")
    
    if approval.approver not in [user_id, user_email]:
        raise HTTPException(
            status_code=403,
            detail="Only the current approver can delegate"
        )
    
    # Check if already decided
    if approval.status.value != "pending":
        raise HTTPException(
            status_code=400,
            detail=f"Cannot delegate - approval already {approval.status.value}"
        )
    
    # Update the approver
    old_approver = approval.approver
    approval.approver = delegation.delegate_to
    
    # Add delegation info to context
    if "delegation_history" not in approval.context:
        approval.context["delegation_history"] = []
    
    approval.context["delegation_history"].append({
        "from": old_approver,
        "to": delegation.delegate_to,
        "reason": delegation.reason,
        "delegated_at": datetime.now(approval.created_at.tzinfo).isoformat(),
        "delegated_by": user_email or user_id
    })
    
    return {
        "success": True,
        "message": f"Approval delegated to {delegation.delegate_to}",
        "request_id": request_id,
        "new_approver": delegation.delegate_to
    }

# TEMPORARILY DISABLED - approval_state_manager not implemented
# @router.get("/workflow/{workflow_run_id}/pending")
# async def get_workflow_pending_approvals(
#     workflow_run_id: str,
#     current_user: Dict = Depends(get_current_user_account)
# ) -> List[ApprovalResponse]:
#     """
#     Get all pending approvals for a specific workflow.
#     
#     Useful for workflow status pages.
#     """
#     approvals = await approval_state_manager.get_workflow_approvals(workflow_run_id)
    
    # Filter for pending approvals
    pending_approvals = []
    for approval in approvals:
        if approval.status.value == "pending":
            pending_approvals.append(ApprovalResponse(
                request_id=approval.request_id,
                workflow_run_id=approval.workflow_run_id,
                step_id=approval.step_id,
                approver=approval.approver,
                amount=approval.amount,
                currency=approval.currency,
                status=approval.status.value,
                created_at=approval.created_at.isoformat(),
                timeout_at=approval.timeout_at.isoformat(),
                context=approval.context
            ))
    
    return pending_approvals

# TEMPORARILY DISABLED - execution_manager not implemented
# @router.post("/workflow/{workflow_run_id}/resume")
# async def resume_paused_workflow(
#     workflow_run_id: str,
#     current_user: Dict = Depends(get_current_user_account)
# ) -> Dict[str, Any]:
#     """
#     Manually resume a paused workflow.
#     
#     Checks if all required approvals are complete.
#     """
#     # Get workflow execution state
#     result = await execution_manager.get_execution_state(workflow_run_id)
    
    if not result:
        raise HTTPException(status_code=404, detail="Workflow not found")
    
    workflow_run, state = result
    
    if state.value != "paused":
        return {
            "success": False,
            "message": f"Workflow is not paused (current state: {state.value})",
            "workflow_run_id": workflow_run_id
        }
    
    # Check pending approvals
    pending_steps = await execution_manager.get_pending_steps(workflow_run_id)
    approvals = await approval_state_manager.get_workflow_approvals(workflow_run_id)
    
    # Check if any approvals are still pending
    pending_approval_count = sum(1 for a in approvals if a.status.value == "pending")
    
    if pending_approval_count > 0:
        return {
            "success": False,
            "message": f"Cannot resume - {pending_approval_count} approvals still pending",
            "workflow_run_id": workflow_run_id,
            "pending_approvals": pending_approval_count
        }
    
    # All approvals complete, can resume
    # In practice, this would trigger the workflow executor to continue
    return {
        "success": True,
        "message": "Workflow can be resumed",
        "workflow_run_id": workflow_run_id,
        "pending_steps": len(pending_steps)
    }

# --- Webhooks for External Systems ---

# TEMPORARILY DISABLED - handle_approval_decision and approval_state_manager not implemented
# @router.post("/webhook/approval-update")
# async def handle_external_approval_webhook(
#     request_id: str,
#     approved: bool,
#     decided_by: str,
#     comment: Optional[str] = None,
#     api_key: str = Query(..., description="API key for authentication")
# ) -> Dict[str, Any]:
#     """
#     Webhook endpoint for external systems to update approval decisions.
#     
#     This allows integration with external approval systems.
#     """
#     # Validate API key (in production, use proper authentication)
#     # if not validate_api_key(api_key):
#     #     raise HTTPException(status_code=401, detail="Invalid API key")
#     
#     # Handle the approval decision
#     result = await handle_approval_decision(
#         request_id=request_id,
#         approved=approved,
#         decided_by=decided_by,
#         comment=comment
#     )
#     
#     if result["success"]:
#         # Get the approval to find workflow ID
#         approval = await approval_state_manager.get_approval_request(request_id)
        
        if approval:
            # Attempt to resume workflow
            try:
                await resume_workflow_after_approval(
                    workflow_run_id=approval.workflow_run_id,
                    approval_request_id=request_id,
                    approved=approved,
                    decided_by=decided_by,
                    comment=comment
                )
                result["workflow_resumed"] = True
            except Exception as e:
                result["workflow_resumed"] = False
                result["resume_error"] = str(e)
    
    return result