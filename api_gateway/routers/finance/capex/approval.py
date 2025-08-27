"""
Approval Router for API Gateway

Handles approval workflow endpoints.
Follows layered architecture: Router → Service → Repository → Entity
"""

import logging
from typing import List, Optional, Dict, Any
from uuid import UUID
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import get_async_session
from core_platform.services.token_service import decode_token
from core_platform.services.finance.capex import CapExProposalService
from core_platform.services.workflow.approval_service import ApprovalService
from core_platform.services.workflow.query_service import WorkflowQueryService
from core_platform.services.workflow.approval_matrix_service import ApprovalMatrixService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/approvals", tags=["Approvals"])
security = HTTPBearer()

# ============================================================================
# Request/Response Models
# ============================================================================

class ApprovalRequest(BaseModel):
    """Request body for approval"""
    comment: Optional[str] = Field(None, description="Approval comment")
    approved_amount: Optional[float] = Field(None, description="Approved amount if different from requested")

class RejectionRequest(BaseModel):
    """Request body for rejection"""
    reason: str = Field(..., description="Rejection reason")
    comment: Optional[str] = Field(None, description="Additional comments")

class ApprovalRequestResponse(BaseModel):
    """Response model for approval request"""
    id: str
    proposal_name: str
    requester_name: str
    requester_email: str
    amount: float
    amount_display: str
    status: str
    status_display: str
    priority: str
    priority_display: str
    department: str
    created_at: str
    submitted_at: Optional[str]
    description: str
    
    # Workflow information
    workflow_run_id: Optional[str]
    current_step: int
    total_steps: int
    current_step_name: str
    step_run_id: Optional[str]
    next_approver: Optional[str]
    
    # Approval workflow details
    approval_workflow: Optional[Dict[str, Any]]

# ============================================================================
# Dependencies
# ============================================================================

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> dict:
    """Get current user from JWT token."""
    try:
        payload = decode_token(credentials.credentials)
        if not payload:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication credentials"
            )
        return payload
    except Exception as e:
        logger.error(f"Token validation error: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials"
        )

async def get_account_id(current_user: dict = Depends(get_current_user)) -> UUID:
    """Extract account ID from current user."""
    account_id = current_user.get("account_id")
    if not account_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No account associated with user"
        )
    return UUID(account_id)

async def get_user_id(current_user: dict = Depends(get_current_user)) -> UUID:
    """Extract user ID from current user."""
    user_id = current_user.get("sub") or current_user.get("user_id")
    if not user_id:
        logger.error(f"No user ID found in token. Token contents: {current_user}")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No user ID in authentication token"
        )
    return UUID(user_id)

# ============================================================================
# Approval Endpoints
# ============================================================================

