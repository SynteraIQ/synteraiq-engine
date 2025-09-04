"""
Workflow Execution Router - Migrated to ServiceHandler

Workflow execution management with ServiceHandler pattern.
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from datetime import datetime
from fastapi import APIRouter, Query, Body, status, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.dependencies.auth import CurrentUser, get_current_user
from core_platform.db.async_session import get_async_session
from api_gateway.validators.workflow.execution import WorkflowExecutionValidator
from api_gateway.mappers.workflow.workflow import WorkflowMapper
from api_gateway.middleware.authorization import PermissionChecker

from core_platform.services.workflow import WorkflowExecutionService, WorkflowSearchService
from core_platform.services.finance.capex import CapExProposalService

router = APIRouter(
    prefix="/workflows/runs",
    tags=["Workflow Runs"],
    responses={
        401: {"description": "Unauthorized"},
        403: {"description": "Forbidden"},
        404: {"description": "Not found"}
    }
)


# ============================================================================
# Helper Functions for Consistent Transformation
# ============================================================================
def transform_workflow_run_to_response(run: Any) -> Dict[str, Any]:
    """
    Transform a single workflow run to response format using mapper.
    Ensures consistency between get, list, and search endpoints.
    """
    if run is None:
        return None
    
    # Use the mapper's method to transform
    return WorkflowMapper.to_run_dict(run)


def transform_workflow_runs_to_response(runs: List[Any]) -> List[Dict[str, Any]]:
    """
    Transform multiple workflow runs to response format using mapper.
    Ensures consistency between list and search endpoints.
    """
    return [transform_workflow_run_to_response(run) for run in runs if run]


def transform_step_to_response(step: Any) -> Dict[str, Any]:
    """
    Transform a single workflow step to response format using mapper.
    Ensures consistency for step-related endpoints.
    """
    if step is None:
        return None
    
    return WorkflowMapper.to_step_dict(step)


def transform_steps_to_response(steps: List[Any]) -> List[Dict[str, Any]]:
    """
    Transform multiple workflow steps to response format using mapper.
    Ensures consistency for step listing endpoints.
    """
    return [transform_step_to_response(step) for step in steps if step]


# ============================================================================
# Start Workflow Run
# ============================================================================
@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Start workflow run",
    description="Start a new workflow run from a published definition"
)
async def start_workflow_run(
    request_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("workflow.execute")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Start a new workflow run.
    
    - Resolves published definition by slug + version
    - Creates immutable snapshot of definition
    - Builds complete runtime context
    - Seeds initial step runs
    - Starts Temporal workflow
    """
    
    handler = ServiceHandler(session, current_user)
    
    # Validate input
    validated_data = WorkflowExecutionValidator.validate_start_workflow_run(request_data)
    
    # Build final runtime context
    runtime_context = {
        "user_id": str(current_user.id),
        "account_id": str(current_user.account_id),
        "workspace_id": str(current_user.workspace_id) if current_user.workspace_id else None,
        "initiated_by": current_user.email,
        "initiated_at": datetime.now().isoformat(),
        **validated_data.get("context_extra", {})
    }
    
    # Add proposal details if this is a CapEx proposal
    if validated_data["target_entity_type"] == "CapExProposal":
        proposal_service_result = await handler.execute_service(
            service_class=CapExProposalService,
            method_name="get_proposal",
            proposal_id=validated_data["target_entity_id"],
            workspace_id=current_user.workspace_id
        )
        
        if proposal_service_result.success and proposal_service_result.data:
            proposal = proposal_service_result.data.get("proposal")
            if proposal:
                runtime_context["proposal_no"] = proposal.get("proposal_no")
                runtime_context["proposal_title"] = proposal.get("title")
                runtime_context["amount"] = str(proposal.get("total_amount", 0))
                runtime_context["department"] = proposal.get("department", "Unknown")
    
    # Execute with transaction
    async with session.begin():
        service_result = await handler.execute_service(
            service_class=WorkflowExecutionService,
            method_name="start_workflow_run",
            account_id=current_user.account_id,
            workspace_id=current_user.workspace_id,
            definition_slug=validated_data["definition_slug"],
            version=validated_data.get("version"),
            target_entity_type=validated_data["target_entity_type"],
            target_entity_id=validated_data["target_entity_id"],
            context=runtime_context,
            created_by=current_user.id
        )
    
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "START_ERROR",
            status_code=422
        )
    
    # Transform using consistent helper
    transformed_data = transform_workflow_run_to_response(service_result.data)
    
    return handler.success_response(
        data=transformed_data,
        message="Workflow run started successfully",
        status_code=201
    )


