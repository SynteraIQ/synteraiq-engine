"""
FastAPI router for workflow run execution endpoints.

Provides API endpoints for starting, monitoring, and managing
workflow runs with proper snapshot creation and Temporal integration.
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.contracts.v1.workflow.execution import (
    StartWorkflowRunRequest,
    ResubmitWorkflowRunRequest,
    StartWorkflowRunResponse,
    WorkflowRunResponse,
    WorkflowRunDetailResponse,
    WorkflowRunListResponse,
    StepRunResponse,
    WorkflowRunStatus,
    WorkflowRunError
)
from core_platform.services.workflow import WorkflowExecutionService, WorkflowAuthoringService
from core_platform.entities.workflow import WorkflowRun, StepRun
# WorkflowStatus enum removed - using is_active boolean instead
from api_gateway.dependencies.auth import get_current_user, CurrentUser
from core_platform.db.async_session import get_async_session as get_db_session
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

def _convert_run_to_response(
    run: WorkflowRun,
    steps: list = None
) -> WorkflowRunResponse:
    """Convert WorkflowRun entity to response model."""
    # Calculate elapsed time
    elapsed_hours = None
    if run.started_at:
        # Make sure we have timezone-aware datetime for comparison
        now_utc = datetime.now(timezone.utc)
        started = run.started_at if run.started_at.tzinfo else run.started_at.replace(tzinfo=timezone.utc)
        elapsed = now_utc - started
        elapsed_hours = round(elapsed.total_seconds() / 3600, 2)
    
    # Check if overdue (WorkflowRun doesn't have timeout_at yet)
    is_overdue = False
    # TODO: Add timeout support when needed
    # if hasattr(run, 'timeout_at') and run.timeout_at:
    #     now_utc = datetime.now(timezone.utc)
    #     timeout = run.timeout_at if run.timeout_at.tzinfo else run.timeout_at.replace(tzinfo=timezone.utc)
    #     is_overdue = now_utc > timeout
    
    # Get current step info if available
    current_step_name = None
    current_step = 0
    total_steps = 0
    
    if steps:
        total_steps = len(steps)
        # Find the first pending/running step as current
        for idx, step in enumerate(steps):
            if step.status in ["pending", "in_progress", "running"]:
                current_step = idx + 1
                current_step_name = step.step_name
                break
        # If no pending/running, we're at the end
        if current_step == 0 and total_steps > 0:
            current_step = total_steps
    
    return WorkflowRunResponse(
        id=run.id,
        workflow_definition_id=run.workflow_definition_id,
        entity_type=run.entity_type,
        entity_id=run.entity_id,
        status=run.status,
        current_step=current_step,
        total_steps=total_steps,
        current_step_name=current_step_name,
        started_at=run.started_at,
        completed_at=run.completed_at,
        error_message=run.error_message if hasattr(run, 'error_message') else None,
        context=run.context or {},
        output_data=run.output_data if hasattr(run, 'output_data') else None
    )

def _convert_step_to_response(
    step: StepRun,
    current_user_id: UUID
) -> StepRunResponse:
    """Convert StepRun entity to response model."""
    # Check if step is active
    is_active = step.status in ["pending", "in_progress"]
    
    # Check if current user can approve (get from context)
    assigned_to = step.context.get('assigned_to', []) if step.context else []
    approvals_received = step.context.get('approvals_received', []) if step.context else []
    
    can_approve = (
        is_active and 
        str(current_user_id) in assigned_to and
        str(current_user_id) not in approvals_received
    )
    
    return StepRunResponse(
        id=step.id,
        step_id=step.step_id,
        step_name=step.step_name,  # Add step_name from entity
        status=step.status,
        started_at=step.started_at,
        completed_at=step.completed_at,
        error_message=step.error_message if hasattr(step, 'error_message') else None,
        input_data=step.context.get('input_data', {}) if step.context else {},
        output_data=step.result or {},
        metadata={
            "assigned_to": assigned_to,
            "approvals_received": approvals_received,
            "created_at": step.created_at.isoformat() if step.created_at else None,
            "updated_at": step.updated_at.isoformat() if step.updated_at else None,
            "is_active": is_active,
            "can_approve": can_approve
        }
    )

@router.post(
    "",
    response_model=StartWorkflowRunResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Start workflow run",
    description="Start a new workflow run from a published definition"
)
async def start_workflow_run(
    request: StartWorkflowRunRequest,
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> StartWorkflowRunResponse:
    """
    Start a new workflow run.
    
    - Resolves published definition by slug + version
    - Creates immutable snapshot of definition
    - Builds complete runtime context
    - Seeds initial step runs
    - Starts Temporal workflow
    """
    try:
        # Build final runtime context
        runtime_context = {
            "user_id": str(current_user.id),
            "account_id": str(current_user.account_id),
            "workspace_id": str(current_user.workspace_id) if current_user.workspace_id else None,
            "initiated_by": current_user.email,
            "initiated_at": datetime.now(timezone.utc).isoformat(),
            **request.context_extra  # Merge additional context
        }
        
        # Add proposal details if this is a CapEx proposal
        if request.target_entity_type == "CapExProposal":
            # Get proposal details for context
            capex_service = CapExProposalService(session)
            proposal = await capex_service.get_proposal(
                proposal_id=request.target_entity_id,
                account_id=current_user.account_id
            )
            
            if proposal:
                runtime_context.update({
                    "proposal_id": str(proposal.id),
                    "amount": float(proposal.total_amount) if proposal.total_amount else 0,
                    "currency": proposal.currency or "USD",
                    "department": proposal.department,
                    "project_name": proposal.project_name,
                    "cost_center": proposal.cost_center,
                    "budget_code": proposal.budget_code,
                    "requester_email": proposal.requester_email or current_user.email
                })
        
        # Start workflow execution
        execution_service = WorkflowExecutionService(session)
        
        workflow_run, temporal_id = await execution_service.start_workflow_run(
            account_id=current_user.account_id,
            workspace_id=current_user.workspace_id,
            slug=request.slug,
            version=request.version,
            target_entity_type=request.target_entity_type,
            target_entity_id=request.target_entity_id,
            context=runtime_context
        )
        
        return StartWorkflowRunResponse(
            workflow_run_id=workflow_run.id,
            status=workflow_run.status,
            temporal_workflow_id=temporal_id,
            message="Workflow run started successfully"
        )
        
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to start workflow run: {str(e)}"
        )

@router.get(
    "/{run_id}",
    response_model=WorkflowRunDetailResponse,
    summary="Get workflow run details",
    description="Get detailed information about a workflow run including steps"
)
async def get_workflow_run(
    run_id: UUID,
    include_snapshot: bool = Query(False, description="Include definition snapshot"),
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> WorkflowRunDetailResponse:
    """
    Get workflow run details.
    
    - Returns run status and context
    - Includes all step runs with statuses
    - Shows assigned users and approvals received
    - Optionally includes definition snapshot
    """
    execution_service = WorkflowExecutionService(session)
    
    # Get run and steps using service methods
    workflow_run = await execution_service.get_workflow_run_by_id(run_id)
    
    if not workflow_run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workflow run {run_id} not found"
        )
    
    # Get steps using service method
    steps = await execution_service.get_steps_for_run(run_id)
    
    # Verify access (check context for account/workspace)
    run_account = workflow_run.context.get("account_id") if workflow_run.context else None
    if run_account and str(run_account) != str(current_user.account_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this workflow run"
        )
    
    # Convert to response (pass steps explicitly)
    run_response = _convert_run_to_response(workflow_run, steps)
    
    # Convert steps
    step_responses = [
        _convert_step_to_response(step, current_user.id)
        for step in (steps or [])
    ]
    
    # Sort steps by creation time
    step_responses.sort(key=lambda x: x.metadata.get("created_at") or "")
    
    # Build the detailed response matching the contract
    response = WorkflowRunDetailResponse(
        # Base WorkflowRunResponse fields
        id=run_response.id,
        workflow_definition_id=run_response.workflow_definition_id,
        entity_type=run_response.entity_type,
        entity_id=run_response.entity_id,
        status=run_response.status,
        current_step=run_response.current_step,
        total_steps=run_response.total_steps,
        current_step_name=run_response.current_step_name,
        started_at=run_response.started_at,
        completed_at=run_response.completed_at,
        error_message=run_response.error_message,
        context=run_response.context,
        output_data=run_response.output_data,
        # Additional detail fields
        steps=step_responses,
        input_data=workflow_run.input_data if hasattr(workflow_run, 'input_data') else {},
        entity_data=workflow_run.context.get("entity_data", {}) if workflow_run.context else {}
    )
    
    return response

@router.post(
    "/{run_id}/resubmit",
    response_model=StartWorkflowRunResponse,
    summary="Resubmit workflow run",
    description="Resubmit a rejected or cancelled workflow run with updates"
)
async def resubmit_workflow_run(
    run_id: UUID,
    request: ResubmitWorkflowRunRequest,
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> StartWorkflowRunResponse:
    """
    Resubmit a workflow run.
    
    - Creates new run linked to original
    - Updates context with changes
    - Uses same definition snapshot
    - Restarts from beginning
    """
    try:
        execution_service = WorkflowExecutionService(session)
        
        # Get original run to verify access using service method
        original_run = await execution_service.get_workflow_run(run_id)
        if not original_run:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Workflow run {run_id} not found"
            )
        
        # Verify access
        run_account = original_run.context.get("account_id") if original_run.context else None
        if run_account and str(run_account) != str(current_user.account_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this workflow run"
            )
        
        # Verify run can be resubmitted
        if original_run.status not in ["rejected", "cancelled", "failed"]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot resubmit run with status: {original_run.status}"
            )
        
        # Build updated context
        updated_context = {
            **original_run.context,
            **request.context_updates,
            "resubmitted_by": current_user.email,
            "resubmitted_at": datetime.now(timezone.utc).isoformat(),
            "revision_number": original_run.context.get("revision_number", 0) + 1
        }
        
        # Create resubmission
        new_run, temporal_id = await execution_service.resubmit_workflow(
            original_run_id=run_id,
            revision_comment=request.revision_comment,
            updated_context=updated_context
        )
        
        return StartWorkflowRunResponse(
            workflow_run_id=new_run.id,
            status=new_run.status,
            temporal_workflow_id=temporal_id,
            message="Workflow run resubmitted successfully"
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to resubmit workflow run: {str(e)}"
        )

@router.get(
    "",
    response_model=WorkflowRunListResponse,
    summary="List workflow runs",
    description="List workflow runs with filtering and pagination"
)
async def list_workflow_runs(
    status: Optional[WorkflowRunStatus] = Query(None, description="Filter by status"),
    target_entity_type: Optional[str] = Query(None, description="Filter by entity type"),
    target_entity_id: Optional[UUID] = Query(None, description="Filter by entity ID"),
    definition_id: Optional[UUID] = Query(None, description="Filter by definition"),
    created_after: Optional[datetime] = Query(None, description="Filter by creation date"),
    created_before: Optional[datetime] = Query(None, description="Filter by creation date"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(10, ge=1, le=100, description="Items per page"),
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> WorkflowRunListResponse:
    """
    List workflow runs.
    
    - Scoped to user's account
    - Supports filtering by status, entity, definition
    - Paginated results
    """
    execution_service = WorkflowExecutionService(session)
    
    # Build filters based on parameters
    skip = (page - 1) * page_size
    
    # If filtering by specific entity
    if target_entity_type and target_entity_id:
        runs, total = await execution_service.list_runs_by_entity(
            target_entity_type=target_entity_type,
            target_entity_id=target_entity_id,
            skip=skip,
            limit=page_size
        )
    elif definition_id:
        # Filter by definition
        runs, total = await execution_service.list_runs_by_workflow(
            workflow_id=definition_id,
            skip=skip,
            limit=page_size
        )
    elif status:
        # Filter by status
        runs, total = await execution_service.list_runs_by_status(
            status=status,
            skip=skip,
            limit=page_size
        )
    else:
        # General listing
        runs, total = await execution_service.list_all_runs(
            skip=skip,
            limit=page_size
        )
    
    # Filter runs by account (from context)
    account_filtered_runs = []
    for run in runs:
        run_account = run.context.get("account_id") if run.context else None
        if run_account and str(run_account) == str(current_user.account_id):
            # Additional status filter
            if status and run.status != status:
                continue
            # Date filters
            if created_after and run.created_at < created_after:
                continue
            if created_before and run.created_at > created_before:
                continue
            account_filtered_runs.append(run)
    
    # Convert to responses
    items = [_convert_run_to_response(run, None) for run in account_filtered_runs]
    
    has_more = (skip + len(items)) < total
    
    return WorkflowRunListResponse(
        items=items,
        total=len(account_filtered_runs),
        page=page,
        page_size=page_size,
        has_more=has_more
    )

@router.post(
    "/{run_id}/cancel",
    response_model=WorkflowRunResponse,
    summary="Cancel workflow run",
    description="Cancel an active workflow run"
)
async def cancel_workflow_run(
    run_id: UUID,
    reason: str = Query(..., description="Cancellation reason"),
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> WorkflowRunResponse:
    """
    Cancel a workflow run.
    
    - Updates status to CANCELLED
    - Records cancellation reason
    - Stops Temporal workflow
    """
    execution_service = WorkflowExecutionService(session)
    
    # Get run using service method
    workflow_run = await execution_service.get_workflow_run(run_id)
    if not workflow_run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workflow run {run_id} not found"
        )
    
    # Verify access
    run_account = workflow_run.context.get("account_id") if workflow_run.context else None
    if run_account and str(run_account) != str(current_user.account_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this workflow run"
        )
    
    # Verify run can be cancelled
    if workflow_run.status not in ["pending", "running", "paused"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot cancel run with status: {workflow_run.status}"
        )
    
    # Update status using service method
    await execution_service.update_run_status(
        run_id=run_id,
        status="cancelled",
        error=f"Cancelled by {current_user.email}: {reason}"
    )
    
    # Get updated run
    updated_run = await execution_service.get_workflow_run(run_id)
    
    # Add cancellation info to context
    if not updated_run.context:
        updated_run.context = {}
    updated_run.context["cancellation"] = {
        "cancelled_by": current_user.email,
        "cancelled_at": datetime.now(timezone.utc).isoformat(),
        "reason": reason
    }
    
    await session.commit()
    
    # TODO: Cancel Temporal workflow if running
    # if execution_service.temporal_client:
    #     temporal_id = f"workflow-run-{run_id}"
    #     await execution_service.temporal_client.cancel_workflow(temporal_id)
    
    return _convert_run_to_response(updated_run, None)

@router.get(
    "/by-entity/{entity_type}/{entity_id}",
    response_model=WorkflowRunListResponse,
    summary="Get runs for entity",
    description="Get all workflow runs for a specific entity"
)
async def get_runs_for_entity(
    entity_type: str,
    entity_id: UUID,
    include_steps: bool = Query(False, description="Include step details"),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> WorkflowRunListResponse:
    """
    Get workflow runs for a specific entity.
    
    - Returns all runs targeting the entity
    - Useful for showing workflow history on entity detail pages
    """
    execution_service = WorkflowExecutionService(session)
    
    skip = (page - 1) * page_size
    
    runs, total = await execution_service.list_runs_by_entity(
        target_entity_type=entity_type,
        target_entity_id=entity_id,
        skip=skip,
        limit=page_size
    )
    
    # Filter by account
    account_filtered_runs = []
    for run in runs:
        run_account = run.context.get("account_id") if run.context else None
        if run_account and str(run_account) == str(current_user.account_id):
            account_filtered_runs.append(run)
    
    items = [_convert_run_to_response(run, None) for run in account_filtered_runs]
    has_more = (skip + len(items)) < total
    
    return WorkflowRunListResponse(
        items=items,
        total=len(account_filtered_runs),
        page=page,
        page_size=page_size,
        has_more=has_more
    )

# Note: Exception handlers should be registered at the app level, not router level
# These are included for documentation purposes only