@router.get(
    "",
    summary="Get All Approval Requests", 
    description="Get all approval requests with real workflow information",
    response_model=List[ApprovalRequestResponse]
)
async def get_approval_requests(
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by status"),
    limit: int = Query(100, ge=1, le=1000, description="Maximum results"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """
    Get all approval requests with real workflow information.
    
    This endpoint fetches CapEx proposals that have active workflows
    and returns real workflow step information.
    """
    try:
        capex_service = CapExProposalService(session)
        workflow_query_service = WorkflowQueryService(session)
        approval_matrix_service = ApprovalMatrixService(session)
        
        # Get proposals that need approval
        approval_statuses = ['submitted', 'pending_approval', 'on_hold']
        
        # Include completed ones for historical view if no filter
        if not status_filter:
            approval_statuses.extend(['approved', 'rejected'])
        
        # Get proposals
        all_proposals = []
        for proposal_status in approval_statuses:
            if status_filter and proposal_status != status_filter:
                continue
                
            proposals = await capex_service.list_proposals_by_account(
                account_id=account_id,
                status=proposal_status,
                limit=limit,
                offset=offset
            )
            all_proposals.extend(proposals)
        
        # Transform to approval format with real workflow data
        approval_requests = []
        
        for proposal in all_proposals:
            # Initialize default values
            current_step = 1
            total_steps = 1
            current_step_name = "Pending Submission"
            current_step_run_id = None
            next_approver = None
            approval_workflow = None
            
            # Get real workflow information if available
            if proposal.workflow_run_id:
                workflow_run = await workflow_query_service.get_workflow_run(
                    proposal.workflow_run_id,
                    account_id
                )
                
                if workflow_run:
                    # Get current approval step
                    current_approval_step = await workflow_query_service.get_current_approval_step(
                        proposal.workflow_run_id,
                        account_id
                    )
                    
                    if current_approval_step:
                        current_step_run_id = str(current_approval_step.id)
                        current_step_name = current_approval_step.step_name
                    
                    # Get workflow steps for display
                    steps_display = await workflow_query_service.get_workflow_steps_display(
                        proposal.workflow_run_id,
                        account_id
                    )
                    
                    if steps_display:
                        total_steps = len(steps_display)
                        
                        # Find current step number
                        for idx, step in enumerate(steps_display, 1):
                            if step['status'] in ['pending', 'running']:
                                current_step = idx
                                # Get next approver from step
                                if 'approvers' in step and step['approvers']:
                                    next_approver = step['approvers'][0].get('name')
                                break
                            elif step['status'] == 'completed':
                                current_step = min(idx + 1, total_steps)
                        
                        approval_workflow = {
                            "workflow_id": str(proposal.workflow_run_id),
                            "total_steps": total_steps,
                            "current_step": current_step,
                            "status": workflow_run.status,
                            "started_at": workflow_run.started_at.isoformat() if workflow_run.started_at else None,
                            "completed_at": workflow_run.completed_at.isoformat() if workflow_run.completed_at else None,
                            "steps": steps_display
                        }
            else:
                # No workflow yet - generate what it would be
                steps = await approval_matrix_service.generate_approval_steps(
                    amount=proposal.amount,
                    currency="INR",
                    account_id=account_id,
                    workspace_id=proposal.workspace_id,
                    department_id=None,  # Could get from proposal
                    proposal_type="capex",
                    is_budgeted=bool(proposal.aop_project_id),  # Has AOP project = budgeted
                    allocated_budget=None  # Could fetch from AOP project
                )
                
                if steps:
                    total_steps = len(steps)
                    current_step_name = steps[0]['name'] if steps else "Pending"
                    
                    # Create display format for potential workflow
                    approval_workflow = {
                        "workflow_id": None,
                        "total_steps": total_steps,
                        "current_step": 0,  # Not started
                        "status": "pending",
                        "started_at": None,
                        "completed_at": None,
                        "steps": [
                            {
                                "step_number": step["step_number"],
                                "name": step["name"],
                                "approval_level": step["approval_level"],
                                "status": "pending",
                                "required_approvers": step["required_approvers"],
                                "approvers": step["approvers"],
                                "timeout_hours": step["timeout_hours"],
                                "threshold_display": step["threshold_display"]
                            }
                            for step in steps
                        ]
                    }
            
            # Format amount display
            # Amount is already stored in Lacs in the database
            amount_in_lacs = float(proposal.amount)
            amount_display = f"₹{amount_in_lacs:.1f}L"
            
            # Get status display
            status_display = {
                'draft': 'Draft',
                'submitted': 'Submitted',
                'pending_approval': 'Pending Approval',
                'approved': 'Approved',
                'rejected': 'Rejected',
                'on_hold': 'On Hold',
                'cancelled': 'Cancelled'
            }.get(proposal.status, proposal.status.title())
            
            # Get priority display
            priority_display = {
                'low': 'Low',
                'medium': 'Medium',
                'high': 'High',
                'critical': 'Critical'
            }.get(str(proposal.priority).lower(), str(proposal.priority).title())
            
            # Build approval request response
            approval_request = ApprovalRequestResponse(
                id=str(proposal.id),
                proposal_name=proposal.name or "Untitled Proposal",
                requester_name="System User",  # Would come from user service
                requester_email="user@example.com",  # Would come from user service
                amount=amount_in_lacs,
                amount_display=amount_display,
                status=proposal.status,
                status_display=status_display,
                priority=proposal.priority or "medium",
                priority_display=priority_display,
                department="Finance",  # Would come from proposal context
                created_at=proposal.created_at.isoformat(),
                submitted_at=proposal.submitted_at.isoformat() if proposal.submitted_at else None,
                description=proposal.description or "No description provided",
                workflow_run_id=str(proposal.workflow_run_id) if proposal.workflow_run_id else None,
                current_step=current_step,
                total_steps=total_steps,
                current_step_name=current_step_name,
                step_run_id=current_step_run_id,
                next_approver=next_approver,
                approval_workflow=approval_workflow
            )
            
            approval_requests.append(approval_request)
        
        # Sort by created date descending
        approval_requests.sort(key=lambda x: x.created_at, reverse=True)
        
        return approval_requests[:limit]
        
    except Exception as e:
        logger.error(f"Error getting approval requests: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get approval requests: {str(e)}"
        )

@router.post(
    "/requests/{request_id}/approve",
    summary="Approve Request",
    description="Approve a proposal by its ID"
)
async def approve_request(
    request_id: str,
    body: ApprovalRequest = ApprovalRequest(),
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """
    Approve a proposal request.
    
    Finds the current workflow step and approves it.
    """
    try:
        # Use the ApprovalService to handle the approval
        approval_service = ApprovalService(session)
        
        # The approval service handles finding the right step
        result = await approval_service.approve_step(
            step_id=f"STEP-{request_id}",  # Legacy format for now
            user_id=user_id,
            comment=body.comment
        )
        
        return result
        
    except Exception as e:
        logger.error(f"Error approving request {request_id}: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to approve request: {str(e)}"
        )

@router.post(
    "/requests/{request_id}/reject",
    summary="Reject Request",
    description="Reject a proposal by its ID"
)
async def reject_request(
    request_id: str,
    body: RejectionRequest,
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """
    Reject a proposal request.
    
    Finds the current workflow step and rejects it.
    """
    try:
        # Use the ApprovalService to handle the rejection
        approval_service = ApprovalService(session)
        
        # The approval service handles finding the right step
        result = await approval_service.reject_step(
            step_id=f"STEP-{request_id}",  # Legacy format for now
            user_id=user_id,
            reason=body.reason
        )
        
        return result
        
    except Exception as e:
        logger.error(f"Error rejecting request {request_id}: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to reject request: {str(e)}"
        )

@router.post(
    "/step/{step_id}/approve",
    summary="Approve Step Directly",
    description="Approve a specific workflow step"
)
async def approve_step(
    step_id: str,
    body: ApprovalRequest = ApprovalRequest(),
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """
    Approve a specific workflow step.
    
    Used when you have the exact step run ID.
    """
    try:
        approval_service = ApprovalService(session)
        
        result = await approval_service.approve_step(
            step_id=step_id,
            user_id=user_id,
            comment=body.comment
        )
        
        return result
        
    except Exception as e:
        logger.error(f"Error approving step {step_id}: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to approve step: {str(e)}"
        )

@router.post(
    "/step/{step_id}/reject",
    summary="Reject Step Directly",
    description="Reject a specific workflow step"
)
async def reject_step(
    step_id: str,
    body: RejectionRequest,
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """
    Reject a specific workflow step.
    
    Used when you have the exact step run ID.
    """
    try:
        approval_service = ApprovalService(session)
        
        result = await approval_service.reject_step(
            step_id=step_id,
            user_id=user_id,
            reason=body.reason
        )
        
        return result
        
    except Exception as e:
        logger.error(f"Error rejecting step {step_id}: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to reject step: {str(e)}"
        )

@router.get(
    "/pending",
    summary="Get Pending Approvals",
    description="Get approvals pending for the current user"
)
async def get_pending_approvals(
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """
    Get approval requests pending for the current user.
    
    Returns only items the user can approve.
    """
    try:
        workflow_query_service = WorkflowQueryService(session)
        
        # Get pending approval steps for this user
        pending_steps = await workflow_query_service.get_pending_approval_steps(
            account_id=account_id,
            user_id=user_id
        )
        
        # Convert to response format
        pending_approvals = []
        for step in pending_steps[:limit]:
            if step.workflow_run:
                # Get the target entity (proposal) details
                # This would be enhanced to fetch actual proposal data
                pending_approvals.append({
                    "step_id": str(step.id),
                    "workflow_run_id": str(step.workflow_run_id),
                    "step_name": step.step_name,
                    "status": step.status,
                    "created_at": step.created_at.isoformat(),
                    "target_type": step.workflow_run.entity_type,
                    "target_id": str(step.workflow_run.entity_id)
                })
        
        return pending_approvals
        
    except Exception as e:
        logger.error(f"Error getting pending approvals: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get pending approvals: {str(e)}"
        )

@router.get(
    "/history",
    summary="Get Approval History",
    description="Get approval history for the current user"
)
async def get_approval_history(
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """
    Get approval history for the current user.
    
    Returns completed approval actions by this user.
    """
    try:
        # This would query completed step runs where user made a decision
        # For now, return empty list as placeholder
        return []
        
    except Exception as e:
        logger.error(f"Error getting approval history: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get approval history: {str(e)}"
        )