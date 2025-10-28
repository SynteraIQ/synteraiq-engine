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

from core_platform.services.finance.capex.approval_service import ApprovalService
from core_platform.services.finance.capex.approval_search_service import ApprovalSearchService

router = APIRouter(prefix="/approvals", tags=["Approvals"])


# ============================================================================
# Helper Functions for Consistent Transformation
# ============================================================================
def transform_approval_entity_to_response(entity: Any) -> Dict[str, Any]:
    """
    Transform a single approval entity to response format using mapper.
    Ensures consistency between all endpoints.
    """
    if entity is None:
        return None

    # Check if it's already enriched data (dict with 'workflow_run' key) or raw entity
    if isinstance(entity, dict) and 'workflow_run' in entity:
        # Already enriched from service - use to_list_item_response
        return ApprovalMapper.to_list_item_response(entity)
    elif isinstance(entity, dict):
        # Legacy dict format - use to_approval_request_dict
        return ApprovalMapper.to_approval_request_dict(entity)
    else:
        # Raw WorkflowRun entity - create minimal enriched data
        enriched_data = {
            'workflow_run': entity,
            'proposal': None,
            'proposal_name': "Untitled Proposal",
            'amount': 0.0,
            'department_name': None,
            'requester_name': None,
            'current_step_name': entity.current_step if hasattr(entity, 'current_step') else "Pending Approval"
        }
        return ApprovalMapper.to_list_item_response(enriched_data)


def transform_approval_entities_to_response(entities: List[Any]) -> List[Dict[str, Any]]:
    """
    Transform multiple approval entities to response format using mapper.
    Ensures consistency between list and search endpoints.
    """
    transformed_items = []

    for entity in entities:
        transformed = transform_approval_entity_to_response(entity)
        if transformed:
            transformed_items.append(transformed)

    return transformed_items


# ============================================================================
# List All Approvals
# ============================================================================
@router.get("")
async def list_all_approvals(
    workspace_id: Optional[str] = Query(None, description="Filter by workspace (None = account-level, requires admin)"),
    pagination: PaginationParams = Depends(),
    search: SearchParams = Depends(),
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by status"),
    category: Optional[str] = Query(None, description="Filter by category"),
    _: bool = Depends(PermissionChecker("capex.approval.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """List all approvals for the current user's workspace with filters and pagination."""

    handler = ServiceHandler(session, current_user)

    # RBAC: Determine workspace scope
    rbac = RBACAccessMiddleware(session)

    # Parse workspace_id
    parsed_workspace_id: Optional[UUID] = None
    if workspace_id and workspace_id.lower() != "none":
        try:
            parsed_workspace_id = UUID(workspace_id)
        except (ValueError, AttributeError):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"message": "Invalid workspace_id format", "code": "INVALID_WORKSPACE_ID"}
            )

    # For non-admin users: Auto-determine workspace
    is_admin = await rbac.is_user_admin(current_user.id)
    if not is_admin and parsed_workspace_id is None:
        user_workspaces = await rbac.get_user_accessible_workspaces(current_user.id)
        if len(user_workspaces) == 1:
            parsed_workspace_id = user_workspaces[0]
        elif len(user_workspaces) > 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": "Please select a workspace",
                    "code": "WORKSPACE_REQUIRED",
                    "workspaces": [str(w) for w in user_workspaces]
                }
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: You are not a member of any workspace"
            )

    # Validate workspace access
    await rbac.validate_workspace_access(current_user.id, parsed_workspace_id)

    service_result = await handler.execute_service(
        service_class=ApprovalService,
        method_name="list_user_approvals",
        user_id=current_user.id,
        account_id=current_user.account_id,
        workspace_id=parsed_workspace_id,
        status=status_filter,
        category=category,
        limit=pagination.limit,
        offset=pagination.offset
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "LIST_ERROR"
        )

    # Transform items using consistent helper
    items = transform_approval_entities_to_response(service_result.data.get("approvals", []))

    total = service_result.data.get("total_count", 0)

    return handler.success_response(
        data=items,
        message=f"Found {len(items)} approvals",
        meta={
            "pagination": PaginationMeta.from_request(
                page=pagination.page,
                page_size=pagination.page_size,
                total=total
            ).model_dump(),
            "filters_applied": {
                "status": status_filter,
                "category": category
            }
        }
    )


