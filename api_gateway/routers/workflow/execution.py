"""
Workflow Execution Router - Migrated to UnifiedHandler

Complete migration to the new UnifiedHandler pattern.
Cleaner, more powerful, and standardized across all routers.
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from datetime import datetime
from fastapi import APIRouter, Query, Body, status, Depends

from api_gateway.dependencies.unified_handler import (
    UnifiedHandler,
    PaginationParams,
    OperationMode,
    IsolationLevel,
    get_handler,
    readonly_handler,
    transactional_handler,
    cached_handler,
    bulk_handler,
    get_pagination
)
from api_gateway.validators.workflow.execution import WorkflowExecutionValidator
from api_gateway.mappers.workflow.workflow import WorkflowMapper
from api_gateway.middleware.authorization import PermissionChecker

from core_platform.services.workflow import WorkflowExecutionService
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
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """
    Start a new workflow run.
    
    - Resolves published definition by slug + version
    - Creates immutable snapshot of definition
    - Builds complete runtime context
    - Seeds initial step runs
    - Starts Temporal workflow
    """
    # Validate input using handler
    is_valid, validated_data, errors = handler.validate(
        data=request_data,
        validator=WorkflowExecutionValidator.validate_start_workflow_run
    )
    
    if not is_valid:
        return handler.error(
            message="Validation failed",
            code="VALIDATION_ERROR",
            status_code=422
        )
    
    # Build final runtime context
    runtime_context = {
        "user_id": str(handler.current_user.id),
        "account_id": str(handler.current_user.account_id),
        "workspace_id": str(handler.current_user.workspace_id) if handler.current_user.workspace_id else None,
        "initiated_by": handler.current_user.email,
        "initiated_at": datetime.now().isoformat(),
        **validated_data.get("context_extra", {})
    }
    
    # Add proposal details if this is a CapEx proposal
    if validated_data["target_entity_type"] == "CapExProposal":
        proposal_service = handler.service(CapExProposalService)
        
        proposal_result = await handler.execute(
            operation=proposal_service.get_proposal,
            proposal_id=validated_data["target_entity_id"],
            workspace_id=handler.current_user.workspace_id
        )
        
        if proposal_result and proposal_result.get("proposal"):
            proposal = proposal_result["proposal"]
            runtime_context.update({
                "proposal_id": str(proposal.id),
                "amount": float(proposal.amount) if proposal.amount else 0,
                "currency": "USD",  # Default currency, could be from account settings
                "department": getattr(proposal, 'department', None),
                "project_name": proposal.name,
                "cost_center": getattr(proposal, 'cost_center', None),
                "budget_code": getattr(proposal, 'budget_code', None),
                "requester_email": handler.current_user.email
            })
    
    # Start workflow execution using service
    result = await handler.execute(
        operation=handler.service(WorkflowExecutionService).start_workflow_run,
        operation_name="start_workflow_run",
        with_transaction=True,
        account_id=handler.current_user.account_id,
        workspace_id=handler.current_user.workspace_id,
        slug=validated_data["slug"],
        version=validated_data.get("version"),
        target_entity_type=validated_data["target_entity_type"],
        target_entity_id=validated_data["target_entity_id"],
        context=runtime_context
    )
    
    # Transform to response using mapper
    return WorkflowMapper.to_start_execution_response_dict({
        "workflow_run_id": result.get("workflow_run_id"),
        "status": result.get("status"),
        "temporal_workflow_id": result.get("temporal_workflow_id"),
        "message": "Workflow run started successfully"
    })


# ============================================================================
# Get Workflow Run
# ============================================================================
@router.get(
    "/{run_id}",
    summary="Get workflow run details",
    description="Get detailed information about a workflow run including steps"
)
async def get_workflow_run(
    run_id: UUID,
    include_snapshot: bool = Query(False, description="Include definition snapshot"),
    _: bool = Depends(PermissionChecker("workflow.read")),
    handler: UnifiedHandler = Depends(cached_handler(300))  # 5 minutes cache
) -> Dict[str, Any]:
    """Get workflow run details."""
    
    result = await handler.execute(
        operation=handler.service(WorkflowExecutionService).get_workflow_run_with_steps,
        operation_name="get_workflow_run",
        with_cache=True,
        run_id=run_id,
        include_snapshot=include_snapshot
    )
    
    if not result:
        return handler.not_found("Workflow run", run_id)
    
    return WorkflowMapper.to_workflow_run_detail_dict(result)


# ============================================================================
# List Workflow Runs
# ============================================================================
@router.get(
    "",
    summary="List workflow runs",
    description="Get paginated list of workflow runs with filtering"
)
async def list_workflow_runs(
    status: Optional[str] = Query(None, description="Filter by status"),
    entity_type: Optional[str] = Query(None, description="Filter by entity type"),
    entity_id: Optional[UUID] = Query(None, description="Filter by entity ID"),
    pagination: PaginationParams = Depends(get_pagination),
    _: bool = Depends(PermissionChecker("workflow.read")),
    handler: UnifiedHandler = Depends(cached_handler(60))  # 1 minute cache
) -> Dict[str, Any]:
    """List workflow runs with pagination and filtering."""
    
    # Build filters
    filters = {}
    if status:
        filters["status"] = status
    if entity_type:
        filters["entity_type"] = entity_type
    if entity_id:
        filters["entity_id"] = entity_id
    
    return await handler.paginate(
        operation=handler.service(WorkflowExecutionService).list_workflow_runs,
        pagination=pagination,
        mapper=WorkflowMapper.to_workflow_run_list_item,
        workspace_id=handler.current_user.workspace_id,
        **filters
    )


# ============================================================================
# Cancel Workflow Run
# ============================================================================
@router.post(
    "/{run_id}/cancel",
    summary="Cancel workflow run",
    description="Cancel a running workflow with optional reason"
)
async def cancel_workflow_run(
    run_id: UUID,
    request_data: Dict[str, Any] = Body(default={}),
    _: bool = Depends(PermissionChecker("workflow.execute")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Cancel a workflow run."""
    
    reason = request_data.get("reason", "Cancelled by user")
    
    result = await handler.execute(
        operation=handler.service(WorkflowExecutionService).cancel_workflow_with_reason,
        operation_name="cancel_workflow",
        with_transaction=True,
        run_id=run_id,
        reason=reason
    )
    
    return handler.success(
        data={"workflow_run_id": run_id, "status": "cancelled"},
        message="Workflow run cancelled successfully"
    )


