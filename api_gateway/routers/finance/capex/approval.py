"""
Approval Router - Migrated to ServiceHandler

Complete migration to the ServiceHandler pattern.
Handles approval workflows and delegation.
"""

from typing import Dict, Any, List, Optional
from uuid import UUID
from datetime import datetime

from fastapi import APIRouter, Depends, Query, Body, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.dependencies.auth import CurrentUser, get_current_user
from api_gateway.dependencies.context_resolver import resolve_context, ResolvedContext
from core_platform.db.async_session import get_async_session
from api_gateway.validators.finance.capex.approval import ApprovalValidator
from api_gateway.mappers.finance.capex.approval import ApprovalMapper
from api_gateway.middleware.authorization import PermissionChecker
from core_platform.middleware.rbac_access_middleware import RBACAccessMiddleware
from api_gateway.contracts.v1.common.pagination import (
    PaginationParams,
    SearchParams,
    PaginationMeta
)
from api_gateway.utils.pagination_helper import build_paginated_response

from core_platform.services.finance.capex import ApprovalService
router = APIRouter(prefix="/playbooks/{playbook_slug}/approvals", tags=["Approvals"])


# ============================================================================
# REMOVED: Helper functions moved to ApprovalMapper (46 lines)
# ✅ Use: ApprovalMapper.transform_entity_to_response() and
#         ApprovalMapper.transform_entities_to_response() instead
# ============================================================================

# ============================================================================
# List All Approvals
# ============================================================================
# ============================================================================
# REMOVED: GET "" endpoint (89 lines)
# ❌ DUPLICATE of GET "/search" below with different parameters
# ✅ Use: GET "/search?status=pending" for all approval listing/searching
# ============================================================================

