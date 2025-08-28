"""
Approval Router for API Gateway

Handles approval workflow endpoints.
Follows layered architecture: Router → Service → Repository → Entity
"""

import logging
from typing import List, Optional, Dict, Any
from uuid import UUID, uuid4
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import get_async_session
from core_platform.services.token_service import decode_token
from core_platform.services.finance.capex import CapExProposalService
from api_gateway.dependencies.auth import get_current_user, CurrentUser
from core_platform.services.finance.capex.aop_project_service import AOPProjectService
from core_platform.services.workflow.approval_service import ApprovalService
from core_platform.services.workflow.query_service import WorkflowQueryService
from core_platform.services.workflow.approval_matrix_service import ApprovalMatrixService
from core_platform.services.workflow.execution_service import WorkflowExecutionService
from core_platform.services.workflow.tat_service import TATCalculationService
from core_platform.services.core.user_service import UserService
from core_platform.services.core.rbac_service import RbacService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/approvals", tags=["Approvals"])
security = HTTPBearer()


async def should_user_see_approval(
    proposal, 
    user_roles: List[str], 
    user_permissions: List[str],
    current_step_name: str,
    user_id: UUID,
    session: AsyncSession
) -> bool:
    """
    Determine if user should see this approval based on their role and the current workflow step.
    Only show approvals that are pending at the user's level.
    """
    try:
        # Admin users can see all approvals for audit purposes
        if any(role in ['super-admin', 'admin', 'spg_admin', 'it_admin'] for role in user_roles):
            return True
        
        # If user has capex approval permissions, they can see all
        if "capex.approve" in user_permissions:
            return True
        
        # Get proposal amount to determine approval level required
        proposal_amount = float(proposal.amount) * 100000  # Convert from Lacs to actual amount
        
        # Map current step name to required role
        step_to_role_mapping = {
            "GM Approval": "gm",
            "General Manager Approval": "gm", 
            "VP Approval": "vp",
            "Vice President Approval": "vp",
            "EVP Approval": "evp", 
            "Executive Vice President Approval": "evp",
            "Deputy CEO Approval": "deputy_ceo",
            "CEO Approval": "ceo",
            "Final Approval": "ceo" if proposal_amount > 2000000 else "deputy_ceo"  # >20L goes to CEO
        }
        
        # Check if the current step matches any of the user's roles
        required_role = None
        for step_pattern, role in step_to_role_mapping.items():
            if step_pattern.lower() in current_step_name.lower():
                required_role = role
                break
        
        # If we found a matching role requirement
        if required_role:
            if required_role in user_roles:
                logger.info(f"User {user_id} ({user_roles}) can see proposal {proposal.id} at step '{current_step_name}' (requires {required_role})")
                return True
            else:
                logger.debug(f"User {user_id} ({user_roles}) cannot see proposal {proposal.id} at step '{current_step_name}' (requires {required_role})")
                return False
        
        # For proposals at stages we don't recognize, check general approval authority
        approver_roles = ['gm', 'vp', 'evp', 'deputy_ceo', 'ceo', 'finance-manager', 'approver']
        if any(role in approver_roles for role in user_roles):
            # Show to approvers if it's in a pending state
            if proposal.status in ["submitted", "pending_approval"]:
                logger.info(f"User {user_id} ({user_roles}) can see proposal {proposal.id} - general approver authority")
                return True
        
        # For initiators, only show if they created the proposal (for tracking purposes)
        if "initiator" in user_roles and proposal.created_by == user_id:
            logger.info(f"User {user_id} can see own proposal {proposal.id}")
            return True
        
        # Default: don't show
        logger.debug(f"User {user_id} ({user_roles}) cannot see proposal {proposal.id} at step '{current_step_name}'")
        return False
        
    except Exception as e:
        logger.error(f"Error checking approval visibility for user {user_id}, proposal {proposal.id}: {e}")
        # On error, err on the side of caution and don't show
        return False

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

