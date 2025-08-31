"""
Clean Architecture Workflow Execution Router

Follows clean architecture principles:
- No Pydantic models in router signatures 
- Uses validators for input validation
- Uses services for business logic
- Uses mappers for response transformation
- Returns plain dictionaries
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.validators.workflow.execution import WorkflowExecutionValidator
from api_gateway.mappers.workflow.workflow import WorkflowMapper
from core_platform.services.workflow import WorkflowExecutionService
from core_platform.services.finance.capex import CapExProposalService
from api_gateway.dependencies.auth import get_current_user, CurrentUser
from core_platform.db.async_session import get_async_session as get_db_session

router = APIRouter(
    prefix="/workflows/runs",
    tags=["Workflow Runs"],
    responses={
        401: {"description": "Unauthorized"},
        403: {"description": "Forbidden"},
        404: {"description": "Not found"}
    }
)


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Start workflow run",
    description="Start a new workflow run from a published definition"
)
async def start_workflow_run(
    request_data: Dict[str, Any],
    session: AsyncSession = Depends(get_db_session),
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
    # Validate input
    is_valid, validated_data, error_msg = WorkflowExecutionValidator.validate_start_workflow_run(request_data)
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"message": error_msg, "code": "VALIDATION_ERROR"}
        )
    
    try:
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
            capex_service = CapExProposalService(session)
            proposal = await capex_service.get_proposal(
                proposal_id=validated_data["target_entity_id"],
                workspace_id=current_user.workspace_id
            )
            
            if proposal:
                runtime_context.update({
                    "proposal_id": str(proposal.id),
                    "amount": float(proposal.amount) if proposal.amount else 0,
                    "currency": "USD",  # Default currency, could be from account settings
                    "department": getattr(proposal, 'department', None),
                    "project_name": proposal.name,
                    "cost_center": getattr(proposal, 'cost_center', None),
                    "budget_code": getattr(proposal, 'budget_code', None),
                    "requester_email": current_user.email
                })
        
        # Start workflow execution using service
        execution_service = WorkflowExecutionService(session)
        
        result = await execution_service.start_workflow_run(
            account_id=current_user.account_id,
            workspace_id=current_user.workspace_id,
            slug=validated_data["slug"],
            version=validated_data.get("version"),
            target_entity_type=validated_data["target_entity_type"],
            target_entity_id=validated_data["target_entity_id"],
            context=runtime_context
        )
        
        # Check if the service call was successful
        if not result.success:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"message": result.message, "errors": result.errors}
            )
        
        # Transform to response using mapper
        data = result.data or {}
        return WorkflowMapper.to_start_execution_response_dict({
            "workflow_run_id": data.get("workflow_run_id"),
            "status": data.get("status"),
            "temporal_workflow_id": data.get("temporal_workflow_id"),
            "message": "Workflow run started successfully"
        })
        
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"message": str(e), "code": "INVALID_REQUEST"}
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"message": f"Failed to start workflow run: {str(e)}", "code": "INTERNAL_ERROR"}
        )


@router.get(
    "/{run_id}",
    summary="Get workflow run details",
    description="Get detailed information about a workflow run including steps"
)
async def get_workflow_run(
    run_id: UUID,
    include_snapshot: bool = Query(False, description="Include definition snapshot"),
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get workflow run details.
    
    - Returns run status and context
    - Includes all step runs with statuses
    - Shows assigned users and approvals received
    - Optionally includes definition snapshot
    """
    execution_service = WorkflowExecutionService(session)
    
    # Get enhanced workflow run data
    result = await execution_service.get_enhanced_workflow_run(run_id)
    
    if not result.success or not result.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"message": f"Workflow run {run_id} not found", "code": "NOT_FOUND"}
        )
    
    enhanced_data = result.data
    workflow_run = enhanced_data.get('workflow_run')
    
    if not workflow_run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"message": f"Workflow run {run_id} not found", "code": "NOT_FOUND"}
        )
    
    # Verify access (check context for account/workspace)
    run_account = workflow_run.context.get("account_id") if workflow_run.context else None
    if run_account and str(run_account) != str(current_user.account_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"message": "Access denied to this workflow run", "code": "ACCESS_DENIED"}
        )
    
    # Update workflow run context with enhanced data
    workflow_run.context = enhanced_data.get('enhanced_context')
    
    # Transform to response using mapper with enhanced data
    response = WorkflowMapper.to_execution_detail_dict({
        "workflow_run": workflow_run,
        "steps": enhanced_data['steps'] or []
    }, current_user.id)
    
    # Add workflow progress to response
    response.update(enhanced_data['workflow_progress'])
    
    return response


