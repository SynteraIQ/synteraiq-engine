"""
Workflow Approval Dashboard Router

Generic workflow approval endpoints for user dashboard.
Provides:
- Pending approvals assigned to user
- Submitted approvals with status tracking
- Summary counts for badges
"""

from typing import Dict, Any, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Path
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import CurrentUser, get_current_user
from api_gateway.dependencies.service_handler import ServiceHandler
from core_platform.db.async_session import get_async_session
from core_platform.services.workflow.execution.approval_dashboard_service import ApprovalDashboardService
from api_gateway.middleware.authorization import PermissionChecker

router = APIRouter(prefix="/workflows/approvals", tags=["Workflow Approvals"])


@router.get("/pending")
async def get_pending_approvals(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    entity_type: Optional[str] = Query(None, description="Filter by entity type"),
    _: bool = Depends(PermissionChecker("workflow.approval.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get approvals pending for the current user.
    
    Returns list of approvals waiting for the user's action with basic information:
    - Title, status, entity type
    - Requester name
    - Requested date, priority, timeout
    """
    handler = ServiceHandler(session, current_user)
    
    service_result = await handler.execute_service(
        service_class=ApprovalDashboardService,
        method_name="get_my_pending_approvals",
        user_id=current_user.id,
        workspace_id=current_user.workspace_id,
        page=page,
        page_size=page_size,
        entity_type=entity_type
    )
    
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "PENDING_ERROR"
        )
    
    return handler.success_response(
        data=service_result.data.get("items", []),
        message=service_result.message,
        meta={
            "pagination": {
                "page": service_result.data.get("page", 1),
                "page_size": service_result.data.get("page_size", 20),
                "total": service_result.data.get("total", 0),
                "total_pages": service_result.data.get("total_pages", 1)
            }
        }
    )


@router.get("/submitted")
async def get_submitted_approvals(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    status: Optional[str] = Query(None, description="Filter by status"),
    _: bool = Depends(PermissionChecker("workflow.approval.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get approval requests submitted by the current user.
    
    Returns detailed workflow chain for each submission:
    - Overall workflow status
    - Each approval step with status, approver names, timestamps
    - Current step indicator
    """
    handler = ServiceHandler(session, current_user)
    
    service_result = await handler.execute_service(
        service_class=ApprovalDashboardService,
        method_name="get_my_submitted_approvals",
        user_id=current_user.id,
        workspace_id=current_user.workspace_id,
        page=page,
        page_size=page_size,
        status=status
    )
    
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "SUBMITTED_ERROR"
        )
    
    return handler.success_response(
        data=service_result.data.get("items", []),
        message=service_result.message,
        meta={
            "pagination": {
                "page": service_result.data.get("page", 1),
                "page_size": service_result.data.get("page_size", 20),
                "total": service_result.data.get("total", 0),
                "total_pages": service_result.data.get("total_pages", 1)
            }
        }
    )


@router.get("/summary")
async def get_approval_summary(
    _: bool = Depends(PermissionChecker("workflow.approval.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get quick count summary for dashboard badges.
    
    Returns:
    - pending_for_me: Approvals waiting for user
    - submitted_pending: User's submitted approvals still pending
    - submitted_approved: User's submitted approvals that were approved
    - submitted_rejected: User's submitted approvals that were rejected
    """
    handler = ServiceHandler(session, current_user)
    
    service_result = await handler.execute_service(
        service_class=ApprovalDashboardService,
        method_name="get_approval_summary",
        user_id=current_user.id,
        workspace_id=current_user.workspace_id
    )
    
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "SUMMARY_ERROR"
        )
    
    return handler.success_response(
        data=service_result.data,
        message=service_result.message
    )


@router.get("/{approval_request_id}")
async def get_approval_detail(
    approval_request_id: UUID = Path(..., description="Approval Request ID"),
    _: bool = Depends(PermissionChecker("workflow.approval.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get detailed information about a specific approval request.
    
    Includes full context, history, and metadata.
    """
    handler = ServiceHandler(session, current_user)
    
    from core_platform.repositories.workflow import ApprovalRequestRepository
    
    try:
        repo = ApprovalRequestRepository(session)
        approval_request = await repo.get_by_id(approval_request_id)
        
        if not approval_request:
            handler.error_response(
                message="Approval request not found",
                code="NOT_FOUND",
                status_code=404
            )
        
        # Check access - user must be either assigned approver or submitter
        user_id_str = str(current_user.id)
        is_approver = user_id_str in approval_request.assigned_to
        is_submitter = approval_request.submitter_id == current_user.id
        
        if not (is_approver or is_submitter):
            handler.error_response(
                message="Access denied",
                code="FORBIDDEN",
                status_code=403
            )
        
        # Get submitter name
        submitter_name = "Unknown"
        if approval_request.submitter:
            submitter_name = f"{approval_request.submitter.first_name} {approval_request.submitter.last_name}".strip() or approval_request.submitter.email
        
        # Get decider name if decided
        decided_by_name = None
        if approval_request.decided_by:
            from core_platform.repositories.core import UserRepository
            user_repo = UserRepository(session)
            decider = await user_repo.get_by_id(approval_request.decided_by)
            if decider:
                decided_by_name = f"{decider.first_name} {decider.last_name}".strip() or decider.email
        
        data = {
            "approval_request_id": str(approval_request.id),
            "workflow_run_id": str(approval_request.workflow_run_id),
            "step_id": approval_request.step_id,
            "sequence_number": approval_request.sequence_number,
            "status": approval_request.status,
            "priority": approval_request.priority,
            "title": approval_request.title,
            "description": approval_request.description,
            "entity_type": approval_request.entity_type,
            "entity_id": str(approval_request.entity_id) if approval_request.entity_id else None,
            "assigned_to": approval_request.assigned_to,
            "submitter_id": str(approval_request.submitter_id) if approval_request.submitter_id else None,
            "submitter_name": submitter_name,
            "decided_by": str(approval_request.decided_by) if approval_request.decided_by else None,
            "decided_by_name": decided_by_name,
            "decided_at": approval_request.decided_at.isoformat() if approval_request.decided_at else None,
            "decision": approval_request.decision,
            "comment": approval_request.comment,
            "timeout_at": approval_request.timeout_at.isoformat() if approval_request.timeout_at else None,
            "created_at": approval_request.created_at.isoformat() if approval_request.created_at else None,
            "updated_at": approval_request.updated_at.isoformat() if approval_request.updated_at else None,
            "metadata": approval_request.additional_metadata
        }
        
        return handler.success_response(
            data=data,
            message="Approval request retrieved successfully"
        )
        
    except Exception as e:
        handler.error_response(
            message=f"Failed to get approval request: {str(e)}",
            code="INTERNAL_ERROR",
            status_code=500
        )