class HoldRequest(BaseModel):
    """Request body for putting approval on hold"""
    reason: str = Field(..., description="Reason for holding")
    expected_resume_date: Optional[datetime] = Field(None, description="Expected date to resume")

class ProposalDetails(BaseModel):
    """Detailed proposal information for approvals"""
    proposal_id: str
    proposal_no: str
    category: str  # budgeted/unbudgeted
    category_display: str
    
    # Budget information
    budget_available: float  # From AOP project if budgeted, 0 if unbudgeted
    budget_available_display: str
    budget_requested: float  # Amount requested
    budget_requested_display: str
    
    # AOP Project info (if budgeted)
    aop_project_id: Optional[str] = None
    aop_project_name: Optional[str] = None
    aop_project_no: Optional[str] = None
    wbs_number: Optional[str] = None
    
    # Department info
    department_id: Optional[str] = None
    department_name: Optional[str] = None
    
    # Financial details
    fiscal_year: int
    cost_breakdown: Optional[Dict[str, Any]] = None  # CAPEX/OPEX breakdown
    total_capex: float
    total_opex: float
    total_cost: float
    
    # Additional proposal fields
    justification: Optional[str] = None
    payback_roi: Optional[str] = None
    notes_for_approval: Optional[str] = None
    
    # Attachment count
    attachment_count: int = 0

class TATMetrics(BaseModel):
    """TAT (Total Approval Time) metrics"""
    total_elapsed_days: float = Field(..., description="Total days since submission")
    business_days: int = Field(..., description="Business days elapsed")
    days_at_current_stage: float = Field(..., description="Days pending at current stage")
    sla_status: str = Field(..., description="SLA compliance status: on_track, at_risk, breached")
    sla_percentage: float = Field(..., description="Percentage of SLA consumed")
    target_days: int = Field(..., description="SLA target days based on priority")

class ApprovalRequestResponse(BaseModel):
    """Response model for approval request"""
    id: str  # This is the approval request ID (same as proposal ID for now)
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
    
    # Proposal details (NEW)
    proposal_details: Optional[ProposalDetails] = None
    
    # TAT metrics (NEW)
    tat_metrics: Optional[TATMetrics] = None

# ============================================================================
# Approval Endpoints  
# ============================================================================