# ============================================================================
# List Workflow Runs
# ============================================================================
@router.get("")
async def list_workflow_runs(
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by status"),
    definition_id: Optional[UUID] = Query(None, description="Filter by definition ID"),
    target_entity_id: Optional[UUID] = Query(None, description="Filter by target entity"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    _: bool = Depends(PermissionChecker("workflow.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    List workflow runs with filtering and pagination.
    
    - Returns runs scoped to user's workspace
    - Supports filtering by status, definition, and target entity
    """
    
    handler = ServiceHandler(session, current_user)
    
    # Calculate offset
    offset = (page - 1) * page_size
    
    service_result = await handler.execute_service(
        service_class=WorkflowExecutionService,
        method_name="list_workflow_runs",
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        status=status_filter,
        definition_id=definition_id,
        target_entity_id=target_entity_id,
        limit=page_size,
        offset=offset
    )
    
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "LIST_ERROR"
        )
    
    # Transform items using consistent helper
    items = transform_workflow_runs_to_response(service_result.data.get("items", []))
    
    total = service_result.data.get("total", 0)
    total_pages = (total + page_size - 1) // page_size if total > 0 else 1
    
    return handler.success_response(
        data=items,
        message=f"Found {len(items)} workflow runs",
        meta={
            "pagination": {
                "page": page,
                "page_size": page_size,
                "total": total,
                "total_pages": total_pages,
                "has_next": page < total_pages,
                "has_prev": page > 1
            },
            "filters": {
                "status": status_filter,
                "definition_id": str(definition_id) if definition_id else None,
                "target_entity_id": str(target_entity_id) if target_entity_id else None
            }
        }
    )


# ============================================================================
# Search Workflow Runs (GET)
# ============================================================================
@router.get("/search")
async def search_workflow_runs_get(
    # Text search
    search: Optional[str] = Query(None, description="Search in entity_id, stage, error messages"),
    # Filters
    status: Optional[str] = Query(None, description="Filter by status"),
    workflow_type: Optional[str] = Query(None, description="Filter by workflow type"),
    entity_id: Optional[UUID] = Query(None, description="Filter by entity ID"),
    current_stage: Optional[str] = Query(None, description="Filter by current stage"),
    definition_id: Optional[UUID] = Query(None, description="Filter by definition ID"),
    # Date range
    date_from: Optional[datetime] = Query(None, description="Filter runs from date"),
    date_to: Optional[datetime] = Query(None, description="Filter runs to date"),
    # Sorting
    sort_by: str = Query("created_at", description="Sort field"),
    sort_order: str = Query("desc", description="Sort order (asc/desc)"),
    # Pagination
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    # Dependencies
    _: bool = Depends(PermissionChecker("workflow.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Search workflow runs with query parameters."""
    
    handler = ServiceHandler(session, current_user)
    
    # Use service to build search request - no business logic in router
    search_req = WorkflowSearchService.build_search_request_from_params(
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        search=search,
        status=status,
        workflow_type=workflow_type,
        entity_id=entity_id,
        current_stage=current_stage,
        definition_id=definition_id,
        date_from=date_from,
        date_to=date_to,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        page_size=page_size
    )
    
    # Execute search
    search_service = WorkflowSearchService(session)
    service_result = await search_service.search(search_req)
    
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "SEARCH_ERROR"
        )
    
    # Transform results using common helper
    items = transform_workflow_runs_to_response(service_result.data.get("items", []))
    
    # Build response with metadata
    return handler.success_response(
        data=items,
        message=f"Found {len(items)} workflow runs matching search criteria",
        meta={
            "pagination": {
                "page": service_result.data.get("page", 1),
                "page_size": service_result.data.get("page_size", 20),
                "total": service_result.data.get("total", 0),
                "total_pages": service_result.data.get("total_pages", 1)
            },
            "search": {
                "term": search,
                "filters": search_req.filters
            }
        }
    )


# ============================================================================
# Search Workflow Runs (POST)
# ============================================================================
@router.post("/search")
async def search_workflow_runs(
    search_request: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("workflow.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Search workflow runs with advanced filtering and text search.
    
    Request body example:
    {
        "search_term": "approval",
        "filters": {
            "status": "in_progress",
            "workflow_type": "proposal_approval",
            "current_stage": "level_2"
        },
        "sort_by": "created_at",
        "sort_order": "desc",
        "page": 1,
        "page_size": 20
    }
    """
    
    handler = ServiceHandler(session, current_user)
    
    # Use service to build search request - no business logic in router
    search_req = WorkflowSearchService.build_search_request_from_body(
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        search_body=search_request
    )
    
    # Execute search
    search_service = WorkflowSearchService(session)
    service_result = await search_service.search(search_req)
    
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "SEARCH_ERROR"
        )
    
    # Transform results using common helper
    items = transform_workflow_runs_to_response(service_result.data.get("items", []))
    
    # Build response with metadata
    return handler.success_response(
        data=items,
        message=f"Found {len(items)} workflow runs matching search criteria",
        meta={
            "pagination": {
                "page": service_result.data.get("page", 1),
                "page_size": service_result.data.get("page_size", 20),
                "total": service_result.data.get("total", 0),
                "total_pages": service_result.data.get("total_pages", 1)
            },
            "search": {
                "term": search_request.get("search_term"),
                "filters": search_request.get("filters", {})
            }
        }
    )


# ============================================================================
# Get Search Metadata
# ============================================================================
@router.get("/search/metadata")
async def get_workflow_run_search_metadata(
    _: bool = Depends(PermissionChecker("workflow.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get search metadata for workflow runs.
    
    Returns available filter options, field mappings, and statistics
    that can be used to build search interfaces.
    """
    
    handler = ServiceHandler(session, current_user)
    
    # Get metadata from search service
    search_service = WorkflowSearchService(session)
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
# Get Workflow Run Details
# ============================================================================
@router.get("/{run_id}")
async def get_workflow_run(
    run_id: UUID,
    include_steps: bool = Query(True, description="Include step details"),
    _: bool = Depends(PermissionChecker("workflow.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get workflow run details with complete UI formatting.
    
    Returns comprehensive workflow information including:
    - Progress tracking and percentages
    - SLA status and monitoring
    - Formatted dates and amounts
    - User names and department info
    - Visual indicators for UI
    """
    
    handler = ServiceHandler(session, current_user)
    
    # Get the base workflow data with steps
    service_result = await handler.execute_service(
        service_class=WorkflowExecutionService,
        method_name="get_workflow_run_with_steps",
        run_id=run_id,
        account_id=current_user.account_id,
        include_steps=include_steps
    )
    
    if not service_result.success:
        if "not found" in service_result.message.lower():
            handler.error_response(
                message=f"Workflow run {run_id} not found",
                code="NOT_FOUND",
                status_code=404
            )
        else:
            handler.error_response(
                message=service_result.message,
                code=service_result.errors[0] if service_result.errors else "GET_ERROR"
            )
    
    # Use existing mapper to convert to dict format (includes steps properly)
    result = WorkflowMapper.to_run_detail_dict(service_result.data)
    
    return handler.success_response(
        data=result,
        message="Workflow run retrieved"
    )


# ============================================================================
# Get Workflow Run Detail (Flattened for UI)
# ============================================================================
@router.get("/{run_id}/detail")
async def get_workflow_detail(
    run_id: UUID,
    _: bool = Depends(PermissionChecker("workflow.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get workflow run detail with flattened, UI-friendly data.
    
    Returns a fully flattened structure optimized for direct UI consumption:
    - No nested objects - all data is flattened
    - All IDs have corresponding display names (user names, workspace names, etc.)
    - Semantic status fields for UI styling (success, error, warning, processing)
    - Calculated fields (progress percentage, days pending, SLA status)
    - User permissions for current user (can_approve, can_reject, can_delegate)
    - Formatted display values (₹30.0 L for amount, relative times, formatted dates)
    
    This endpoint eliminates the need for frontend transformation logic.
    """
    
    handler = ServiceHandler(session, current_user)
    
    # Get the workflow detail with flattened structure
    service_result = await handler.execute_service(
        service_class=WorkflowExecutionService,
        method_name="get_workflow_detail",
        run_id=run_id,
        account_id=current_user.account_id,
        current_user_id=current_user.id
    )
    
    if not service_result.success:
        if "not found" in service_result.message.lower():
            handler.error_response(
                message=f"Workflow run {run_id} not found",
                code="NOT_FOUND",
                status_code=404
            )
        else:
            handler.error_response(
                message=service_result.message,
                code=service_result.errors[0] if service_result.errors else "GET_ERROR"
            )
    
    return handler.success_response(
        data=service_result.data,
        message="Workflow detail retrieved"
    )


# ============================================================================
# Cancel Workflow Run
# ============================================================================
@router.post("/{run_id}/cancel")
async def cancel_workflow_run(
    run_id: UUID,
    reason: str = Body(..., description="Cancellation reason"),
    _: bool = Depends(PermissionChecker("workflow.cancel")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Cancel a running workflow.
    
    - Marks workflow as cancelled
    - Cancels all pending steps
    - Records cancellation reason
    """
    
    handler = ServiceHandler(session, current_user)
    
    # Execute with transaction
    async with session.begin():
        service_result = await handler.execute_service(
            service_class=WorkflowExecutionService,
            method_name="cancel_workflow_with_reason",
            run_id=run_id,
            reason=reason,
            cancelled_by=current_user.id,
            account_id=current_user.account_id
        )
    
    if not service_result.success:
        if "not found" in service_result.message.lower():
            handler.error_response(
                message=f"Workflow run {run_id} not found",
                code="NOT_FOUND",
                status_code=404
            )
        elif "cannot cancel" in service_result.message.lower():
            handler.error_response(
                message=service_result.message,
                code="CANCEL_FORBIDDEN",
                status_code=403
            )
        else:
            handler.error_response(
                message=service_result.message,
                code=service_result.errors[0] if service_result.errors else "CANCEL_ERROR"
            )
    
    return handler.success_response(
        message="Workflow run cancelled successfully"
    )


# ============================================================================
# Retry Workflow Run
# ============================================================================
@router.post("/{run_id}/retry")
async def retry_workflow_run(
    run_id: UUID,
    _: bool = Depends(PermissionChecker("workflow.retry")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Retry a failed workflow run.
    
    - Only failed runs can be retried
    - Creates new run with same context
    - Links to original run
    """
    
    handler = ServiceHandler(session, current_user)
    
    # Execute with transaction
    async with session.begin():
        service_result = await handler.execute_service(
            service_class=WorkflowExecutionService,
            method_name="retry_workflow_run",
            run_id=run_id,
            retried_by=current_user.id,
            account_id=current_user.account_id
        )
    
    if not service_result.success:
        if "not found" in service_result.message.lower():
            handler.error_response(
                message=f"Workflow run {run_id} not found",
                code="NOT_FOUND",
                status_code=404
            )
        elif "cannot retry" in service_result.message.lower():
            handler.error_response(
                message=service_result.message,
                code="RETRY_FORBIDDEN",
                status_code=403
            )
        else:
            handler.error_response(
                message=service_result.message,
                code=service_result.errors[0] if service_result.errors else "RETRY_ERROR"
            )
    
    # Transform using consistent helper
    transformed_data = transform_workflow_run_to_response(service_result.data)
    
    return handler.success_response(
        data=transformed_data,
        message="Workflow run retried successfully",
        status_code=201
    )


# ============================================================================
# Get Step Run Details
# ============================================================================
@router.get("/{run_id}/steps/{step_id}")
async def get_step_run(
    run_id: UUID,
    step_id: UUID,
    _: bool = Depends(PermissionChecker("workflow.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get details of a specific step run.
    
    - Returns step execution details
    - Includes input/output data
    - Shows error details if failed
    """
    
    handler = ServiceHandler(session, current_user)
    
    service_result = await handler.execute_service(
        service_class=WorkflowExecutionService,
        method_name="get_step_run",
        run_id=run_id,
        step_id=step_id,
        account_id=current_user.account_id
    )
    
    if not service_result.success:
        if "not found" in service_result.message.lower():
            handler.error_response(
                message=f"Step run {step_id} not found in workflow {run_id}",
                code="NOT_FOUND",
                status_code=404
            )
        else:
            handler.error_response(
                message=service_result.message,
                code=service_result.errors[0] if service_result.errors else "GET_ERROR"
            )
    
    # Transform using consistent helper
    transformed_data = transform_step_to_response(service_result.data)
    
    return handler.success_response(
        data=transformed_data,
        message="Step run retrieved"
    )


# ============================================================================
# Update Step Run (Manual Action)
# ============================================================================
@router.post("/{run_id}/steps/{step_id}/complete")
async def complete_step_run(
    run_id: UUID,
    step_id: UUID,
    request_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("workflow.execute")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Complete a manual step run.
    
    - Used for human approval steps
    - Records decision and comments
    - Triggers workflow continuation
    """
    
    handler = ServiceHandler(session, current_user)
    
    # Validate input
    validated_data = WorkflowExecutionValidator.validate_complete_step_run(request_data)
    
    # Execute with transaction
    async with session.begin():
        service_result = await handler.execute_service(
            service_class=WorkflowExecutionService,
            method_name="complete_manual_step",
            run_id=run_id,
            step_id=step_id,
            decision=validated_data["decision"],
            comments=validated_data.get("comments"),
            completed_by=current_user.id,
            account_id=current_user.account_id
        )
    
    if not service_result.success:
        if "not found" in service_result.message.lower():
            handler.error_response(
                message=f"Step run {step_id} not found",
                code="NOT_FOUND",
                status_code=404
            )
        elif "cannot complete" in service_result.message.lower():
            handler.error_response(
                message=service_result.message,
                code="COMPLETE_FORBIDDEN",
                status_code=403
            )
        else:
            handler.error_response(
                message=service_result.message,
                code=service_result.errors[0] if service_result.errors else "COMPLETE_ERROR"
            )
    
    return handler.success_response(
        message="Step completed successfully"
    )


# ============================================================================
# Get Workflow Run History
# ============================================================================
@router.get("/{run_id}/history")
async def get_workflow_run_history(
    run_id: UUID,
    _: bool = Depends(PermissionChecker("workflow.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get workflow run execution history.
    
    - Timeline of all events
    - Step transitions
    - State changes
    """
    
    handler = ServiceHandler(session, current_user)
    
    service_result = await handler.execute_service(
        service_class=WorkflowExecutionService,
        method_name="get_workflow_history",
        run_id=run_id,
        account_id=current_user.account_id
    )
    
    if not service_result.success:
        if "not found" in service_result.message.lower():
            handler.error_response(
                message=f"Workflow run {run_id} not found",
                code="NOT_FOUND",
                status_code=404
            )
        else:
            handler.error_response(
                message=service_result.message,
                code=service_result.errors[0] if service_result.errors else "HISTORY_ERROR"
            )
    
    return handler.success_response(
        data=service_result.data,
        message="History retrieved successfully"
    )


# ============================================================================
# Get Pending Actions
# ============================================================================
@router.get("/pending-actions")
async def get_pending_actions(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    _: bool = Depends(PermissionChecker("workflow.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get pending workflow actions for current user.
    
    - Manual approval steps waiting for action
    - Review tasks assigned to user
    - Sorted by priority and due date
    """
    
    handler = ServiceHandler(session, current_user)
    
    # Calculate offset
    offset = (page - 1) * page_size
    
    service_result = await handler.execute_service(
        service_class=WorkflowExecutionService,
        method_name="get_pending_actions",
        user_id=current_user.id,
        account_id=current_user.account_id,
        limit=page_size,
        offset=offset
    )
    
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "PENDING_ERROR"
        )
    
    # Transform items
    # Transform items using consistent helper
    items = transform_steps_to_response(service_result.data.get("items", []))
    
    total = service_result.data.get("total", 0)
    total_pages = (total + page_size - 1) // page_size if total > 0 else 1
    
    return handler.success_response(
        data=items,
        message=f"Found {len(items)} pending actions",
        meta={
            "pagination": {
                "page": page,
                "page_size": page_size,
                "total": total,
                "total_pages": total_pages,
                "has_next": page < total_pages,
                "has_prev": page > 1
            }
        }
    )


# ============================================================================
# Bulk Complete Actions
# ============================================================================
@router.post("/bulk-complete")
async def bulk_complete_actions(
    actions: List[Dict[str, Any]] = Body(..., description="List of actions to complete"),
    _: bool = Depends(PermissionChecker("workflow.execute")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Complete multiple workflow actions at once.
    
    - Batch approve/reject multiple steps
    - Useful for bulk approvals
    - Transactional - all or nothing
    """
    
    handler = ServiceHandler(session, current_user)
    
    results = {
        "total": len(actions),
        "succeeded": 0,
        "failed": 0,
        "errors": []
    }
    
    # Process each action in transaction
    async with session.begin():
        for action in actions:
            try:
                # Validate action data
                validated_data = WorkflowExecutionValidator.validate_complete_step_run(action)
                
                service_result = await handler.execute_service(
                    service_class=WorkflowExecutionService,
                    method_name="complete_manual_step",
                    run_id=action["run_id"],
                    step_id=action["step_id"],
                    decision=validated_data["decision"],
                    comments=validated_data.get("comments"),
                    completed_by=current_user.id,
                    account_id=current_user.account_id
                )
                
                if service_result.success:
                    results["succeeded"] += 1
                else:
                    results["failed"] += 1
                    results["errors"].append({
                        "run_id": str(action["run_id"]),
                        "step_id": str(action["step_id"]),
                        "error": service_result.message
                    })
            except Exception as e:
                results["failed"] += 1
                results["errors"].append({
                    "run_id": str(action.get("run_id", "unknown")),
                    "step_id": str(action.get("step_id", "unknown")),
                    "error": str(e)
                })
    
    return handler.success_response(
        data=results,
        message=f"Bulk completion: {results['succeeded']}/{results['total']} succeeded"
    )


# ============================================================================
# Get Workflow Analytics
# ============================================================================
@router.get("/analytics")
async def get_workflow_analytics(
    days: int = Query(30, ge=1, le=365, description="Number of days to analyze"),
    _: bool = Depends(PermissionChecker("workflow.analytics")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get workflow execution analytics.
    
    - Execution trends
    - Success/failure rates
    - Average completion times
    - Bottleneck analysis
    """
    
    handler = ServiceHandler(session, current_user)
    
    service_result = await handler.execute_service(
        service_class=WorkflowExecutionService,
        method_name="get_analytics",
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        days=days
    )
    
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "ANALYTICS_ERROR"
        )
    
    return handler.success_response(
        data=service_result.data,
        message="Analytics retrieved successfully"
    )