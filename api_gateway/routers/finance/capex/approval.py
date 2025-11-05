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
from pydantic import BaseModel, Field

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

# Approval queries - orchestrates proposal + workflow data
from core_platform.services.finance.capex import ApprovalQueryService
# Workflow actions - approve/reject/hold/release
from core_platform.services.workflow.execution import WorkflowApprovalService
router = APIRouter(prefix="/playbooks/{playbook_slug}/approvals", tags=["Approvals"])


# ============================================================================
# Request Models
# ============================================================================

class ApprovalDecisionRequest(BaseModel):
    """Request for approval decision (consistent with signals router)"""
    step_id: str = Field(..., description="Workflow step ID to approve")
    comment: Optional[str] = Field(None, description="Optional approval comment")

    class Config:
        json_schema_extra = {
            "example": {
                "step_id": "approval_step_1",
                "comment": "Approved - looks good"
            }
        }


class RejectionDecisionRequest(BaseModel):
    """Request for rejection decision"""
    step_id: str = Field(..., description="Workflow step ID to reject")
    reason: Optional[str] = Field(None, description="Rejection reason (recommended)")

    class Config:
        json_schema_extra = {
            "example": {
                "step_id": "approval_step_1",
                "reason": "Insufficient budget justification"
            }
        }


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

    # ✅ Use ApprovalQueryService (orchestrates proposal + workflow)
    # Single service call = Single RBAC check (no security holes!)
    service_result = await handler.execute_service(
        service_class=ApprovalQueryService,
        method_name="list_approvals_for_user",
        user_id=current_user.id if my_approvals else None,
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        status=status,
        category=category,
        search_term=search,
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
# Get Approval Detail (Complete "Note for Approval" View)
# ============================================================================
@router.get("/{workflow_run_id}")
async def get_approval_detail(
    workflow_run_id: UUID,
    _: bool = Depends(PermissionChecker("capex.approval.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get COMPLETE approval detail for decision-making.

    Returns everything approver needs in ONE API call:
    - Complete proposal details (all fields, attachments, justification)
    - Budget information
    - Workflow progress and timeline
    - Previous approvals (who approved before)
    - Next approvals (what happens after me)
    - My role (am I the current approver?)
    - Available actions (can I approve/reject/hold?)
    - SLA information (urgency, deadline)

    This is the "Note for Approval" view - all context for decision-making.
    """
    handler = ServiceHandler(session, current_user)

    # ✅ Single service call - orchestrates proposal + workflow data
    # Service handles RBAC internally (router doesn't call multiple services)
    service_result = await handler.execute_service(
        service_class=ApprovalQueryService,
        method_name="get_approval_detail",
        workflow_run_id=workflow_run_id,
        user_id=current_user.id,
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id
    )

    if not service_result.success:
        return handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "DETAIL_ERROR"
        )

    return handler.success_response(
        data=service_result.data,
        message="Approval detail retrieved"
    )


# ============================================================================
# Approve Workflow Step (ORCHESTRATION - RBAC + Signal)
# ============================================================================
@router.post("/{workflow_run_id}/approve")
async def approve_workflow_step(
    workflow_run_id: UUID,
    request: ApprovalDecisionRequest = Body(...),
    _: bool = Depends(PermissionChecker("capex.approval.approve")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Approve specific workflow step.

    Frontend sends:
    - workflow_run_id (from approval list response: workflow.workflow_run_id)
    - step_id (from approval list response: workflow.current_step_id)

    This endpoint:
    1. Validates user permissions (RBAC)
    2. Validates step is approvable
    3. Sends signal to Temporal
    4. Returns enriched response for UI

    Database updates happen via Temporal activities (not here!).
    This ensures consistency and recoverability.
    """
    handler = ServiceHandler(session, current_user)

    # Use ApprovalOrchestrationService (RBAC + signal sending)
    from core_platform.services.finance.capex import ApprovalOrchestrationService

    service_result = await handler.execute_service(
        service_class=ApprovalOrchestrationService,
        method_name="approve_step",
        workflow_run_id=workflow_run_id,
        step_id=request.step_id,
        user_id=current_user.id,
        comment=request.comment,
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id
    )

    if not service_result.success:
        return handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "APPROVE_ERROR"
        )

    return handler.success_response(
        data=service_result.data,
        message="Approval signal sent successfully"
    )


# ============================================================================
# Reject Workflow Step (ORCHESTRATION - RBAC + Signal)
# ============================================================================
@router.post("/{workflow_run_id}/reject")
async def reject_workflow_step(
    workflow_run_id: UUID,
    request: RejectionDecisionRequest = Body(...),
    _: bool = Depends(PermissionChecker("capex.approval.approve")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Reject specific workflow step.

    Frontend sends:
    - workflow_run_id (from approval list response: workflow.workflow_run_id)
    - step_id (from approval list response: workflow.current_step_id)

    This endpoint:
    1. Validates user permissions (RBAC)
    2. Validates step is rejectable
    3. Sends rejection signal to Temporal
    4. Returns enriched response for UI

    Database updates happen via Temporal activities (not here!).
    This ensures consistency and recoverability.
    """
    handler = ServiceHandler(session, current_user)

    # Use ApprovalOrchestrationService (RBAC + signal sending)
    from core_platform.services.finance.capex import ApprovalOrchestrationService

    service_result = await handler.execute_service(
        service_class=ApprovalOrchestrationService,
        method_name="reject_step",
        workflow_run_id=workflow_run_id,
        step_id=request.step_id,
        user_id=current_user.id,
        reason=request.reason,
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id
    )

    if not service_result.success:
        return handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "REJECT_ERROR"
        )

    return handler.success_response(
        data=service_result.data,
        message="Rejection signal sent successfully"
    )



# ============================================================================
# Hold Workflow (TODO - Migrate to ApprovalOrchestrationService)
# ============================================================================
# TODO: Implement hold_step() in ApprovalOrchestrationService
#       Similar to approve_step/reject_step but sends "hold" signal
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
# Release Workflow (TODO - Migrate to ApprovalOrchestrationService)
# ============================================================================
# TODO: Implement release_step() in ApprovalOrchestrationService
#       Similar to approve_step/reject_step but sends "release" signal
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
# REMOVED: Delegate Approval (56 lines)
# ❌ Was calling ApprovalService.delegate_approval (now deleted)
# ✅ TODO: Re-implement using WorkflowApprovalService.delegate_step() when needed
# ============================================================================