@router.get(
    "",
    summary="Get All Approval Requests",
    description="Get approval requests pending for the current user based on their role and approval authority",
    response_model=List[ApprovalRequestResponse]
)
async def get_approval_requests(
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by status"),
    limit: int = Query(100, ge=1, le=1000, description="Maximum results"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """
    Get all approval requests with real workflow information.
    
    This endpoint fetches CapEx proposals that have active workflows
    and returns real workflow step information.
    """
    # Check permission
    rbac_service = RbacService(session=session, current_user_id=current_user.id)
    has_permission, role_names, message = await rbac_service.check_user_permission(
        user_id=current_user.id,
        permission_key="capex.read"
    )
    
    if not has_permission:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied. {message}"
        )
    
    account_id = current_user.account_id
    user_id = current_user.id
    
    try:
        capex_service = CapExProposalService(session)
        aop_project_service = AOPProjectService(session)
        workflow_query_service = WorkflowQueryService(session)
        approval_matrix_service = ApprovalMatrixService(session)
        tat_service = TATCalculationService(session)
        user_service = UserService(session)
        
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
        
        # Get user's roles and permissions to filter approvals they can act on
        from core_platform.repositories.core.user_role import UserRoleRepository
        from core_platform.repositories.core.role import RoleRepository
        
        user_role_repo = UserRoleRepository(session)
        
        # Get user's roles directly
        roles = await user_role_repo.get_user_roles(user_id, account_id=account_id)
        user_roles = []
        user_permissions = []
        
        for role in roles:
            user_roles.append(role.slug)
            # Get permissions for this role
            if hasattr(role, 'role_permissions'):
                for rp in role.role_permissions:
                    if rp.permission and rp.permission.key not in user_permissions:
                        user_permissions.append(rp.permission.key)
        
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
            
            # Build proposal details
            proposal_details = None
            try:
                # Initialize budget information
                budget_available = 0.0
                aop_project_name = None
                aop_project_no = None
                wbs_number = None
                department_name = None
                
                # If budgeted, fetch AOP project details
                if proposal.aop_project_id:
                    aop_project = await aop_project_service.get_project(
                        proposal.aop_project_id,
                        account_id
                    )
                    if aop_project:
                        aop_project_name = aop_project.name
                        aop_project_no = aop_project.project_no
                        wbs_number = aop_project.wbs_number
                        
                        # Get budget for the fiscal year
                        year_allocation = aop_project.get_year_allocation(proposal.fiscal_year)
                        if year_allocation:
                            # Budget available = planned - actuals - estimate
                            budget_available = float(year_allocation.balance)
                        
                        # Get department name if available
                        if aop_project.department_entity:
                            department_name = aop_project.department_entity.name
                
                # If not from AOP, try to get department from proposal
                if not department_name and proposal.department:
                    department_name = proposal.department.name if hasattr(proposal.department, 'name') else "Finance"
                
                # Calculate totals from cost breakdown
                total_capex = float(proposal.total_capex) if hasattr(proposal, 'total_capex') else float(proposal.amount)
                total_opex = float(proposal.total_opex) if hasattr(proposal, 'total_opex') else 0.0
                total_cost = float(proposal.total_cost) if hasattr(proposal, 'total_cost') else float(proposal.amount)
                
                # Count attachments
                attachment_count = len(proposal.attachments) if hasattr(proposal, 'attachments') and proposal.attachments else 0
                
                proposal_details = ProposalDetails(
                    proposal_id=str(proposal.id),
                    proposal_no=proposal.proposal_no,
                    category=proposal.category,
                    category_display="Budgeted" if proposal.category == "budgeted" else "Unbudgeted",
                    
                    # Budget information (values already in Lacs)
                    budget_available=budget_available,
                    budget_available_display=f"₹{budget_available:.1f}L",
                    budget_requested=float(proposal.amount),
                    budget_requested_display=f"₹{float(proposal.amount):.1f}L",
                    
                    # AOP Project info
                    aop_project_id=str(proposal.aop_project_id) if proposal.aop_project_id else None,
                    aop_project_name=aop_project_name,
                    aop_project_no=aop_project_no,
                    wbs_number=wbs_number,
                    
                    # Department info
                    department_id=str(proposal.department_id) if proposal.department_id else None,
                    department_name=department_name or "Finance",
                    
                    # Financial details
                    fiscal_year=proposal.fiscal_year,
                    cost_breakdown=proposal.cost_breakdown if hasattr(proposal, 'cost_breakdown') else None,
                    total_capex=total_capex,
                    total_opex=total_opex,
                    total_cost=total_cost,
                    
                    # Additional fields
                    justification=proposal.justification if hasattr(proposal, 'justification') else None,
                    payback_roi=proposal.payback_roi if hasattr(proposal, 'payback_roi') else None,
                    # Combine notes_for_approval with additional_context if both exist
                    notes_for_approval=(
                        proposal.notes_for_approval if hasattr(proposal, 'notes_for_approval') and proposal.notes_for_approval
                        else proposal.additional_context if hasattr(proposal, 'additional_context') and proposal.additional_context
                        else None
                    ),
                    
                    attachment_count=attachment_count
                )
            except Exception as e:
                logger.warning(f"Could not build proposal details for {proposal.id}: {e}")
                # Continue without proposal details if there's an error
            
            # Calculate TAT metrics
            tat_metrics = None
            try:
                if proposal.submitted_at:
                    tat_data = await tat_service.calculate_proposal_tat(
                        proposal.id,
                        account_id
                    )
                    if tat_data and tat_data.get("sla_status"):
                        tat_metrics = TATMetrics(
                            total_elapsed_days=tat_data.get("total_elapsed_days", 0),
                            business_days=tat_data.get("business_days", 0),
                            days_at_current_stage=tat_data.get("days_at_current_stage", 0),
                            sla_status=tat_data["sla_status"]["status"],
                            sla_percentage=tat_data["sla_status"]["percentage"],
                            target_days=tat_data["sla_status"]["target_days"]
                        )
            except Exception as e:
                logger.warning(f"Could not calculate TAT for {proposal.id}: {e}")
            
            # Get user information if available
            requester_name = "Unknown User"
            requester_email = "noemail@company.com"
            if proposal.submitted_by:
                try:
                    user = await user_service.get_user_by_id(proposal.submitted_by)
                    if user:
                        # Build name from first_name and last_name or use email
                        if hasattr(user, 'first_name') and hasattr(user, 'last_name'):
                            requester_name = f"{user.first_name or ''} {user.last_name or ''}".strip()
                        if not requester_name or requester_name == "":
                            requester_name = user.email.split('@')[0]
                        requester_email = user.email
                except Exception as e:
                    logger.warning(f"Could not fetch user info for {proposal.submitted_by}: {e}")
            
            # Get department name if available
            department_name = "Unknown Department"
            if hasattr(proposal, 'department') and proposal.department:
                department_name = proposal.department.name
            elif hasattr(proposal, 'department_id') and proposal.department_id:
                # If department relationship not loaded, just use a default
                department_name = "Operations"  # Default department
            
            # Build approval request response
            approval_request = ApprovalRequestResponse(
                id=str(proposal.id),
                proposal_name=proposal.name or "Untitled Proposal",
                requester_name=requester_name,
                requester_email=requester_email,
                amount=amount_in_lacs,
                amount_display=amount_display,
                status=proposal.status,
                status_display=status_display,
                priority=proposal.priority or "medium",
                priority_display=priority_display,
                department=department_name,
                created_at=proposal.created_at.isoformat(),
                submitted_at=proposal.submitted_at.isoformat() if proposal.submitted_at else None,
                description=proposal.description or "No description provided",
                workflow_run_id=str(proposal.workflow_run_id) if proposal.workflow_run_id else None,
                current_step=current_step,
                total_steps=total_steps,
                current_step_name=current_step_name,
                step_run_id=current_step_run_id,
                next_approver=next_approver,
                approval_workflow=approval_workflow,
                proposal_details=proposal_details,  # Include proposal details
                tat_metrics=tat_metrics  # Include TAT metrics
            )
            
            # Filter: Only show approvals that this user can act on
            should_include = await should_user_see_approval(
                proposal, user_roles, user_permissions, current_step_name, user_id, session
            )
            
            if should_include:
                approval_requests.append(approval_request)
        
        # Sort by created date descending
        approval_requests.sort(key=lambda x: x.created_at, reverse=True)
        
        return approval_requests[:limit]
        
    except Exception as e:
        logger.error(f"Error getting approval requests: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Unable to load approval requests. Please try again or contact support if the issue persists.",
                "code": "APPROVAL_LOAD_ERROR",
                "support_id": str(uuid4())[:8]  # Short ID for support reference
            }
        )

