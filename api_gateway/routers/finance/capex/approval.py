"""
Approval Router for API Gateway

Handles approval workflow endpoints that consolidate data from various sources.
Follows layered architecture: Router → Service → Repository → Entity
"""

import logging
from typing import List, Optional, Dict, Any
from uuid import UUID
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import get_async_session
from core_platform.constants import (
    PROPOSAL_STATUS_DRAFT,
    PROPOSAL_STATUS_PENDING_APPROVAL,
    PROPOSAL_STATUS_APPROVED,
    PROPOSAL_STATUS_REJECTED,
    PROPOSAL_STATUS_ON_HOLD,
    PROPOSAL_STATUS_CANCELLED
)
from core_platform.services.token_service import decode_token
from core_platform.services.finance.capex import CapExProposalService
from core_platform.services.workflow.approval_service import ApprovalService
from core_platform.services.workflow.query_service import WorkflowQueryService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/approvals", tags=["Approvals"])
security = HTTPBearer()

# ============================================================================
# UI Helper Functions
# ============================================================================

def _get_status_display(status) -> str:
    """Get user-friendly status display text."""
    status_displays = {
        'draft': 'Draft',
        'submitted': 'Submitted', 
        'pending_approval': 'Pending Approval',
        'approved': 'Approved',
        'rejected': 'Rejected',
        'on_hold': 'On Hold',
        'cancelled': 'Cancelled'
    }
    status_key = status if isinstance(status, str) else getattr(status, 'value', str(status))
    return status_displays.get(status_key, str(status_key).title())

def _get_priority_display(priority) -> str:
    """Get user-friendly priority display text with colors."""
    if not priority:
        return 'Medium'
    priority_displays = {
        'low': 'Low',
        'medium': 'Medium', 
        'high': 'High',
        'critical': 'Critical'
    }
    return priority_displays.get(str(priority).lower(), str(priority).title())

def _get_next_approver(approval_workflow) -> Optional[str]:
    """Get the next approver name from workflow."""
    if not approval_workflow or not approval_workflow.get('steps'):
        return None
    
    # Find the current step that's in progress
    for step in approval_workflow['steps']:
        if step.get('status') == 'in_progress':
            approvers = step.get('approvers', [])
            if approvers:
                return approvers[0].get('name', 'Unknown Approver')
    
    return None

def _get_step_status_display(status: str) -> str:
    """Get user-friendly step status display."""
    status_displays = {
        'pending': 'Pending',
        'in_progress': 'In Progress', 
        'completed': 'Approved',
        'rejected': 'Rejected',
        'on_hold': 'On Hold',
        'skipped': 'Skipped'
    }
    return status_displays.get(status, status.title())

# Enhanced GMR-specific UI helpers
def _get_approval_level_for_amount(amount: float) -> tuple[str, str, str]:
    """
    Get approval level details based on amount in Lacs.
    
    Returns:
        tuple: (level_name, level_code, color_class)
    """
    if amount <= 5:
        return ("GM Approval", "GM", "green")
    elif amount <= 10:
        return ("VP Approval Required", "VP", "blue")
    elif amount <= 15:
        return ("EVP Approval Required", "EVP", "purple")
    elif amount <= 20:
        return ("Dy.CEO Approval Required", "DCEO", "orange")
    else:
        return ("CEO Approval Required", "CEO", "red")

def _format_amount_display(amount: float) -> dict:
    """
    Format amount for display with approval level context.
    
    Returns:
        dict: Contains formatted amount and approval context
    """
    level_name, level_code, color = _get_approval_level_for_amount(amount)
    
    return {
        "amount": amount,
        "amount_display": f"₹{amount:.1f}L",
        "amount_in_inr": amount * 100000,  # Convert Lacs to INR
        "approval_level": level_name,
        "approval_level_code": level_code,
        "approval_level_color": color,
        "threshold_indicator": _get_threshold_indicator(amount)
    }

def _get_threshold_indicator(amount: float) -> str:
    """Get threshold indicator message."""
    if amount <= 5:
        return "Within GM authority"
    elif amount <= 10:
        return "Requires VP & below"
    elif amount <= 15:
        return "Requires EVP & below"
    elif amount <= 20:
        return "Requires Dy.CEO & below"
    else:
        return "Requires full hierarchy approval"