@router.post(
    "/{run_id}/resubmit",
    summary="Resubmit workflow run",
    description="Resubmit a rejected or cancelled workflow run with updates"
)
async def resubmit_workflow_run(
    run_id: UUID,
    request_data: Dict[str, Any],
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Resubmit a workflow run.
    
    - Creates new run linked to original
    - Updates context with changes
    - Uses same definition snapshot
    - Restarts from beginning
    """
    # Validate input
    is_valid, validated_data, error_msg = WorkflowExecutionValidator.validate_resubmit_workflow_run(request_data)
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"message": error_msg, "code": "VALIDATION_ERROR"}
        )
    
    try:
        execution_service = WorkflowExecutionService(session)
        
        # Get original run to verify access using service method
        original_run = await execution_service.get_workflow_run(run_id)
        if not original_run:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"message": f"Workflow run {run_id} not found", "code": "NOT_FOUND"}
            )
        
        # Verify access
        run_account = original_run.context.get("account_id") if original_run.context else None
        if run_account and str(run_account) != str(current_user.account_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"message": "Access denied to this workflow run", "code": "ACCESS_DENIED"}
            )
        
        # Verify run can be resubmitted
        if original_run.status not in ["rejected", "cancelled", "failed"]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": f"Cannot resubmit run with status: {original_run.status}",
                    "code": "INVALID_STATUS"
                }
            )
        
        # Build updated context
        updated_context = {
            **original_run.context,
            **validated_data.get("context_updates", {}),
            "resubmitted_by": current_user.email,
            "resubmitted_at": datetime.now().isoformat(),
            "revision_number": original_run.context.get("revision_number", 0) + 1
        }
        
        # Create resubmission using service
        new_run, temporal_id = await execution_service.resubmit_workflow(
            original_run_id=run_id,
            revision_comment=validated_data.get("revision_comment", ""),
            updated_context=updated_context
        )
        
        # Transform to response using mapper
        return WorkflowMapper.to_start_execution_response_dict({
            "workflow_run_id": new_run.id,
            "status": new_run.status,
            "temporal_workflow_id": temporal_id,
            "message": "Workflow run resubmitted successfully"
        })
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"message": f"Failed to resubmit workflow run: {str(e)}", "code": "INTERNAL_ERROR"}
        )


@router.get(
    "",
    summary="List workflow runs",
    description="List workflow runs with filtering and pagination"
)
async def list_workflow_runs(
    run_status: Optional[str] = Query(None, alias="status", description="Filter by status"),
    target_entity_type: Optional[str] = Query(None, description="Filter by entity type"),
    target_entity_id: Optional[str] = Query(None, description="Filter by entity ID"),
    definition_id: Optional[str] = Query(None, description="Filter by definition"),
    created_after: Optional[datetime] = Query(None, description="Filter by creation date"),
    created_before: Optional[datetime] = Query(None, description="Filter by creation date"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(10, ge=1, le=100, description="Items per page"),
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    List workflow runs.
    
    - Scoped to user's account
    - Supports filtering by status, entity, definition
    - Paginated results
    """
    # Validate filters
    is_valid, filters, error_msg = WorkflowExecutionValidator.validate_list_filters(
        status=run_status,
        target_entity_type=target_entity_type,
        target_entity_id=target_entity_id,
        definition_id=definition_id,
        created_after=created_after,
        created_before=created_before,
        page=page,
        page_size=page_size
    )
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"message": error_msg, "code": "VALIDATION_ERROR"}
        )
    
    execution_service = WorkflowExecutionService(session)
    
    # Build service call parameters
    skip = (page - 1) * page_size
    
    # Use service methods based on filters
    if filters["target_entity_type"] and filters["target_entity_id"]:
        runs, total = await execution_service.list_runs_by_entity(
            target_entity_type=filters["target_entity_type"],
            target_entity_id=filters["target_entity_id"],
            skip=skip,
            limit=page_size
        )
    elif filters["definition_id"]:
        runs, total = await execution_service.list_runs_by_workflow(
            workflow_id=filters["definition_id"],
            skip=skip,
            limit=page_size
        )
    elif filters["status"]:
        runs, total = await execution_service.list_runs_by_status(
            status=filters["status"],
            skip=skip,
            limit=page_size
        )
    else:
        runs, total = await execution_service.list_all_runs(
            skip=skip,
            limit=page_size
        )
    
    # Filter runs by account and apply date filters
    account_filtered_runs = []
    for run in runs:
        run_account = run.context.get("account_id") if run.context else None
        if run_account and str(run_account) == str(current_user.account_id):
            # Additional filters
            if filters["status"] and run.status != filters["status"]:
                continue
            if filters["created_after"] and run.created_at < filters["created_after"]:
                continue
            if filters["created_before"] and run.created_at > filters["created_before"]:
                continue
            account_filtered_runs.append(run)
    
    # Transform to response using mapper
    return WorkflowMapper.to_execution_list_response_dict(
        runs=account_filtered_runs,
        total=len(account_filtered_runs),
        page=page,
        page_size=page_size
    )


@router.post(
    "/{run_id}/cancel",
    summary="Cancel workflow run",
    description="Cancel an active workflow run"
)
async def cancel_workflow_run(
    run_id: UUID,
    reason: str = Query(..., description="Cancellation reason"),
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Cancel a workflow run.
    
    - Updates status to CANCELLED
    - Records cancellation reason
    - Stops Temporal workflow
    """
    execution_service = WorkflowExecutionService(session)
    
    # Get run using service method to verify access first
    workflow_run = await execution_service.get_workflow_run(run_id)
    if not workflow_run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"message": f"Workflow run {run_id} not found", "code": "NOT_FOUND"}
        )
    
    # Verify access
    run_account = workflow_run.context.get("account_id") if workflow_run.context else None
    if run_account and str(run_account) != str(current_user.account_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"message": "Access denied to this workflow run", "code": "ACCESS_DENIED"}
        )
    
    try:
        # Cancel using service method (handles all logic including DB commits)
        updated_run = await execution_service.cancel_workflow_with_reason(
            run_id=run_id,
            reason=reason,
            cancelled_by_user_id=current_user.id,
            cancelled_by_email=current_user.email
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "message": str(e),
                "code": "CANCELLATION_FAILED"
            }
        )
    
    # Transform to response using mapper
    return WorkflowMapper.to_execution_response_dict(updated_run)


@router.get(
    "/by-entity/{entity_type}/{entity_id}",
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
) -> Dict[str, Any]:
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
    
    # Transform to response using mapper
    return WorkflowMapper.to_execution_list_response_dict(
        runs=account_filtered_runs,
        total=len(account_filtered_runs),
        page=page,
        page_size=page_size
    )