@router.post(
    "/requests/{request_id}/approve",
    summary="Approve Request",
    description="Approve a proposal by its ID. Requires approval authority."
)
async def approve_request(
    request_id: str,
    body: ApprovalRequest = ApprovalRequest(),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """
    Approve a proposal request.
    
    Finds the current workflow step and approves it.
    """
    # Check permission
    rbac_service = RbacService(session=session, current_user_id=current_user.id)
    has_permission, role_names, message = await rbac_service.check_user_permission(
        user_id=current_user.id,
        permission_key="capex.approve"
    )
    
    if not has_permission:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied. {message}"
        )
    
    account_id = current_user.account_id
    user_id = current_user.id
    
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
        if "not found" in str(e).lower():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "message": "Approval request not found or already processed.",
                    "code": "REQUEST_NOT_FOUND"
                }
            )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Unable to approve the request. Please refresh and try again.",
                "code": "APPROVAL_FAILED",
                "request_id": request_id
            }
        )

@router.post(
    "/requests/{request_id}/reject",
    summary="Reject Request", 
    description="Reject a proposal by its ID. Requires approval authority."
)
async def reject_request(
    request_id: str,
    body: RejectionRequest,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """
    Reject a proposal request.
    
    Finds the current workflow step and rejects it.
    """
    # Check permission
    rbac_service = RbacService(session=session, current_user_id=current_user.id)
    has_permission, role_names, message = await rbac_service.check_user_permission(
        user_id=current_user.id,
        permission_key="capex.approve"
    )
    
    if not has_permission:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied. {message}"
        )
    
    account_id = current_user.account_id
    user_id = current_user.id
    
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
        if "not found" in str(e).lower():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "message": "Approval request not found or already processed.",
                    "code": "REQUEST_NOT_FOUND"
                }
            )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Unable to reject the request. Please refresh and try again.",
                "code": "REJECTION_FAILED",
                "request_id": request_id
            }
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
    current_user: CurrentUser = Depends(get_current_user)
):
    """
    Approve a specific workflow step.
    
    Used when you have the exact step run ID.
    """
    # Check permission
    rbac_service = RbacService(session=session, current_user_id=current_user.id)
    has_permission, role_names, message = await rbac_service.check_user_permission(
        user_id=current_user.id,
        permission_key="capex.approve"
    )
    
    if not has_permission:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied. {message}"
        )
    
    account_id = current_user.account_id
    user_id = current_user.id
    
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
    current_user: CurrentUser = Depends(get_current_user)
):
    """
    Reject a specific workflow step.
    
    Used when you have the exact step run ID.
    """
    # Check permission
    rbac_service = RbacService(session=session, current_user_id=current_user.id)
    has_permission, role_names, message = await rbac_service.check_user_permission(
        user_id=current_user.id,
        permission_key="capex.approve"
    )
    
    if not has_permission:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied. {message}"
        )
    
    account_id = current_user.account_id
    user_id = current_user.id
    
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

