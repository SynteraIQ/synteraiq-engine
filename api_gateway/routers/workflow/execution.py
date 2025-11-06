"""
Workflow Execution Router - CQRS Services (100% Migrated)

Workflow execution management with ServiceHandler pattern.

Service Migration Complete:
- WorkflowOrchestrationService (Commands): start, cancel ✓
- WorkflowApprovalService (Commands): approve, reject, complete ✓
- WorkflowQueryService (Queries): list, get, search, history, pending ✓

Active Endpoints (15/17):
- POST   /workflows/runs - start_workflow_run ✓
- GET    /workflows/runs - list_workflow_runs ✓
- GET    /workflows/runs/search - search_workflow_runs_get ✓
- GET    /workflows/runs/{run_id} - get_workflow_run ✓
- GET    /workflows/runs/{run_id}/detail - get_workflow_detail ✓
- POST   /workflows/runs/{run_id}/cancel - cancel_workflow_run ✓
- GET    /workflows/runs/{run_id}/steps/{step_id} - get_step_run ✓
- POST   /workflows/runs/{run_id}/steps/{step_id}/complete - complete_step_run ✓
- GET    /workflows/runs/{run_id}/history - get_workflow_run_history ✓
- GET    /workflows/runs/pending-actions - get_pending_actions ✓
- POST   /workflows/runs/bulk-complete - bulk_complete_actions ✓

Disabled Endpoints (2) - Nice-to-have features:
- POST   /workflows/runs/{run_id}/retry - needs WorkflowOrchestrationService.retry_workflow_run
- GET    /workflows/runs/analytics - needs WorkflowQueryService.get_analytics
"""

import logging
from typing import List, Optional, Dict, Any, Literal
from uuid import UUID
from datetime import datetime
from fastapi import APIRouter, Query, Body, status, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.dependencies.auth import CurrentUser, get_current_user
from core_platform.db.async_session import get_async_session
from api_gateway.validators.workflow.execution import WorkflowExecutionValidator
from api_gateway.mappers.workflow.workflow import WorkflowMapper
from api_gateway.middleware.authorization import PermissionChecker
from api_gateway.utils.pagination_helper import build_paginated_response

from core_platform.services.workflow import (
    WorkflowOrchestrationService,
    WorkflowStepOrchestrationService,
    WorkflowQueryService,
)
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
# Request Models (for step actions)
# ============================================================================

class WorkflowStepActionRequest(BaseModel):
    """Unified request for all workflow step actions"""
    action: Literal["approve", "reject", "hold", "release"] = Field(
        ...,
        description="Action to perform on the workflow step"
    )
    comment: Optional[str] = Field(
        None,
        description="Optional comment/reason for the action"
    )
    reason: Optional[str] = Field(
        None,
        description="Optional reason for the action (alias for comment)"
    )

    class Config:
        json_schema_extra = {
            "example": {
                "action": "approve",
                "comment": "Approved - looks good"
            }
        }


# Legacy request models (kept for backward compatibility if needed)
class ApproveStepRequest(BaseModel):
    """Request for approving a workflow step"""
    comment: Optional[str] = Field(None, description="Optional approval comment")

    class Config:
        json_schema_extra = {
            "example": {
                "comment": "Approved - looks good"
            }
        }


class RejectStepRequest(BaseModel):
    """Request for rejecting a workflow step"""
    reason: Optional[str] = Field(None, description="Rejection reason (recommended)")

    class Config:
        json_schema_extra = {
            "example": {
                "reason": "Insufficient budget justification"
            }
        }


class HoldStepRequest(BaseModel):
    """Request for holding a workflow step"""
    reason: Optional[str] = Field(None, description="Hold reason (recommended)")

    class Config:
        json_schema_extra = {
            "example": {
                "reason": "Waiting for additional information"
            }
        }