# ============================================================================
# Get Workflow Run Steps
# ============================================================================
@router.get(
    "/{run_id}/steps",
    summary="Get workflow run steps",
    description="Get all steps for a workflow run"
)
async def get_workflow_run_steps(
    run_id: UUID,
    _: bool = Depends(PermissionChecker("workflow.read")),
    handler: UnifiedHandler = Depends(cached_handler(60))
) -> Dict[str, Any]:
    """Get all steps for a workflow run."""
    
    result = await handler.execute(
        operation=handler.service(WorkflowExecutionService).get_workflow_steps,
        operation_name="get_workflow_steps",
        with_cache=True,
        run_id=run_id
    )
    
    if not result:
        return handler.not_found("Workflow run", run_id)
    
    return {
        "workflow_run_id": run_id,
        "steps": [WorkflowMapper.to_step_dict(step) for step in result.get("steps", [])],
        "total_steps": len(result.get("steps", []))
    }


# ============================================================================
# Update Step Status
# ============================================================================
@router.patch(
    "/{run_id}/steps/{step_id}",
    summary="Update step status",
    description="Update the status of a workflow step"
)
async def update_step_status(
    run_id: UUID,
    step_id: UUID,
    request_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("workflow.execute")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Update step status."""
    
    # Validate step status update
    is_valid, validated_data, errors = handler.validate(
        data=request_data,
        validator=WorkflowExecutionValidator.validate_step_status_update
    )
    
    if not is_valid:
        return handler.error("Invalid step status update", "VALIDATION_ERROR", 422)
    
    result = await handler.execute(
        operation=handler.service(WorkflowExecutionService).update_step_status,
        operation_name="update_step_status",
        with_transaction=True,
        run_id=run_id,
        step_id=step_id,
        **validated_data
    )
    
    return handler.success(
        data=result,
        message="Step status updated successfully"
    )


# ============================================================================
# Get Workflow Metrics
# ============================================================================
@router.get(
    "/metrics/summary",
    summary="Get workflow execution metrics",
    description="Get summary metrics for workflow executions"
)
async def get_workflow_metrics(
    days: int = Query(30, ge=1, le=365, description="Number of days to analyze"),
    _: bool = Depends(PermissionChecker("workflow.read")),
    handler: UnifiedHandler = Depends(cached_handler(3600))  # 1 hour cache
) -> Dict[str, Any]:
    """Get workflow execution metrics."""
    
    result = await handler.execute(
        operation=handler.service(WorkflowExecutionService).get_execution_metrics,
        operation_name="get_metrics",
        with_cache=True,
        workspace_id=handler.current_user.workspace_id,
        days=days
    )
    
    return handler.success(
        data=result,
        message="Metrics retrieved successfully"
    )