@router.post(
    "/requests/{request_id}/hold",
    summary="Put Request On Hold",
    description="Put an approval request on hold. Requires approval authority."
)
async def hold_request(
    request_id: str,
    body: HoldRequest,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """
    Put an approval request on hold.
    
    This pauses the approval workflow until released.
    """
    # Check permission
    rbac_service = RbacService(session=session, current_user_id=current_user.id)
    has_permission, role_names, message = await rbac_service.check_user_permission(
        user_id=current_user.id,
        permission_key="capex.approve"
    )
    
    if not has_permission:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied. {message}"
        )
    
    account_id = current_user.account_id
    user_id = current_user.id
    
    try:
        # Get the proposal
        capex_service = CapExProposalService(session)
        proposal = await capex_service.get_proposal(UUID(request_id))
        
        if not proposal:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Request {request_id} not found"
            )
        
        # Check if proposal can be put on hold
        if proposal.status not in ['submitted', 'pending_approval']:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot put request on hold in {proposal.status} status"
            )
        
        # Update proposal status to on_hold
        updated_proposal = await capex_service.update_proposal(
            session=session,
            proposal_id=UUID(request_id),
            updated_by=user_id,
            status='on_hold',
            workflow_state={
                **proposal.workflow_state,
                'previous_status': proposal.status,  # Store the previous status
                'hold_reason': body.reason,
                'held_by': str(user_id),
                'held_at': datetime.utcnow().isoformat(),
                'expected_resume_date': body.expected_resume_date.isoformat() if body.expected_resume_date else None
            }
        )
        
        if not updated_proposal:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to put request on hold"
            )
        
        # If there's an active workflow, pause it and record in step
        if proposal.workflow_run_id:
            workflow_service = WorkflowExecutionService(session)
            
            # Find the current step run to record the hold action
            from core_platform.repositories.workflow.step_run import StepRunRepository
            step_repo = StepRunRepository(session)
            
            logger.info(f"Looking for current step in workflow run {proposal.workflow_run_id}")
            current_step = await step_repo.get_current_step(proposal.workflow_run_id)
            
            if current_step:
                logger.info(f"Found current step: {current_step.step_name} (status: {current_step.status})")
                
                # Record hold action in step result
                hold_result = {
                    "action": "hold",
                    "reason": body.reason,
                    "timestamp": datetime.utcnow().isoformat(),
                    "user_id": str(user_id),
                    "previous_status": current_step.status,
                    "metadata": {
                        "expected_resume_date": body.expected_resume_date.isoformat() if body.expected_resume_date else None
                    }
                }
                
                # Merge with existing result data
                existing_result = current_step.result or {}
                existing_result.update(hold_result)
                current_step.result = existing_result
                current_step.status = "paused"
                
                logger.info(f"Updated step {current_step.id} with hold action")
                await session.flush()
            else:
                logger.warning(f"No active step found for workflow run {proposal.workflow_run_id}")
            
            await workflow_service.pause_workflow(
                workflow_run_id=proposal.workflow_run_id,
                user_id=user_id,
                reason=body.reason
            )
        
        return {
            "success": True,
            "message": f"Request {request_id} has been put on hold",
            "status": "on_hold",
            "held_by": str(user_id),
            "reason": body.reason
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error putting request {request_id} on hold: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Unable to put the request on hold. Please ensure you have the required permissions.",
                "code": "HOLD_FAILED",
                "request_id": request_id
            }
        )