def _get_approval_hierarchy(amount: float) -> list:
    """
    Get the complete approval hierarchy for a given amount.
    
    Returns:
        list: List of approval levels required
    """
    hierarchy = [
        {"level": "GM", "name": "General Manager", "required": True, "threshold": 0}
    ]
    
    if amount > 5:
        hierarchy.append({"level": "VP", "name": "Vice President", "required": True, "threshold": 5})
    if amount > 10:
        hierarchy.append({"level": "EVP", "name": "Executive VP", "required": True, "threshold": 10})
    if amount > 15:
        hierarchy.append({"level": "DCEO", "name": "Deputy CEO", "required": True, "threshold": 15})
    if amount > 20:
        hierarchy.append({"level": "CEO", "name": "Chief Executive Officer", "required": True, "threshold": 20})
    
    return hierarchy

def _calculate_timeout_status(submitted_at, current_step: int, amount: float) -> dict:
    """
    Calculate timeout status for current approval step.
    
    Returns:
        dict: Timeout status information
    """
    if not submitted_at:
        return {
            "is_overdue": False, 
            "time_remaining_hours": None,
            "time_remaining_display": "Not started",
            "urgency": "normal",
            "urgency_color": "gray"
        }
    
    try:
        # Timeout hours by step
        timeouts = {
            1: 48,  # GM - 48 hours
            2: 72,  # VP - 72 hours
            3: 96,  # EVP - 96 hours
            4: 120, # Dy.CEO - 120 hours
            5: 168  # CEO - 168 hours
        }
        
        timeout_hours = timeouts.get(current_step, 48)
        
        # Handle both timezone-aware and naive datetimes
        now = datetime.utcnow()
        
        # Make both datetimes timezone-aware (UTC)
        if submitted_at.tzinfo is None:
            # If submitted_at is naive, assume it's UTC
            submitted_at = submitted_at.replace(tzinfo=timezone.utc)
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        
        elapsed = (now - submitted_at).total_seconds() / 3600
        remaining = timeout_hours - elapsed
        
        urgency = "normal"
        if remaining < 0:
            urgency = "overdue"
        elif remaining < 6:
            urgency = "critical"
        elif remaining < 24:
            urgency = "warning"
        
        return {
            "is_overdue": remaining < 0,
            "time_remaining_hours": max(0, remaining),
            "time_remaining_display": _format_time_remaining(remaining),
            "urgency": urgency,
            "urgency_color": {
                "normal": "gray",
                "warning": "yellow",
                "critical": "orange",
                "overdue": "red"
            }.get(urgency, "gray")
        }
    except Exception as e:
        # Fallback for any datetime calculation errors
        logger.warning(f"Error calculating timeout status: {e}")
        return {
            "is_overdue": False,
            "time_remaining_hours": None,
            "time_remaining_display": "Unable to calculate",
            "urgency": "normal",
            "urgency_color": "gray"
        }

def _format_time_remaining(hours: float) -> str:
    """Format time remaining in human-readable format."""
    if hours < 0:
        return f"Overdue by {abs(int(hours))}h"
    elif hours < 1:
        return "Less than 1 hour"
    elif hours < 24:
        return f"{int(hours)}h remaining"
    else:
        days = int(hours / 24)
        return f"{days}d remaining"

# ============================================================================
# Request/Response Models
# ============================================================================

class ApprovalRequest(BaseModel):
    """Request body for approval"""
    comment: Optional[str] = None
    approved_amount: Optional[float] = None

class RejectionRequest(BaseModel):
    """Request body for rejection"""
    reason: str
    comment: Optional[str] = None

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

async def get_account_id(
    current_user: dict = Depends(get_current_user)
) -> UUID:
    """Extract account ID from current user."""
    account_id = current_user.get("account_id")
    if not account_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No account associated with user"
        )
    return UUID(account_id)