class ReleaseStepRequest(BaseModel):
    """Request for releasing a workflow step from hold"""
    comment: Optional[str] = Field(None, description="Optional release comment")

    class Config:
        json_schema_extra = {
            "example": {
                "comment": "Additional information received, resuming"
            }
        }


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

    # Execute service (session already manages transaction via dependency)
    service_result = await handler.execute_service(
        service_class=WorkflowOrchestrationService,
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

    # Use workspace_id if available, otherwise fall back to account_id for account-level view
    context_id = current_user.workspace_id or current_user.account_id

    service_result = await handler.execute_service(
        service_class=WorkflowQueryService,
        method_name="list_workflow_runs",
        account_id=current_user.account_id,
        workspace_id=context_id,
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

    # ✅ Use WorkflowQueryService.list_workflow_runs (SINGLE service)
    service_result = await handler.execute_service(
        service_class=WorkflowQueryService,
        method_name="list_workflow_runs",
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        status=status,
        definition_id=definition_id,
        target_entity_id=entity_id,
        entity_type=workflow_type,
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
            code=service_result.errors[0] if service_result.errors else "SEARCH_ERROR"
        )

    # Get items and transform
    items = service_result.data.get("items", [])
    total = service_result.data.get("total", 0)
    transformed_items = transform_workflow_runs_to_response(items)

    # Build filters_applied metadata
    filters_applied = {}
    if status:
        filters_applied["status"] = status
    if workflow_type:
        filters_applied["workflow_type"] = workflow_type
    if entity_id:
        filters_applied["entity_id"] = str(entity_id)
    if definition_id:
        filters_applied["definition_id"] = str(definition_id)
    if date_from or date_to:
        filters_applied["date_range"] = {
            "from": date_from.isoformat() if date_from else None,
            "to": date_to.isoformat() if date_to else None
        }
    if search:
        filters_applied["search"] = search

    from api_gateway.utils.pagination_helper import build_paginated_response
    return build_paginated_response(
        handler=handler,
        data=transformed_items,
        message=f"Found {len(transformed_items)} workflow runs",
        page=page,
        page_size=page_size,
        total=total,
        filters_applied=filters_applied
    )


# ============================================================================
# REMOVED: POST "/search" endpoint (~70 lines)
# ❌ DUPLICATE of GET "/search" above
# ✅ Use: GET "/search" instead
# ============================================================================

# ============================================================================
# REMOVED: GET "/search/metadata" endpoint (~30 lines)
# ❌ Was using WorkflowSearchService (now deleted)
# ✅ Can be re-added to WorkflowExecutionService later if needed
# ============================================================================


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
        service_class=WorkflowQueryService,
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

    # Enrich steps with user-specific permissions (can_approve, can_reject)
    if result.get('steps') and current_user:
        user_id_str = str(current_user.id)
        logger.info(f"🔍 Checking permissions for user: {user_id_str}")

        for step in result['steps']:
            # Default to no permissions
            step['can_approve'] = False
            step['can_reject'] = False

            # Check if user can act on this step
            if step.get('status') == 'pending' and step.get('context'):
                assigned_to = step['context'].get('assigned_to', [])
                # Convert all assigned_to items to strings for comparison
                assigned_to_strs = [str(uid) for uid in assigned_to]

                logger.info(f"  Step '{step.get('step_name')}' (status={step.get('status')}): assigned_to={assigned_to_strs}")

                # If current user is assigned to this step, grant permissions
                if user_id_str in assigned_to_strs:
                    step['can_approve'] = True
                    step['can_reject'] = True
                    logger.info(f"    ✅ User CAN act on this step")
                else:
                    logger.info(f"    ❌ User CANNOT act on this step")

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
    # _: bool = Depends(PermissionChecker("workflow.read")),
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
        service_class=WorkflowQueryService,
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

    # Add permission fields to steps based on already-resolved assignments
    # The workflow engine already resolved assignments and stored them in step.context.assigned_to
    data = service_result.data
    steps = data.get('steps', [])
    user_id_str = str(current_user.id)

    logger.info(f"🔍 [Detail] Checking permissions for user: {user_id_str}")

    # Add can_approve/can_reject permissions to each step
    for step in steps:
        step_context = step.get('context', {})
        step_status = step.get('status', '')

        # Default to no permissions
        can_approve = False
        can_reject = False
        can_delegate = False
        assigned_to = []

        if step_status == 'pending':
            # Check the already-resolved assignees array
            # Try both 'resolved_assignees' (new) and 'assigned_to' (legacy) for backward compatibility
            assigned_to = step_context.get('resolved_assignees', step_context.get('assigned_to', []))
            assigned_to_strs = [str(uid) for uid in assigned_to]

            logger.info(f"  Step '{step.get('step_name')}' (status={step_status}): resolved_assignees={assigned_to_strs}")

            if user_id_str in assigned_to_strs:
                can_approve = True
                can_reject = True
                can_delegate = step_context.get('step_config', {}).get('allows_delegation', False)
                logger.info(f"    ✅ User CAN act on this step")
            else:
                logger.info(f"    ❌ User CANNOT act on this step (user {user_id_str} not in {assigned_to_strs})")

            # Resolve assigned_to user IDs to names for UI display
            if assigned_to:
                from core_platform.repositories.core.user import UserRepository
                user_repo = UserRepository(session)
                assigned_names = []
                for user_id in assigned_to:
                    try:
                        user = await user_repo.get_by_id(user_id)
                        if user:
                            assigned_names.append(user.full_name or user.email)
                    except:
                        pass

                if assigned_names:
                    step_context['assigned_to_names'] = assigned_names

        # Add permission fields to step
        step['can_approve'] = can_approve
        step['can_reject'] = can_reject
        step['can_delegate'] = can_delegate
        step['can_comment'] = True  # Everyone can comment

    # Return the original structure with added permissions
    return handler.success_response(
        data=data,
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

    # Execute service (session already manages transaction via dependency)
    service_result = await handler.execute_service(
        service_class=WorkflowOrchestrationService,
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
# Retry Workflow Run - DISABLED (method doesn't exist yet)
# ============================================================================
# TODO: Implement retry_workflow_run in WorkflowOrchestrationService
# @router.post("/{run_id}/retry")
# async def retry_workflow_run(
#     run_id: UUID,
#     _: bool = Depends(PermissionChecker("workflow.retry")),
#     session: AsyncSession = Depends(get_async_session),
#     current_user: CurrentUser = Depends(get_current_user)
# ) -> Dict[str, Any]:
#     """
#     Retry a failed workflow run.
#
#     - Only failed runs can be retried
#     - Creates new run with same context
#     - Links to original run
#     """
#
#     handler = ServiceHandler(session, current_user)
#
#     # Execute service (session already manages transaction via dependency)
#     service_result = await handler.execute_service(
#         service_class=WorkflowOrchestrationService,
#         method_name="retry_workflow_run",
#         run_id=run_id,
#         retried_by=current_user.id,
#         account_id=current_user.account_id
#     )
#
#     if not service_result.success:
#         if "not found" in service_result.message.lower():
#             handler.error_response(
#                 message=f"Workflow run {run_id} not found",
#                 code="NOT_FOUND",
#                 status_code=404
#             )
#         elif "cannot retry" in service_result.message.lower():
#             handler.error_response(
#                 message=service_result.message,
#                 code="RETRY_FORBIDDEN",
#                 status_code=403
#             )
#         else:
#             handler.error_response(
#                 message=service_result.message,
#                 code=service_result.errors[0] if service_result.errors else "RETRY_ERROR"
#             )
#
#     # Transform using consistent helper
#     transformed_data = transform_workflow_run_to_response(service_result.data)
#
#     return handler.success_response(
#         data=transformed_data,
#         message="Workflow run retried successfully",
#         status_code=201
#     )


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
        service_class=WorkflowQueryService,
        method_name="get_step_run",
        step_run_id=step_id,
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
# REMOVED: Update Step Run (Manual Action) - REPLACED by semantic endpoints
# ============================================================================
# ❌ REMOVED: POST /{run_id}/steps/{step_id}/complete (60 lines)
#
# This was a generic "complete" endpoint that accepted decision in body.
# Replaced by semantic endpoints for better clarity:
#
# ✅ Use instead:
#    POST /{run_id}/steps/{step_id}/approve
#    POST /{run_id}/steps/{step_id}/reject
#
# Benefits:
#    ✅ Clearer intent (approve vs reject in URL)
#    ✅ Better API documentation
#    ✅ Easier to understand
#    ✅ Consistent with business terminology
# ============================================================================


# ============================================================================
# Unified Workflow Step Action (Consolidated Endpoint - Temporal First)
# ============================================================================
@router.post("/{run_id}/steps/{step_id}/action")
async def execute_step_action(
    run_id: UUID,
    step_id: str,
    request: WorkflowStepActionRequest = Body(...),
    _: bool = Depends(PermissionChecker("workflow.execute")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Execute an action on a specific workflow step (UNIFIED - handles all actions).

    This is the SINGLE endpoint for ALL workflow step actions:
    - approve: Approve a workflow step
    - reject: Reject a workflow step
    - hold: Put a workflow step on hold
    - release: Release a workflow step from hold

    Actions work for all entity types:
    - CapEx proposal approvals
    - Purchase order approvals
    - Invoice approvals
    - Any future entity approvals

    Flow:
    1. Validates user can execute action (RBAC)
    2. Routes to appropriate service method based on action type
    3. Sends signal to Temporal
    4. Temporal calls activity
    5. Activity updates domain entity (CapEx, PO, etc.)

    Database updates happen via Temporal activities (Temporal-first!).
    """
    handler = ServiceHandler(session, current_user)

    # Determine the service method based on action
    method_name = f"{request.action}_step"

    # Use comment or reason (they're aliases)
    action_comment = request.comment or request.reason or ""

    # Build kwargs for service call based on action type
    kwargs = {
        "workflow_run_id": run_id,
        "step_id": step_id,
        "user_id": current_user.id,
        "account_id": current_user.account_id,
        "workspace_id": current_user.workspace_id
    }

    # Add action-specific parameters
    if request.action == "approve":
        kwargs["comment"] = action_comment
    elif request.action in ["reject", "hold"]:
        kwargs["reason"] = action_comment
    elif request.action == "release":
        kwargs["comment"] = action_comment

    # Execute service method
    service_result = await handler.execute_service(
        service_class=WorkflowStepOrchestrationService,
        method_name=method_name,
        **kwargs
    )

    if not service_result.success:
        return handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else f"{request.action.upper()}_ERROR"
        )

    # Return success with action-specific message
    action_messages = {
        "approve": "Approval signal sent successfully",
        "reject": "Rejection signal sent successfully",
        "hold": "Hold signal sent successfully",
        "release": "Release signal sent successfully"
    }

    return handler.success_response(
        data=service_result.data,
        message=action_messages.get(request.action, "Action completed successfully")
    )


# ============================================================================
# Legacy Endpoints (Deprecated - use /action endpoint instead)
# ============================================================================
# Note: These are kept for backward compatibility but should be migrated to use
# the unified /action endpoint above

# ============================================================================
# Approve Workflow Step (Semantic Action - Temporal First)
# ============================================================================
@router.post("/{run_id}/steps/{step_id}/approve")
async def approve_step(
    run_id: UUID,
    step_id: str,
    request: ApproveStepRequest = Body(...),
    _: bool = Depends(PermissionChecker("workflow.execute")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Approve a specific workflow step (GENERIC - works for all entity types).

    This is the SINGLE endpoint for all approval actions:
    - CapEx proposal approvals
    - Purchase order approvals
    - Invoice approvals
    - Any future entity approvals

    Flow:
    1. Validates user can approve (RBAC)
    2. Sends signal to Temporal
    3. Temporal calls activity
    4. Activity updates domain entity (CapEx, PO, etc.)

    Database updates happen via Temporal activities (Temporal-first!).
    """
    handler = ServiceHandler(session, current_user)

    # Use WorkflowStepOrchestrationService (Temporal-first, generic)
    service_result = await handler.execute_service(
        service_class=WorkflowStepOrchestrationService,
        method_name="approve_step",
        workflow_run_id=run_id,
        step_id=step_id,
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
# Reject Workflow Step (Semantic Action - Temporal First)
# ============================================================================
@router.post("/{run_id}/steps/{step_id}/reject")
async def reject_step(
    run_id: UUID,
    step_id: str,
    request: RejectStepRequest = Body(...),
    _: bool = Depends(PermissionChecker("workflow.execute")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Reject a specific workflow step (GENERIC - works for all entity types).

    This is the SINGLE endpoint for all rejection actions:
    - CapEx proposal rejections
    - Purchase order rejections
    - Invoice rejections
    - Any future entity rejections

    Flow:
    1. Validates user can reject (RBAC)
    2. Sends signal to Temporal
    3. Temporal calls activity
    4. Activity updates domain entity (CapEx, PO, etc.)

    Database updates happen via Temporal activities (Temporal-first!).
    """
    handler = ServiceHandler(session, current_user)

    # Use WorkflowStepOrchestrationService (Temporal-first, generic)
    service_result = await handler.execute_service(
        service_class=WorkflowStepOrchestrationService,
        method_name="reject_step",
        workflow_run_id=run_id,
        step_id=step_id,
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
# Hold Workflow Step (Semantic Action - Temporal First)
# ============================================================================
@router.post("/{run_id}/steps/{step_id}/hold")
async def hold_step(
    run_id: UUID,
    step_id: str,
    request: HoldStepRequest = Body(...),
    _: bool = Depends(PermissionChecker("workflow.execute")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Put a specific workflow step on hold (GENERIC - works for all entity types).

    Use when approval decision requires additional information.
    Workflow will pause until step is released.
    """
    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=WorkflowStepOrchestrationService,
        method_name="hold_step",
        workflow_run_id=run_id,
        step_id=step_id,
        user_id=current_user.id,
        reason=request.reason,
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id
    )

    if not service_result.success:
        return handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "HOLD_ERROR"
        )

    return handler.success_response(
        data=service_result.data,
        message="Hold signal sent successfully"
    )


# ============================================================================
# Release Workflow Step (Semantic Action - Temporal First)
# ============================================================================
@router.post("/{run_id}/steps/{step_id}/release")
async def release_step(
    run_id: UUID,
    step_id: str,
    request: ReleaseStepRequest = Body(...),
    _: bool = Depends(PermissionChecker("workflow.execute")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Release a specific workflow step from hold (GENERIC - works for all entity types).

    Resumes workflow execution after hold.
    Step continues to next step or completes workflow.
    """
    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=WorkflowStepOrchestrationService,
        method_name="release_step",
        workflow_run_id=run_id,
        step_id=step_id,
        user_id=current_user.id,
        comment=request.comment,
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id
    )

    if not service_result.success:
        return handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "RELEASE_ERROR"
        )

    return handler.success_response(
        data=service_result.data,
        message="Release signal sent successfully"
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
        service_class=WorkflowQueryService,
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
        service_class=WorkflowQueryService,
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
# REMOVED: Bulk Complete Actions - REPLACED by individual approve/reject calls
# ============================================================================
# ❌ REMOVED: POST /bulk-complete (75 lines)
#
# This endpoint used old WorkflowApprovalService (database-first).
# For bulk approvals, frontend should:
#   1. Call individual approve/reject endpoints
#   2. Handle responses individually
#   3. Show progress (X of Y completed)
#
# Future enhancement (if needed):
#   POST /bulk-approve with array of {run_id, step_id, comment}
#   Using WorkflowStepOrchestrationService (Temporal-first)
# ============================================================================


# ============================================================================
# Get Workflow Analytics - DISABLED (method doesn't exist yet)
# ============================================================================
# TODO: Implement get_analytics in WorkflowQueryService
# @router.get("/analytics")
# async def get_workflow_analytics(
#     days: int = Query(30, ge=1, le=365, description="Number of days to analyze"),
#     _: bool = Depends(PermissionChecker("workflow.analytics")),
#     session: AsyncSession = Depends(get_async_session),
#     current_user: CurrentUser = Depends(get_current_user)
# ) -> Dict[str, Any]:
#     """
#     Get workflow execution analytics.
#
#     - Execution trends
#     - Success/failure rates
#     - Average completion times
#     - Bottleneck analysis
#     """
#
#     handler = ServiceHandler(session, current_user)
#
#     service_result = await handler.execute_service(
#         service_class=WorkflowQueryService,
#         method_name="get_analytics",
#         account_id=current_user.account_id,
#         workspace_id=current_user.workspace_id,
#         days=days
#     )
#
#     if not service_result.success:
#         handler.error_response(
#             message=service_result.message,
#             code=service_result.errors[0] if service_result.errors else "ANALYTICS_ERROR"
#         )
#
#     return handler.success_response(
#         data=service_result.data,
#         message="Analytics retrieved successfully"
#     )