@router.post(
    "/requests/{request_id}/release", 
    summary="Release Hold on Request",
    description="Release a held approval request to resume workflow. Requires approval authority."
)
async def release_request(
    request_id: str,
    comment: Optional[str] = None,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """
    Release a held approval request.
    
    This resumes the approval workflow.
    """
    # Check permission
    rbac_service = RbacService(session=session, current_user_id=current_user.id)
    has_permission, role_names, message = await rbac_service.check_user_permission(
        user_id=current_user.id,
        permission_key="capex.approve"
    )
    
    if not has_permission:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied. {message}"
        )
    
    account_id = current_user.account_id
    user_id = current_user.id
    
    try:
        # Get the proposal
        capex_service = CapExProposalService(session)
        proposal = await capex_service.get_proposal(UUID(request_id))
        
        if not proposal:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Request {request_id} not found"
            )
        
        # Check if proposal is on hold
        if proposal.status != 'on_hold':
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Request is not on hold (current status: {proposal.status})"
            )
        
        # Determine the status to return to
        previous_status = proposal.workflow_state.get('previous_status', 'pending_approval')
        
        # Update proposal status
        updated_proposal = await capex_service.update_proposal(
            session=session,
            proposal_id=UUID(request_id),
            updated_by=user_id,
            status=previous_status,
            workflow_state={
                **proposal.workflow_state,
                'released_by': str(user_id),
                'released_at': datetime.utcnow().isoformat(),
                'release_comment': comment
            }
        )
        
        if not updated_proposal:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to release request from hold"
            )
        
        # If there's a paused workflow, resume it and record in step
        if proposal.workflow_run_id:
            workflow_service = WorkflowExecutionService(session)
            
            # Find the current step run to record the release action
            from core_platform.repositories.workflow.step_run import StepRunRepository
            step_repo = StepRunRepository(session)
            
            logger.info(f"Looking for current step in workflow run {proposal.workflow_run_id}")
            current_step = await step_repo.get_current_step(proposal.workflow_run_id)
            
            if current_step:
                logger.info(f"Found current step: {current_step.step_name} (status: {current_step.status})")
                
                # Get the previous status from the hold action if available
                existing_result = current_step.result or {}
                previous_status = existing_result.get("previous_status", "pending")
                
                # Record release action in step result
                release_result = {
                    "action": "release",
                    "reason": comment or "Released from hold",
                    "timestamp": datetime.utcnow().isoformat(), 
                    "user_id": str(user_id),
                    "restored_status": previous_status,
                    "metadata": {}
                }
                
                # Merge with existing result data
                existing_result.update(release_result)
                current_step.result = existing_result
                
                # Restore step to its previous status
                current_step.status = previous_status
                
                logger.info(f"Updated step {current_step.id} with release action, restored to status: {previous_status}")
                await session.flush()
            else:
                logger.warning(f"No active step found for workflow run {proposal.workflow_run_id}")
            
            await workflow_service.resume_workflow(
                workflow_run_id=proposal.workflow_run_id,
                user_id=user_id
            )
        
        return {
            "success": True,
            "message": f"Request {request_id} has been released from hold",
            "status": previous_status,
            "released_by": str(user_id)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error releasing request {request_id} from hold: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Unable to release the request from hold. Please refresh and try again.",
                "code": "RELEASE_FAILED",
                "request_id": request_id
            }
        )