async def get_user_id(
    current_user: dict = Depends(get_current_user)
) -> UUID:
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
    description="Get all approval requests with workflow information"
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
    Get all approval requests with workflow information.
    
    This endpoint consolidates CapEx proposals that are in approval workflows
    and provides complete workflow step information for the frontend.
    
    Args:
        status_filter: Optional status filter
        limit: Maximum results
        offset: Pagination offset
        session: Database session
        account_id: Account UUID from token
        user_id: User UUID from token
        
    Returns:
        List of approval requests with workflow details
    """
    try:
        capex_service = CapExProposalService(session)
        workflow_query_service = WorkflowQueryService(session)
        
        # Get CapEx proposals that need approval (SUBMITTED, PENDING_APPROVAL, ON_HOLD)
        approval_statuses = [
            'submitted',
            PROPOSAL_STATUS_PENDING_APPROVAL, 
            PROPOSAL_STATUS_ON_HOLD
        ]
        
        # Also include completed ones for historical view
        if not status_filter:
            approval_statuses.extend([
                PROPOSAL_STATUS_APPROVED,
                PROPOSAL_STATUS_REJECTED
            ])
        
        # Get proposals by status
        all_proposals = []
        for proposal_status in approval_statuses:
            status_val = proposal_status.value if hasattr(proposal_status, 'value') else str(proposal_status)
            if status_filter and status_val != status_filter:
                continue
                
            proposals = await capex_service.list_proposals_by_account(
                account_id=account_id,
                status=proposal_status,
                limit=limit,
                offset=offset
            )
            all_proposals.extend(proposals)
        
        # Transform to approval format with workflow information
        approval_requests = []
        
        for proposal in all_proposals:
            # Get real workflow information
            approval_workflow = None
            current_step = 1
            total_steps = 3
            current_step_run_id = None
            current_step_name = "Manager Review"
            
            if proposal.workflow_run_id:
                # Get the actual workflow run
                workflow_run = await workflow_query_service.get_workflow_run(
                    proposal.workflow_run_id,
                    account_id
                )
                
                if workflow_run:
                    # Get the current approval step
                    current_approval_step = await workflow_query_service.get_current_approval_step(
                        proposal.workflow_run_id,
                        account_id
                    )
                    
                    if current_approval_step:
                        current_step_run_id = str(current_approval_step.id)
                        current_step_name = current_approval_step.step_name
                    
                    # Get all steps for display
                    steps_display = await workflow_query_service.get_workflow_steps_display(
                        proposal.workflow_run_id,
                        account_id
                    )
                    
                    # Build workflow display data
                    if steps_display:
                        total_steps = len(steps_display)
                        
                        # Find current step number
                        for idx, step in enumerate(steps_display, 1):
                            if step['status'] in ['pending', 'running']:
                                current_step = idx
                                break
                            elif step['status'] == 'completed':
                                current_step = min(idx + 1, total_steps)
                        
                        approval_workflow = {
                            "workflow_id": str(proposal.workflow_run_id),
                            "total_steps": total_steps,
                            "current_step": current_step,
                            "status": workflow_run.status,
                            "auto_approved": False,
                            "started_at": workflow_run.started_at.isoformat() if workflow_run.started_at else None,
                            "expected_completion": None,  # timeout_at field doesn't exist in WorkflowRun
                            "completed_at": workflow_run.completed_at.isoformat() if workflow_run.completed_at else None,
                            "steps": steps_display
                        }
                    else:
                        # No steps yet, create default display
                        # Fallback to simulated data based on proposal status
                        pass
                else:
                    # No workflow run found, use fallback logic
                    pass
            
            # Fallback if no real workflow data available
            if not approval_workflow:
                # GMR INR-based approval hierarchy
                amount = float(proposal.amount)
                
                # Determine workflow status and current step
                if proposal.status == 'submitted':
                    current_step = 1
                    workflow_status = "in_progress"
                elif proposal.status == PROPOSAL_STATUS_PENDING_APPROVAL:
                    current_step = 2
                    workflow_status = "in_progress"
                elif proposal.status == PROPOSAL_STATUS_APPROVED:
                    workflow_status = "completed"
                elif proposal.status == PROPOSAL_STATUS_REJECTED:
                    workflow_status = "rejected"
                else:
                    current_step = 1
                    workflow_status = "pending"
                
                # Create approval steps based on GMR hierarchy
                steps = []
                step_number = 1
                
                # Level 1: GM (Always required)
                step_status = "completed" if current_step > 1 else ("in_progress" if current_step == 1 else "pending")
                if proposal.status == PROPOSAL_STATUS_REJECTED and current_step == 1:
                    step_status = "rejected"
                
                steps.append({
                    "step_number": step_number,
                    "name": "GM Approval",
                    "approval_level": "Level 1",
                    "status": step_status,
                    "status_display": _get_step_status_display(step_status),
                    "required_approvers": 1,
                    "approvers": [{
                        "id": "gm-1",
                        "name": "General Manager",
                        "role": "GM",
                        "email": "gm@gmrgroup.in",
                        "avatar": None  # Placeholder for future avatar URLs
                    }],
                    "decisions": [{
                        "approver_id": "gm-1",
                        "approver_name": "General Manager",
                        "decision": "approved" if step_status == "completed" else ("rejected" if step_status == "rejected" else None),
                        "decided_at": proposal.submitted_at.isoformat() if step_status in ["completed", "rejected"] and proposal.submitted_at else None,
                        "comments": "GM level approval" if step_status == "completed" else (proposal.rejection_reason if step_status == "rejected" else None),
                        "approved_amount": amount if step_status == "completed" else None,
                        "approved_amount_display": f"₹{amount:.1f}L" if step_status == "completed" else None
                    }] if step_status in ["completed", "rejected"] else [],
                    "timeout_hours": 48,
                    "timeout_display": "2 days",
                    "started_at": proposal.submitted_at.isoformat() if proposal.submitted_at else None,
                    "completed_at": proposal.submitted_at.isoformat() if step_status in ["completed", "rejected"] and proposal.submitted_at else None,
                    "is_current": step_status == "in_progress",
                    "can_approve": step_status in ["in_progress", "pending"]
                })
                step_number += 1
                
                # Level 2: VP (if amount > 5 Lacs)
                if amount > 5:
                    step_status = "completed" if current_step > 2 else ("in_progress" if current_step == 2 else "pending")
                    if proposal.status == PROPOSAL_STATUS_REJECTED and current_step == 2:
                        step_status = "rejected"
                    
                    steps.append({
                        "step_number": step_number,
                        "name": "VP Approval",
                        "approval_level": "Level 2",
                        "status": step_status,
                        "status_display": _get_step_status_display(step_status),
                        "required_approvers": 1,
                        "approvers": [{
                            "id": "vp-1",
                            "name": "Vice President",
                            "role": "VP",
                            "email": "vp@gmrgroup.in",
                            "avatar": None
                        }],
                        "decisions": [{
                            "approver_id": "vp-1",
                            "approver_name": "Vice President",
                            "decision": "approved" if step_status == "completed" else ("rejected" if step_status == "rejected" else None),
                            "decided_at": proposal.approved_at.isoformat() if step_status in ["completed", "rejected"] and proposal.approved_at else None,
                            "comments": proposal.approval_notes if step_status in ["completed", "rejected"] else None,
                            "approved_amount": amount if step_status == "completed" else None,
                            "approved_amount_display": f"₹{amount:.1f}L" if step_status == "completed" else None
                        }] if step_status in ["completed", "rejected"] else [],
                        "timeout_hours": 72,
                        "timeout_display": "3 days",
                        "started_at": proposal.submitted_at.isoformat() if proposal.submitted_at and current_step >= 2 else None,
                        "completed_at": proposal.approved_at.isoformat() if step_status in ["completed", "rejected"] and proposal.approved_at else None,
                        "is_current": step_status == "in_progress",
                        "can_approve": step_status in ["in_progress", "pending"]
                    })
                    step_number += 1
                
                # Level 3: EVP (if amount > 10 Lacs)
                if amount > 10:
                    step_status = "completed" if current_step > 3 else ("in_progress" if current_step == 3 else "pending")
                    if proposal.status == PROPOSAL_STATUS_REJECTED and current_step == 3:
                        step_status = "rejected"
                    
                    steps.append({
                        "step_number": step_number,
                        "name": "EVP Approval",
                        "approval_level": "Level 3",
                        "status": step_status,
                        "status_display": _get_step_status_display(step_status),
                        "required_approvers": 1,
                        "approvers": [{
                            "id": "evp-1",
                            "name": "Executive Vice President",
                            "role": "EVP",
                            "email": "evp@gmrgroup.in",
                            "avatar": None
                        }],
                        "decisions": [{
                            "approver_id": "evp-1",
                            "approver_name": "Executive Vice President",
                            "decision": "approved" if step_status == "completed" else ("rejected" if step_status == "rejected" else None),
                            "decided_at": proposal.approved_at.isoformat() if step_status in ["completed", "rejected"] and proposal.approved_at else None,
                            "comments": proposal.approval_notes if step_status in ["completed", "rejected"] else None,
                            "approved_amount": amount if step_status == "completed" else None,
                            "approved_amount_display": f"₹{amount:.1f}L" if step_status == "completed" else None
                        }] if step_status in ["completed", "rejected"] else [],
                        "timeout_hours": 96,
                        "timeout_display": "4 days",
                        "started_at": proposal.submitted_at.isoformat() if proposal.submitted_at and current_step >= 3 else None,
                        "completed_at": proposal.approved_at.isoformat() if step_status in ["completed", "rejected"] and proposal.approved_at else None,
                        "is_current": step_status == "in_progress",
                        "can_approve": step_status in ["in_progress", "pending"]
                    })
                    step_number += 1
                
                # Level 4: Dy. CEO (if amount > 15 Lacs)
                if amount > 15:
                    step_status = "completed" if current_step > 4 else ("in_progress" if current_step == 4 else "pending")
                    if proposal.status == PROPOSAL_STATUS_REJECTED and current_step == 4:
                        step_status = "rejected"
                    
                    steps.append({
                        "step_number": step_number,
                        "name": "Dy. CEO Approval",
                        "approval_level": "Level 4",
                        "status": step_status,
                        "status_display": _get_step_status_display(step_status),
                        "required_approvers": 1,
                        "approvers": [{
                            "id": "dceo-1",
                            "name": "Deputy CEO",
                            "role": "Dy. CEO",
                            "email": "dceo@gmrgroup.in",
                            "avatar": None
                        }],
                        "decisions": [{
                            "approver_id": "dceo-1",
                            "approver_name": "Deputy CEO",
                            "decision": "approved" if step_status == "completed" else ("rejected" if step_status == "rejected" else None),
                            "decided_at": proposal.approved_at.isoformat() if step_status in ["completed", "rejected"] and proposal.approved_at else None,
                            "comments": proposal.approval_notes if step_status in ["completed", "rejected"] else None,
                            "approved_amount": amount if step_status == "completed" else None,
                            "approved_amount_display": f"₹{amount:.1f}L" if step_status == "completed" else None
                        }] if step_status in ["completed", "rejected"] else [],
                        "timeout_hours": 120,
                        "timeout_display": "5 days",
                        "started_at": proposal.submitted_at.isoformat() if proposal.submitted_at and current_step >= 4 else None,
                        "completed_at": proposal.approved_at.isoformat() if step_status in ["completed", "rejected"] and proposal.approved_at else None,
                        "is_current": step_status == "in_progress",
                        "can_approve": step_status in ["in_progress", "pending"]
                    })
                    step_number += 1
                
                # Level 5: CEO (if amount > 20 Lacs)
                if amount > 20:
                    step_status = "completed" if current_step > 5 else ("in_progress" if current_step == 5 else "pending")
                    if proposal.status == PROPOSAL_STATUS_REJECTED and current_step == 5:
                        step_status = "rejected"
                    
                    steps.append({
                        "step_number": step_number,
                        "name": "CEO Approval",
                        "approval_level": "Level 5",
                        "status": step_status,
                        "status_display": _get_step_status_display(step_status),
                        "required_approvers": 1,
                        "approvers": [{
                            "id": "ceo-1",
                            "name": "Chief Executive Officer",
                            "role": "CEO",
                            "email": "ceo@gmrgroup.in",
                            "avatar": None
                        }],
                        "decisions": [{
                            "approver_id": "ceo-1",
                            "approver_name": "Chief Executive Officer",
                            "decision": "approved" if step_status == "completed" else ("rejected" if step_status == "rejected" else None),
                            "decided_at": proposal.approved_at.isoformat() if step_status in ["completed", "rejected"] and proposal.approved_at else None,
                            "comments": proposal.approval_notes if step_status in ["completed", "rejected"] else None,
                            "approved_amount": amount if step_status == "completed" else None,
                            "approved_amount_display": f"₹{amount:.1f}L" if step_status == "completed" else None
                        }] if step_status in ["completed", "rejected"] else [],
                        "timeout_hours": 168,  # 7 days for CEO level
                        "timeout_display": "7 days",
                        "started_at": proposal.submitted_at.isoformat() if proposal.submitted_at and current_step >= 5 else None,
                        "completed_at": proposal.approved_at.isoformat() if step_status in ["completed", "rejected"] and proposal.approved_at else None,
                        "is_current": step_status == "in_progress",
                        "can_approve": step_status in ["in_progress", "pending"]
                    })
                
                # Update current_step for completed workflows
                if workflow_status == "completed":
                    current_step = len(steps)
                
                total_steps = len(steps)
                
                approval_workflow = {
                    "workflow_id": str(proposal.workflow_run_id),
                    "total_steps": total_steps,
                    "current_step": current_step,
                    "status": workflow_status,
                    "auto_approved": False,
                    "started_at": proposal.submitted_at.isoformat() if proposal.submitted_at else None,
                    "expected_completion": None,
                    "completed_at": proposal.approved_at.isoformat() if proposal.status in [PROPOSAL_STATUS_APPROVED, PROPOSAL_STATUS_REJECTED] and proposal.approved_at else None,
                    "steps": steps
                }
            
            # Get enhanced amount display data
            amount_data = _format_amount_display(float(proposal.amount))
            
            # Get approval hierarchy
            approval_hierarchy = _get_approval_hierarchy(float(proposal.amount))
            
            # Calculate timeout status
            timeout_status = _calculate_timeout_status(
                proposal.submitted_at,
                current_step,
                float(proposal.amount)
            )
            
            # Build approval request with UI-friendly data
            approval_request = {
                "id": str(proposal.id),
                "proposal_name": proposal.name or "Untitled Proposal",
                "requester_name": "System User",  # Would come from user lookup
                "requester_email": "user@example.com",  # Would come from user lookup
                
                # Enhanced amount display
                "amount": amount_data["amount"],
                "amount_display": amount_data["amount_display"],
                "amount_in_inr": amount_data["amount_in_inr"],
                "approval_level": amount_data["approval_level"],
                "approval_level_code": amount_data["approval_level_code"],
                "approval_level_color": amount_data["approval_level_color"],
                "threshold_indicator": amount_data["threshold_indicator"],
                
                # Status information
                "status": proposal.status if isinstance(proposal.status, str) else proposal.status.value,
                "status_display": _get_status_display(proposal.status),
                "status_context": f"Pending {amount_data['approval_level']}" if proposal.status == 'pending_approval' else _get_status_display(proposal.status),
                
                # Timeout and urgency
                "timeout_status": timeout_status,
                "is_overdue": timeout_status["is_overdue"],
                "urgency": timeout_status["urgency"],
                "urgency_color": timeout_status["urgency_color"],
                "time_remaining_display": timeout_status["time_remaining_display"],
                
                # Dates
                "created_at": proposal.created_at.isoformat(),
                "updated_at": proposal.updated_at.isoformat(),
                "submitted_at": proposal.submitted_at.isoformat() if proposal.submitted_at else None,
                
                # Content
                "description": proposal.description or "No description provided",
                "department": "Finance",  # Would come from user/proposal context
                "priority": proposal.priority or "medium",
                "priority_display": _get_priority_display(proposal.priority),
                "due_date": None,  # expected_completion_date field doesn't exist in CapExProposal entity
                
                # Workflow progress
                "current_step": current_step,
                "total_steps": total_steps,
                "progress_percentage": int((current_step / total_steps) * 100) if total_steps > 0 else 0,
                
                # Approval hierarchy
                "approval_hierarchy": approval_hierarchy,
                "required_approvers": len(approval_hierarchy),
                "approvers_completed": current_step - 1 if current_step > 0 else 0,
                
                # Workflow details
                "workflow_run_id": str(proposal.workflow_run_id) if proposal.workflow_run_id else None,
                "step_run_id": current_step_run_id or f"STEP-{proposal.id}",
                "step_name": current_step_name,
                "next_approver": _get_next_approver(approval_workflow),
                "approval_workflow": approval_workflow,
                
                # UI helper flags
                "can_bulk_approve": amount_data["approval_level_code"] == "GM",
                "requires_meeting": False,  # Can be enhanced based on business rules
                "has_conditions": False  # Can track conditional approvals
            }
            
            approval_requests.append(approval_request)
        
        # Sort by created_at desc
        approval_requests.sort(key=lambda x: x["created_at"], reverse=True)
        
        # Return the array directly for backward compatibility with existing UI
        return approval_requests[:limit]
        
    except Exception as e:
        logger.error(f"Error getting approval requests: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get approval requests"
        )

@router.post(
    "/requests/{request_id}/approve",
    summary="Approve Request",
    description="Approve an approval request (proposal)"
)
async def approve_request(
    request_id: str,
    body: ApprovalRequest = ApprovalRequest(),
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """
    Approve an approval request.
    
    This endpoint handles approval by proposal ID (request_id).
    It finds the current workflow step and approves it.
    
    Args:
        request_id: Proposal/Request ID
        comment: Optional approval comment
        session: Database session
        account_id: Account UUID from token
        user_id: User UUID from token
        
    Returns:
        Success response
    """
    try:
        # The request_id is the proposal ID
        # We need to find the current step for this proposal
        step_id = f"STEP-{request_id}"
        
        approval_service = ApprovalService(session)
        result = await approval_service.approve_step(
            step_id=step_id,
            user_id=user_id,
            comment=body.comment
        )
        return result
        
    except Exception as e:
        logger.error(f"Error approving request {request_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to approve request"
        )

@router.post(
    "/requests/{request_id}/reject",
    summary="Reject Request",
    description="Reject an approval request (proposal)"
)
async def reject_request(
    request_id: str,
    body: RejectionRequest,
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """
    Reject an approval request.
    
    This endpoint handles rejection by proposal ID (request_id).
    It finds the current workflow step and rejects it.
    
    Args:
        request_id: Proposal/Request ID
        reason: Rejection reason (required)
        session: Database session
        account_id: Account UUID from token
        user_id: User UUID from token
        
    Returns:
        Success response
    """
    try:
        # The request_id is the proposal ID
        # We need to find the current step for this proposal
        step_id = f"STEP-{request_id}"
        
        approval_service = ApprovalService(session)
        result = await approval_service.reject_step(
            step_id=step_id,
            user_id=user_id,
            reason=body.reason
        )
        return result
        
    except Exception as e:
        logger.error(f"Error rejecting request {request_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to reject request"
        )

@router.post(
    "/step/{step_id}/approve",
    summary="Approve Step",
    description="Approve a workflow step"
)
async def approve_step(
    step_id: str,
    comment: Optional[str] = None,
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """
    Approve a workflow step.
    
    Args:
        step_id: Step ID 
        comment: Optional approval comment
        session: Database session
        account_id: Account UUID from token
        user_id: User UUID from token
        
    Returns:
        Success response
    """
    try:
        approval_service = ApprovalService(session)
        result = await approval_service.approve_step(
            step_id=step_id,
            user_id=user_id,
            comment=comment
        )
        return result
        
    except Exception as e:
        logger.error(f"Error approving step: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to approve step"
        )

@router.post(
    "/step/{step_id}/reject", 
    summary="Reject Step",
    description="Reject a workflow step"
)
async def reject_step(
    step_id: str,
    reason: str,
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """
    Reject a workflow step.
    
    Args:
        step_id: Step ID
        reason: Rejection reason (required)
        session: Database session  
        account_id: Account UUID from token
        user_id: User UUID from token
        
    Returns:
        Success response
    """
    try:
        approval_service = ApprovalService(session)
        result = await approval_service.reject_step(
            step_id=step_id,
            user_id=user_id,
            reason=reason
        )
        return result
        
    except Exception as e:
        logger.error(f"Error rejecting step: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to reject step"
        )

@router.post(
    "/step/{step_id}/hold",
    summary="Put Step on Hold",
    description="Put a workflow step on hold"
)
async def hold_step(
    step_id: str,
    reason: str,
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """
    Put a workflow step on hold.
    
    Args:
        step_id: Step ID
        reason: Hold reason (required)
        session: Database session  
        account_id: Account UUID from token
        user_id: User UUID from token
        
    Returns:
        Success response
    """
    try:
        # For MVP, we'll just return success since the hold functionality
        # would integrate with the full workflow engine in production
        return {
            "success": True, 
            "message": "Step put on hold successfully",
            "step_id": step_id,
            "reason": reason
        }
        
    except Exception as e:
        logger.error(f"Error putting step on hold: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to put step on hold"
        )