# ============================================================================
# Search/List Approvals (MAIN ENDPOINT - handles all listing/searching)
# ============================================================================
@router.get("/search")
async def search_approvals_get(
    # Text search
    search: Optional[str] = Query(None, description="Search in approval description"),
    # User filter
    my_approvals: bool = Query(False, description="Show only my approvals (assigned to me)"),
    # Filters
    status: Optional[str] = Query(None, description="Filter by status"),
    category: Optional[str] = Query(None, description="Filter by category (budgeted/unbudgeted)"),
    level: Optional[str] = Query(None, description="Filter by approval level"),
    approver_id: Optional[UUID] = Query(None, description="Filter by approver"),
    entity_type: Optional[str] = Query(None, description="Filter by entity type"),
    entity_id: Optional[UUID] = Query(None, description="Filter by entity ID"),
    # Date range
    date_from: Optional[datetime] = Query(None, description="Filter approvals from date"),
    date_to: Optional[datetime] = Query(None, description="Filter approvals to date"),
    # Sorting
    sort_by: str = Query("started_at", description="Sort field"),
    sort_order: str = Query("desc", description="Sort order (asc/desc)"),
    # Pagination
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    # Dependencies
    _: bool = Depends(PermissionChecker("capex.approval.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Search approvals with query parameters."""

    handler = ServiceHandler(session, current_user)

    # Determine user_id filter (if my_approvals=true)
    filter_user_id = current_user.id if my_approvals else approver_id

    # ✅ Use ApprovalService.list_approvals (SINGLE service for all approval operations)
    service_result = await handler.execute_service(
        service_class=ApprovalService,
        method_name="list_approvals",
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        user_id=filter_user_id,  # ✅ Filter by user if my_approvals=true
        status=status,
        category=category,  # ✅ Pass category filter
        level=level,
        approver_id=approver_id,
        entity_type=entity_type,
        entity_id=entity_id,
        search_term=search,
        date_from=date_from,
        date_to=date_to,
        sort_by=sort_by,
        sort_order=sort_order,
        limit=page_size,
        offset=(page - 1) * page_size
    )

    if not service_result.success:
        return handler.error_response(
            message=service_result.message,
            code="SEARCH_ERROR"
        )

    # Service already returns enriched dicts (not entities)
    # No transformation needed - use as is
    items = service_result.data.get("items", [])
    total = service_result.data.get("total", 0)

    # Build filters_applied metadata
    filters_applied = {}
    if my_approvals:
        filters_applied["my_approvals"] = True
    if status:
        filters_applied["status"] = status
    if category:
        filters_applied["category"] = category
    if level:
        filters_applied["level"] = level
    if approver_id:
        filters_applied["approver_id"] = str(approver_id)
    if entity_type:
        filters_applied["entity_type"] = entity_type
    if entity_id:
        filters_applied["entity_id"] = str(entity_id)
    if date_from or date_to:
        filters_applied["date_range"] = {
            "from": date_from.isoformat() if date_from else None,
            "to": date_to.isoformat() if date_to else None
        }
    if search:
        filters_applied["search"] = search

    return build_paginated_response(
        handler=handler,
        data=items,
        message=f"Found {len(items)} approvals",
        page=page,
        page_size=page_size,
        total=total,
        filters_applied=filters_applied
    )


# ============================================================================
# REMOVED: POST "/search" endpoint (68 lines)
# ❌ DUPLICATE of GET "/search" above
# ✅ Use: GET "/search?status=pending&search=..." instead
# ============================================================================

# ============================================================================
# Approve Workflow Step (NEW - delegates to workflow execution)
# ============================================================================
@router.post("/{workflow_run_id}/approve")
async def approve_workflow_step(
    workflow_run_id: UUID,
    request_body: Dict[str, Any] = Body(default={}),
    _: bool = Depends(PermissionChecker("capex.approval.approve")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Approve the current pending step in a workflow.

    This endpoint delegates to the generic workflow execution service.
    It finds the current pending step and completes it with 'approved' decision.
    """
    handler = ServiceHandler(session, current_user)

    # Get comment from request body
    comment = request_body.get("reason") or request_body.get("comment", "Approved")

    # Use WorkflowApprovalService directly
    from core_platform.services.workflow.execution import WorkflowApprovalService

    service_result = await handler.execute_service(
        service_class=WorkflowApprovalService,
        method_name="approve_workflow_step",
        workflow_run_id=workflow_run_id,
        user_id=current_user.id,
        comment=comment
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "APPROVE_ERROR"
        )

    return handler.success_response(
        data=service_result.data,
        message="Step approved successfully"
    )


# ============================================================================
# Reject Workflow Step (NEW - delegates to workflow execution)
# ============================================================================
@router.post("/{workflow_run_id}/reject")
async def reject_workflow_step(
    workflow_run_id: UUID,
    request_body: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("capex.approval.approve")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Reject the current pending step in a workflow.

    This endpoint delegates to the generic workflow execution service.
    It finds the current pending step and completes it with 'rejected' decision.
    """
    handler = ServiceHandler(session, current_user)

    # Get reason from request body (required for rejection)
    reason = request_body.get("reason") or request_body.get("comment", "Rejected")

    # Use WorkflowApprovalService directly
    from core_platform.services.workflow.execution import WorkflowApprovalService

    service_result = await handler.execute_service(
        service_class=WorkflowApprovalService,
        method_name="reject_workflow_step",
        workflow_run_id=workflow_run_id,
        user_id=current_user.id,
        reason=reason
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "REJECT_ERROR"
        )

    return handler.success_response(
        data=service_result.data,
        message="Step rejected successfully"
    )



# ============================================================================
# Hold Workflow (NEW - delegates to workflow execution)
# ============================================================================
@router.post("/{workflow_run_id}/hold")
async def hold_workflow(
    workflow_run_id: UUID,
    request: Optional[Dict[str, Any]] = Body(None),
    _: bool = Depends(PermissionChecker("capex.approval.approve")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Put a workflow on hold (pause it).

    This endpoint delegates to the generic workflow execution service.
    """
    handler = ServiceHandler(session, current_user)

    # Extract reason from request body
    reason = request.get("reason") if request else None

    # Use WorkflowOrchestrationService directly
    from core_platform.services.workflow.execution import WorkflowOrchestrationService

    service_result = await handler.execute_service(
        service_class=WorkflowOrchestrationService,
        method_name="pause_workflow",
        workflow_run_id=workflow_run_id,
        user_id=current_user.id,
        reason=reason
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "HOLD_ERROR"
        )

    return handler.success_response(
        data=service_result.data if isinstance(service_result.data, dict) else {"status": "on_hold"},
        message="Workflow paused successfully"
    )


# ============================================================================
# Release Workflow (NEW - delegates to workflow execution)
# ============================================================================
@router.post("/{workflow_run_id}/release")
async def release_workflow(
    workflow_run_id: UUID,
    request: Optional[Dict[str, Any]] = Body(None),
    _: bool = Depends(PermissionChecker("capex.approval.approve")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Release a workflow from hold (resume it).

    This endpoint delegates to the generic workflow execution service.
    """
    handler = ServiceHandler(session, current_user)

    # Use WorkflowOrchestrationService directly
    from core_platform.services.workflow.execution import WorkflowOrchestrationService

    service_result = await handler.execute_service(
        service_class=WorkflowOrchestrationService,
        method_name="resume_workflow",
        workflow_run_id=workflow_run_id,
        user_id=current_user.id
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "RELEASE_ERROR"
        )

    return handler.success_response(
        data=service_result.data if isinstance(service_result.data, dict) else {"status": "running"},
        message="Workflow resumed successfully"
    )



# ============================================================================
# Delegate Approval
# ============================================================================
@router.post("/{proposal_id}/delegate")
async def delegate_approval(
    proposal_id: UUID,
    delegate_to: UUID = Body(..., description="User ID to delegate to"),
    note: str = Body(None, description="Delegation note"),
    _: bool = Depends(PermissionChecker("capex.proposal.delegate")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Delegate approval to another user with full transaction safety."""

    handler = ServiceHandler(session, current_user)

    # Use transaction for complex operation
    # ServiceHandler manages transactions
    # Step 1: Verify proposal exists and user has approval rights
    check_result = await handler.execute_service(
        service_class=ApprovalService,
        method_name="get_user_approval",
        proposal_id=proposal_id,
        user_id=current_user.id
    )

    if not check_result.success or not check_result.data:
        handler.error_response(
            message=f"Approval not found for proposal {proposal_id}",
            code="NOT_FOUND",
            status_code=404
        )

    # Step 2: Delegate the approval
    service_result = await handler.execute_service(
        service_class=ApprovalService,
        method_name="delegate_approval",
        proposal_id=proposal_id,
        from_user_id=current_user.id,
        to_user_id=delegate_to,
        note=note
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "DELEGATE_ERROR"
        )

    return handler.success_response(
        data=service_result.data,
        message="Approval delegated successfully",
        meta={
            "delegated_to": str(delegate_to)
        }
    )