# ============================================================================
# List Pending Approvals
# ============================================================================
@router.get("/pending")
async def list_pending_approvals(
    pagination: PaginationParams = Depends(),
    amount_min: Optional[float] = Query(None, description="Minimum amount filter"),
    amount_max: Optional[float] = Query(None, description="Maximum amount filter"),
    _: bool = Depends(PermissionChecker("capex.approval.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """List pending approvals for the current user."""

    handler = ServiceHandler(session, current_user)

    # Validate filters
    if amount_min and amount_max and amount_min > amount_max:
        handler.error_response(
            message="Minimum amount cannot be greater than maximum amount",
            code="INVALID_FILTER",
            status_code=400
        )

    service_result = await handler.execute_service(
        service_class=ApprovalService,
        method_name="get_approval_requests",
        account_id=current_user.account_id,
        user_id=current_user.id,
        status="pending",
        amount_min=amount_min,
        amount_max=amount_max,
        limit=pagination.limit,
        offset=pagination.offset
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "PENDING_ERROR"
        )

    # Transform items using consistent helper
    items = transform_approval_entities_to_response(service_result.data.get("items", []))

    total = service_result.data.get("total", 0)

    return handler.success_response(
        data=items,
        message=f"Found {len(items)} pending approvals",
        meta={
            "pagination": PaginationMeta.from_request(
                page=pagination.page,
                page_size=pagination.page_size,
                total=total
            ).model_dump(),
            "filters_applied": {
                "status": "pending",
                "amount_min": amount_min,
                "amount_max": amount_max
            }
        }
    )


# ============================================================================
# Search Approvals (GET)
# ============================================================================
@router.get("/search")
async def search_approvals_get(
    # Text search
    search: Optional[str] = Query(None, description="Search in approval description"),
    # Filters
    status: Optional[str] = Query(None, description="Filter by status"),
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

    # Use service to build search request - no business logic in router
    search_req = ApprovalSearchService.build_search_request_from_params(
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        search=search,
        status=status,
        level=level,
        approver_id=approver_id,
        entity_type=entity_type,
        entity_id=entity_id,
        date_from=date_from,
        date_to=date_to,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        page_size=page_size
    )

    # Execute search
    search_service = ApprovalSearchService(session)
    service_result = await search_service.search(search_req)

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "SEARCH_ERROR"
        )

    # Transform results using common helper
    items = transform_approval_entities_to_response(service_result.data.get("items", []))

    # Get total count properly
    total = service_result.data.get("total_count", 0)
    total_pages = service_result.data.get("total_pages", 1)

    # Build response with metadata
    return handler.success_response(
        data=items,
        message=f"Found {len(items)} approvals matching search criteria",
        meta={
            "pagination": {
                "page": service_result.data.get("page", 1),
                "page_size": service_result.data.get("page_size", 20),
                "total": total,
                "total_pages": total_pages
            },
            "search": {
                "term": search,
                "filters": search_req.filters
            }
        }
    )


# Search Approvals (POST)
# ============================================================================
@router.post("/search")
async def search_approvals(
    search_request: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("capex.approval.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Search approvals with advanced filtering and text search.

    Request body example:
    {
        "search_term": "budget",
        "filters": {
            "status": "pending",
            "level": "L2",
            "approver_id": "uuid-string"
        },
        "sort_by": "started_at",
        "sort_order": "desc",
        "page": 1,
        "page_size": 20
    }
    """

    handler = ServiceHandler(session, current_user)

    # Use service to build search request - no business logic in router
    search_req = ApprovalSearchService.build_search_request_from_body(
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        search_body=search_request
    )

    # Execute search
    search_service = ApprovalSearchService(session)
    service_result = await search_service.search(search_req)

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "SEARCH_ERROR"
        )

    # Transform results using common helper
    items = transform_approval_entities_to_response(service_result.data.get("items", []))

    # Get total count properly
    total = service_result.data.get("total_count", 0)
    total_pages = service_result.data.get("total_pages", 1)

    # Build response with metadata
    return handler.success_response(
        data=items,
        message=f"Found {len(items)} approvals matching search criteria",
        meta={
            "pagination": {
                "page": service_result.data.get("page", 1),
                "page_size": service_result.data.get("page_size", 20),
                "total": total,
                "total_pages": total_pages
            },
            "search": {
                "term": search_request.get("search_term"),
                "filters": search_request.get("filters", {})
            }
        }
    )


# ============================================================================
# Approve Proposal
# ============================================================================
@router.post("/{workflow_run_id}/decision")
async def decision_workflow_step(
    workflow_run_id: UUID,
    request_body: Dict[str, Any] = Body(default={}),
    _: bool = Depends(PermissionChecker("capex.approval.approve")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Approve the current pending step in a workflow.

    The workflow engine handles:
    - Finding the current pending step
    - Validating user permissions for that step
    - Moving to the next step or completing the workflow
    - Updating the proposal status accordingly
    - Broadcasting approval_decision event to all running workflows
    """

    handler = ServiceHandler(session, current_user)

    # Validate request
    is_valid, validated_data, error_msg = ApprovalValidator.validate_approve_proposal(request_body)

    if not is_valid:
        return handler.error_response(
            message=error_msg,
            code="VALIDATION_ERROR",
            status_code=400
        )

    # Execute workflow step approval through ApprovalService
    service_result = await handler.execute_service(
        service_class=ApprovalService,
        method_name="approve_workflow_step",
        workflow_run_id=workflow_run_id,
        user_id=current_user.id,
        comment=validated_data.get("reason", "Approved"),
        metadata=validated_data.get("metadata", {})
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "APPROVE_ERROR"
        )

    # Broadcast approval_approved event to all running workflows
    try:
        from flow.events.emitter import broadcast_event
        from api_gateway.routers.core.events import ApprovalApprovedEvent

        await broadcast_event(
            ApprovalApprovedEvent.event_name,
            {
                "workflow_run_id": str(workflow_run_id),
                "user_id": str(current_user.id),
                "comment": validated_data.get("reason", "Approved"),
                "metadata": validated_data.get("metadata", {})
            }
        )
    except Exception as e:
        # Log error but don't fail the approval
        import logging
        logging.getLogger(__name__).warning(f"Failed to broadcast approval event: {e}")

    # Transform using consistent helper
    transformed_data = transform_approval_entity_to_response(service_result.data)

    return handler.success_response(
        data=transformed_data,
        message="Proposal approved successfully",
        meta={
            "workflow_run_id": str(workflow_run_id),
            "approved_at": datetime.now().isoformat()
        }
    )


# ============================================================================
# Approve Proposal (Alias)
# ============================================================================
@router.post("/{workflow_run_id}/approve")
async def approve_workflow_step_alias(
    workflow_run_id: UUID,
    request_body: Dict[str, Any] = Body(default={}),
    _: bool = Depends(PermissionChecker("capex.approval.approve")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Approve workflow step - alias for /decision endpoint for backward compatibility."""
    return await decision_workflow_step(
        workflow_run_id=workflow_run_id,
        request_body=request_body,
        _=_,
        session=session,
        current_user=current_user
    )


# ============================================================================
# Reject Proposal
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

    When a step is rejected, the workflow engine handles:
    - Marking the step as rejected
    - Stopping the workflow
    - Updating the proposal status to 'rejected'
    """

    handler = ServiceHandler(session, current_user)

    # Validate - reason is required for rejection
    is_valid, validated_data, error_msg = ApprovalValidator.validate_reject_proposal(request_body)

    if not is_valid:
        return handler.error_response(
            message=error_msg,
            code="VALIDATION_ERROR",
            status_code=400
        )

    # Reason is optional but pass empty string if not provided
    rejection_reason = validated_data.get("reason", "")

    # Execute workflow step rejection through ApprovalService
    service_result = await handler.execute_service(
        service_class=ApprovalService,
        method_name="reject_workflow_step",
        workflow_run_id=workflow_run_id,
        user_id=current_user.id,
        reason=rejection_reason,
        metadata=validated_data.get("metadata", {})
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "REJECT_ERROR"
        )

    # Broadcast approval_rejected event to all running workflows
    try:
        from flow.events.emitter import broadcast_event
        from api_gateway.routers.core.events import ApprovalRejectedEvent

        await broadcast_event(
            ApprovalRejectedEvent.event_name,
            {
                "workflow_run_id": str(workflow_run_id),
                "user_id": str(current_user.id),
                "comment": rejection_reason,
                "metadata": validated_data.get("metadata", {})
            }
        )
    except Exception as e:
        # Log error but don't fail the rejection
        import logging
        logging.getLogger(__name__).warning(f"Failed to broadcast rejection event: {e}")

    # Transform using consistent helper
    transformed_data = transform_approval_entity_to_response(service_result.data)

    return handler.success_response(
        data=transformed_data,
        message="Proposal rejected",
        meta={
            "workflow_run_id": str(workflow_run_id),
            "rejected_at": datetime.now().isoformat()
        }
    )


# ============================================================================
# Bulk Approve
# ============================================================================
@router.post("/bulk-approve")
async def bulk_approve_proposals(
    proposal_ids: List[UUID] = Body(..., description="List of proposal IDs"),
    reason: str = Body("Bulk approved"),
    _: bool = Depends(PermissionChecker("capex.approval.approve")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Approve multiple proposals at once."""

    handler = ServiceHandler(session, current_user)

    results = {
        "total": len(proposal_ids),
        "succeeded": 0,
        "failed": 0,
        "errors": []
    }

    # Process each proposal
    # ServiceHandler manages transactions
    for proposal_id in proposal_ids:
        service_result = await handler.execute_service(
            service_class=ApprovalService,
            method_name="approve_proposal",
            proposal_id=proposal_id,
            user_id=current_user.id,
            reason=reason
        )

        if service_result.success:
            results["succeeded"] += 1
        else:
            results["failed"] += 1
            results["errors"].append({
                "proposal_id": str(proposal_id),
                "error": service_result.message
            })

    return handler.success_response(
        data=results,
        message=f"Bulk approval completed: {results['succeeded']}/{results['total']} approved"
    )


# ============================================================================
# Hold Proposal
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

    This pauses the workflow execution and updates the proposal status to 'on_hold'.
    The workflow can be resumed later with the release endpoint.
    """

    handler = ServiceHandler(session, current_user)

    # Extract reason from request body
    reason = None
    if request and isinstance(request, dict):
        reason = request.get("reason")

    # Execute workflow hold through ApprovalService
    service_result = await handler.execute_service(
        service_class=ApprovalService,
        method_name="hold_workflow",
        workflow_run_id=workflow_run_id,
        user_id=current_user.id,
        reason=reason
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "HOLD_ERROR"
        )

    # Transform using consistent helper
    transformed_data = transform_approval_entity_to_response(service_result.data)

    return handler.success_response(
        data=transformed_data,
        message="Workflow put on hold",
        meta={
            "workflow_run_id": str(workflow_run_id),
            "held_at": datetime.now().isoformat()
        }
    )


# ============================================================================
# Release Proposal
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

    This resumes the workflow execution and updates the proposal status back to 'pending_approval'.
    """

    handler = ServiceHandler(session, current_user)

    # Extract reason from request body
    reason = None
    if request and isinstance(request, dict):
        reason = request.get("reason")

    # Execute workflow release through ApprovalService
    service_result = await handler.execute_service(
        service_class=ApprovalService,
        method_name="release_workflow",
        workflow_run_id=workflow_run_id,
        user_id=current_user.id,
        reason=reason
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "RELEASE_ERROR"
        )

    # Transform using consistent helper
    transformed_data = transform_approval_entity_to_response(service_result.data)

    return handler.success_response(
        data=transformed_data,
        message="Workflow released from hold",
        meta={
            "workflow_run_id": str(workflow_run_id),
            "released_at": datetime.now().isoformat()
        }
    )


# ============================================================================
# Get Approval History
# ============================================================================
@router.get("/history")
async def get_approval_history(
    pagination: PaginationParams = Depends(),
    days: int = Query(30, ge=1, le=365),
    _: bool = Depends(PermissionChecker("capex.approval.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get approval history with performance metrics."""

    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=ApprovalService,
        method_name="get_approval_history",
        user_id=current_user.id,
        workspace_id=current_user.workspace_id,
        days=days,
        limit=pagination.limit,
        offset=pagination.offset
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "HISTORY_ERROR"
        )

    # Transform items using consistent helper (history items are also approval-related)
    items = transform_approval_entities_to_response(service_result.data.get("items", []))

    total = service_result.data.get("total", 0)

    return handler.success_response(
        data=items,
        message=f"Found {len(items)} history items",
        meta={
            "pagination": PaginationMeta.from_request(
                page=pagination.page,
                page_size=pagination.page_size,
                total=total
            ).model_dump(),
            "filters_applied": {
                "days": days
            }
        }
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


# ============================================================================
# Get Approval Matrix
# ============================================================================
@router.get("/matrix")
async def get_approval_matrix(
    category: Optional[str] = Query(None),
    _: bool = Depends(PermissionChecker("capex.approval.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get approval matrix configuration."""

    handler = ServiceHandler(session, current_user)

    # Note: Matrix management moved to WorkflowDefinitionService
    return handler.success_response(
        data={
            "message": "Matrix management moved to workflow templates",
            "workspace_id": current_user.workspace_id,
            "category": category
        },
        message="Use workflow templates for approval matrix configuration"
    )


# ============================================================================
# Update Approval Matrix
# ============================================================================
@router.put("/matrix")
async def update_approval_matrix(
    matrix_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("capex.approval.admin")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Update approval matrix configuration."""

    handler = ServiceHandler(session, current_user)

    # Validate matrix data
    validated_data = ApprovalValidator.validate_matrix_update(matrix_data)

    # Note: Matrix management moved to WorkflowDefinitionService
    return handler.success_response(
        data={
            "message": "Matrix management moved to workflow templates",
            "workspace_id": current_user.workspace_id,
            "updated_by": current_user.id,
            **validated_data
        },
        message="Use workflow templates for approval matrix updates"
    )


# ============================================================================
# Analytics Endpoint
# ============================================================================
@router.get("/analytics")
async def get_approval_analytics(
    period: str = Query("month", regex="^(week|month|quarter|year)$"),
    _: bool = Depends(PermissionChecker("capex.approval.analytics")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get approval analytics with complex aggregations."""

    handler = ServiceHandler(session, current_user)

    # Get various metrics
    stats_result = await handler.execute_service(
        service_class=ApprovalService,
        method_name="get_approval_stats",
        workspace_id=current_user.workspace_id,
        period=period
    )

    if not stats_result.success:
        handler.error_response(
            message=stats_result.message,
            code=stats_result.errors[0] if stats_result.errors else "STATS_ERROR"
        )

    trends_result = await handler.execute_service(
        service_class=ApprovalService,
        method_name="get_approval_trends",
        workspace_id=current_user.workspace_id,
        period=period
    )

    if not trends_result.success:
        handler.error_response(
            message=trends_result.message,
            code=trends_result.errors[0] if trends_result.errors else "TRENDS_ERROR"
        )

    bottlenecks_result = await handler.execute_service(
        service_class=ApprovalService,
        method_name="identify_bottlenecks",
        workspace_id=current_user.workspace_id
    )

    if not bottlenecks_result.success:
        handler.error_response(
            message=bottlenecks_result.message,
            code=bottlenecks_result.errors[0] if bottlenecks_result.errors else "BOTTLENECK_ERROR"
        )

    return handler.success_response(
        data={
            "period": period,
            "statistics": stats_result.data,
            "trends": trends_result.data,
            "bottlenecks": bottlenecks_result.data
        },
        message="Analytics retrieved successfully",
        meta={
            "generated_at": datetime.now().isoformat()
        }
    )


# ============================================================================
# Get Search Metadata
# ============================================================================
@router.get("/search/metadata")
async def get_approval_search_metadata(
    _: bool = Depends(PermissionChecker("capex.approval.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get search metadata for approvals.

    Returns available filter options, field mappings, and statistics
    that can be used to build search interfaces.
    """

    handler = ServiceHandler(session, current_user)

    # Get metadata from search service
    search_service = ApprovalSearchService(session)
    service_result = await search_service.get_search_metadata(
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "METADATA_ERROR"
        )

    return handler.success_response(
        data=service_result.data,
        message="Search metadata retrieved successfully",
        meta={
            "generated_at": datetime.now().isoformat(),
            "workspace_id": str(current_user.workspace_id)
        }
    )

# ============================================================================
# Legacy Metadata Endpoint (for backward compatibility)
# ============================================================================
@router.get("/metadata")
async def get_approval_metadata(
    _: bool = Depends(PermissionChecker("capex.approval.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get approval metadata including filter options and summary statistics."""

    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=ApprovalService,
        method_name="get_approval_metadata",
        workspace_id=current_user.workspace_id
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "METADATA_ERROR"
        )

    return handler.success_response(
        data=service_result.data,
        message="Approval metadata retrieved successfully",
        meta={
            "generated_at": datetime.now().isoformat(),
            "workspace_id": str(current_user.workspace_id)
        }
    )


# ============================================================================
# Health Check
# ============================================================================
@router.get("/health")
async def approval_service_health(
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Check approval service health and dependencies."""

    handler = ServiceHandler(session, current_user)

    health_status = {
        "service": "healthy",
        "database": "unknown",
        "timestamp": datetime.now().isoformat()
    }

    # Check database
    try:
        # Simple query to check database connection
        service_result = await handler.execute_service(
            service_class=ApprovalService,
            method_name="get_approval_metadata",
            workspace_id=current_user.workspace_id
        )

        if service_result.success:
            health_status["database"] = "healthy"
        else:
            health_status["database"] = "unhealthy"
            health_status["service"] = "degraded"
    except Exception as e:
        health_status["database"] = "unhealthy"
        health_status["service"] = "degraded"
        health_status["error"] = str(e)

    return handler.success_response(
        data=health_status,
        message=f"Service status: {health_status['service']}"
    )