@router.get(
    "/pending",
    summary="Get My Pending Approvals",
    description="Get approvals specifically pending for the current user's action based on workflow step"
)
async def get_pending_approvals(
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """
    Get approval requests pending for the current user.
    
    Returns only items the user can approve.
    """
    # Check permission
    rbac_service = RbacService(session=session, current_user_id=current_user.id)
    has_permission, role_names, message = await rbac_service.check_user_permission(
        user_id=current_user.id,
        permission_key="capex.approve"
    )
    
    if not has_permission:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied. {message}"
        )
    
    account_id = current_user.account_id
    user_id = current_user.id
    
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
    current_user: CurrentUser = Depends(get_current_user)
):
    account_id = current_user.account_id
    user_id = current_user.id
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

# ============================================================================
# TAT Dashboard Endpoints
# ============================================================================

@router.get(
    "/tat/dashboard",
    summary="Get TAT Dashboard Data",
    description="Get comprehensive TAT metrics and analytics for approvals"
)
async def get_tat_dashboard(
    workspace_id: Optional[str] = Query(None, description="Filter by workspace"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    account_id = current_user.account_id
    user_id = current_user.id
    """
    Get TAT (Total Approval Time) dashboard data.
    
    Returns:
    - Summary metrics (avg approval time, total proposals)
    - Stage-level performance metrics
    - Currently pending proposals with days waiting
    - SLA compliance statistics
    """
    try:
        tat_service = TATCalculationService(session)
        
        workspace_uuid = UUID(workspace_id) if workspace_id else None
        
        dashboard_data = await tat_service.get_tat_dashboard_data(
            account_id=account_id,
            workspace_id=workspace_uuid
        )
        
        return dashboard_data
        
    except Exception as e:
        logger.error(f"Error getting TAT dashboard: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get TAT dashboard: {str(e)}"
        )

@router.get(
    "/tat/stage-metrics",
    summary="Get Stage-Level TAT Metrics",
    description="Get detailed TAT metrics broken down by approval stage"
)
async def get_stage_tat_metrics(
    days: int = Query(30, description="Number of days to analyze"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    account_id = current_user.account_id
    user_id = current_user.id
    """
    Get stage-level TAT metrics showing performance per approval stage.
    
    Returns metrics like:
    - Average approval time per stage
    - Min/Max approval times
    - Bottleneck identification
    """
    try:
        tat_service = TATCalculationService(session)
        
        from datetime import datetime, timedelta
        date_from = datetime.utcnow() - timedelta(days=days)
        
        stage_metrics = await tat_service.get_stage_performance_metrics(
            account_id=account_id,
            date_from=date_from
        )
        
        # Identify bottleneck (stage with highest average time)
        bottleneck_stage = None
        if stage_metrics:
            bottleneck_stage = max(stage_metrics, key=lambda x: x.get("avg_days", 0))
        
        return {
            "period_days": days,
            "stage_metrics": stage_metrics,
            "bottleneck_stage": bottleneck_stage.get("stage_name") if bottleneck_stage else None,
            "bottleneck_avg_days": bottleneck_stage.get("avg_days") if bottleneck_stage else 0
        }
        
    except Exception as e:
        logger.error(f"Error getting stage TAT metrics: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get stage TAT metrics: {str(e)}"
        )