"""
Workflows Router

API endpoints for managing workflows created from React Flow visual builder.
"""

from typing import Dict, Any
from uuid import UUID
from fastapi import APIRouter, Body, Depends, Path, Query, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import CurrentUser, get_current_user
from api_gateway.dependencies.service_handler import ServiceHandler
from core_platform.db.async_session import get_async_session

from core_platform.services.workflow.definitions.react_flow_workflow_service import ReactFlowWorkflowService
from core_platform.services.workflow import (
    WorkflowOrchestrationService,
    WorkflowApprovalService,
    WorkflowQueryService
)
from core_platform.services.interfaces.service_protocols import ServiceResult

from api_gateway.contracts.v1.workflow.workflow import (
    CreateWorkflowFromBuilderRequest,
    UpdateWorkflowRequest,
    ValidateWorkflowRequest,
    ExecuteWorkflowRequest,
)


router = APIRouter(
    prefix="/workflows",
    tags=["Workflows"],
    responses={
        401: {"description": "Unauthorized"},
        403: {"description": "Forbidden"}
    }
)


# ============================================================================
# Create Workflow from React Flow
# ============================================================================
@router.post(
    "/from-builder",
    summary="Create workflow from React Flow",
    description="Create a new workflow from React Flow JSON"
)
async def create_workflow_from_builder(
    request: CreateWorkflowFromBuilderRequest = Body(...),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Create a new workflow from React Flow JSON.

    - Validates React Flow structure
    - Transforms to executable format
    - Stores both UI and executable definitions
    - Returns workflow with metadata
    - Workspace is optional - if not provided, workflow is created at account level
    """
    # workspace_id is optional - use account_id as fallback for account-level workflows
    context_id = current_user.workspace_id or current_user.account_id

    service = ReactFlowWorkflowService(session)

    result = await service.create_visual_workflow(
        name=request.name,
        react_flow_data=request.react_flow_data,
        workspace_id=context_id,
        account_id=current_user.account_id,
        workflow_type=request.workflow_type,
        description=request.description,
        created_by=current_user.id
    )

    if not result.success:
        # Return proper HTTP error status for validation failures
        raise HTTPException(
            status_code=422,
            detail={
                "message": result.message,
                "errors": result.errors,
            }
        )

    workflow = result.data
    assert workflow is not None
    return {
        "success": True,
        "message": result.message,
        "data": {
            "id": str(workflow.id),
            "name": workflow.name,
            "description": workflow.description,
            "workflow_type": workflow.workflow_type,
            "workflow_flavor": workflow.workflow_flavor,
            "is_active": workflow.is_active,
            "definition": workflow.definition,
            "settings": workflow.settings,
            "node_count": workflow.settings.get("node_count", 0),
            "step_groups": len(workflow.definition.get("step_groups", [])),
            "created_at": workflow.created_at.isoformat() if workflow.created_at else None,
            "updated_at": workflow.updated_at.isoformat() if workflow.updated_at else None
        }
    }


# ============================================================================
# Save Draft Workflow
# ============================================================================
@router.post(
    "/draft",
    summary="Save workflow as draft",
    description="Save workflow as draft (not published/active)"
)
async def save_workflow_draft(
    request: CreateWorkflowFromBuilderRequest = Body(...),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Save workflow as draft (not active/published).

    - Saves to database but sets is_active=False
    - Allows incomplete/invalid workflows
    - Can be edited and published later
    - Persists across sessions
    """
    # workspace_id is optional - use account_id as fallback
    context_id = current_user.workspace_id or current_user.account_id

    service = ReactFlowWorkflowService(session)

    # Save as draft (is_active=False, skip validation)
    result = await service.create_visual_workflow(
        name=request.name,
        react_flow_data=request.react_flow_data,
        workspace_id=context_id,
        account_id=current_user.account_id,
        workflow_type=request.workflow_type,
        description=request.description,
        created_by=current_user.id,
        is_draft=True  # Mark as draft
    )

    if not result.success:
        raise HTTPException(
            status_code=422,
            detail={
                "message": result.message,
                "errors": result.errors,
            }
        )

    workflow = result.data
    assert workflow is not None
    return {
        "success": True,
        "message": "Draft saved successfully",
        "data": {
            "id": str(workflow.id),
            "name": workflow.name,
            "description": workflow.description,
            "workflow_type": workflow.workflow_type,
            "workflow_flavor": workflow.workflow_flavor,
            "is_active": workflow.is_active,
            "definition": workflow.definition,
            "settings": workflow.settings,
            "node_count": workflow.settings.get("node_count", 0),
            "step_groups": len(workflow.definition.get("step_groups", [])),
            "created_at": workflow.created_at.isoformat() if workflow.created_at else None,
            "updated_at": workflow.updated_at.isoformat() if workflow.updated_at else None
        }
    }


# ============================================================================
# Update Draft Workflow
# ============================================================================
@router.put(
    "/draft/{workflow_id}",
    summary="Update draft workflow",
    description="Update an existing draft workflow"
)
async def update_workflow_draft(
    workflow_id: UUID = Path(..., description="Workflow ID"),
    request: UpdateWorkflowRequest = Body(...),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Update an existing draft workflow.

    - Updates draft workflow (is_active=False)
    - Allows incomplete/invalid workflows
    - Does not publish/activate workflow
    """
    service = ReactFlowWorkflowService(session)

    result = await service.update_visual_workflow(
        workflow_id=workflow_id,
        react_flow_data=request.react_flow_data,
        updated_by=current_user.id,
        is_draft=True  # Keep as draft
    )

    if not result.success:
        status_code = 404 if "not found" in result.message.lower() else 422
        raise HTTPException(
            status_code=status_code,
            detail={
                "message": result.message,
                "errors": result.errors,
            }
        )

    workflow = result.data
    assert workflow is not None
    return {
        "success": True,
        "message": "Draft updated successfully",
        "data": {
            "id": str(workflow.id),
            "name": workflow.name,
            "description": workflow.description,
            "workflow_type": workflow.workflow_type,
            "workflow_flavor": workflow.workflow_flavor,
            "is_active": workflow.is_active,
            "definition": workflow.definition,
            "settings": workflow.settings,
            "node_count": workflow.settings.get("node_count", 0),
            "step_groups": len(workflow.definition.get("step_groups", [])),
            "created_at": workflow.created_at.isoformat() if workflow.created_at else None,
            "updated_at": workflow.updated_at.isoformat() if workflow.updated_at else None
        }
    }


# ============================================================================
# List Workflows
# ============================================================================
@router.get(
    "/list",
    summary="List workflows",
    description="List all workflows in workspace or account"
)
async def list_workflows(
    include_inactive: bool = Query(False, description="Include inactive workflows"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    List all workflows in the current workspace or account.

    - Returns workflows created from React Flow
    - Optionally includes inactive workflows
    - Returns summary information only
    - Falls back to account_id if workspace_id is not available
    """
    service = ReactFlowWorkflowService(session)

    # Use workspace_id if available, otherwise fall back to account_id
    context_id = current_user.workspace_id or current_user.account_id

    result = await service.list_visual_workflows(
        workspace_id=context_id,
        include_inactive=include_inactive
    )

    if not result.success:
        return {
            "success": False,
            "message": result.message,
            "errors": result.errors,
            "data": None
        }

    workflows = result.data or []
    return {
        "success": True,
        "message": result.message,
        "data": {
            "workflows": workflows,
            "total": len(workflows),
            "workspace_id": str(context_id) if context_id else None
        }
    }


# ============================================================================
# Get Workflow
# ============================================================================
@router.get(
    "/{workflow_id}",
    summary="Get workflow",
    description="Get workflow by ID"
)
async def get_workflow(
    workflow_id: UUID = Path(..., description="Workflow ID"),
    include_ui: bool = Query(True, description="Include UI definition"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get workflow by ID.

    - Returns workflow with executable definition
    - Optionally includes UI definition (React Flow JSON)
    - Includes metadata and statistics
    """
    service = ReactFlowWorkflowService(session)

    result = await service.get_visual_workflow(
        workflow_id=workflow_id,
        include_ui=include_ui
    )

    if not result.success:
        # Determine appropriate HTTP status code
        status_code = 404 if "not found" in result.message.lower() else 422
        raise HTTPException(
            status_code=status_code,
            detail={
                "message": result.message,
                "errors": result.errors,
            }
        )

    return {
        "success": True,
        "message": result.message,
        "data": result.data
    }


# ============================================================================
# Update Workflow
# ============================================================================
@router.put(
    "/{workflow_id}",
    summary="Update workflow",
    description="Update workflow with new React Flow JSON"
)
async def update_workflow(
    workflow_id: UUID = Path(..., description="Workflow ID"),
    request: UpdateWorkflowRequest = Body(...),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Update workflow with new React Flow JSON.

    - Validates new structure
    - Transforms to executable format
    - Updates both UI and executable definitions
    """
    service = ReactFlowWorkflowService(session)

    result = await service.update_visual_workflow(
        workflow_id=workflow_id,
        react_flow_data=request.react_flow_data,
        updated_by=current_user.id
    )

    if not result.success:
        # Determine appropriate HTTP status code
        status_code = 404 if "not found" in result.message.lower() else 422
        raise HTTPException(
            status_code=status_code,
            detail={
                "message": result.message,
                "errors": result.errors,
            }
        )

    workflow = result.data
    assert workflow is not None
    return {
        "success": True,
        "message": result.message,
        "data": {
            "id": str(workflow.id),
            "name": workflow.name,
            "description": workflow.description,
            "workflow_type": workflow.workflow_type,
            "workflow_flavor": workflow.workflow_flavor,
            "is_active": workflow.is_active,
            "definition": workflow.definition,
            "settings": workflow.settings,
            "node_count": workflow.settings.get("node_count", 0),
            "step_groups": len(workflow.definition.get("step_groups", [])),
            "created_at": workflow.created_at.isoformat() if workflow.created_at else None,
            "updated_at": workflow.updated_at.isoformat() if workflow.updated_at else None
        }
    }


# ============================================================================
# Validate Workflow
# ============================================================================
@router.post(
    "/validate",
    summary="Validate workflow",
    description="Validate React Flow JSON without saving"
)
async def validate_workflow(
    request: ValidateWorkflowRequest = Body(...),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Validate React Flow JSON without saving to database.

    - Checks structure validity
    - Tests transformation to executable format
    - Returns validation results and summary
    - Does not persist data
    """
    service = ReactFlowWorkflowService(session)

    result = await service.validate_visual_workflow(
        react_flow_data=request.react_flow_data
    )

    if not result.success:
        return {
            "success": False,
            "message": result.message,
            "data": {
                "is_valid": False,
                "errors": result.errors,
                "warnings": [],
                "summary": None,
                "node_count": 0,
                "edge_count": 0,
                "step_groups": 0,
                "total_steps": 0
            }
        }

    validation_data = result.data or {}
    return {
        "success": True,
        "message": result.message,
        "data": {
            "is_valid": validation_data.get("is_valid", True),
            "errors": [],
            "warnings": [],
            "summary": validation_data.get("summary"),
            "node_count": validation_data.get("summary", {}).get("node_count", 0),
            "edge_count": validation_data.get("summary", {}).get("edge_count", 0),
            "step_groups": validation_data.get("step_groups", 0),
            "total_steps": validation_data.get("total_steps", 0)
        }
    }


# ============================================================================
# Execute Workflow
# ============================================================================
@router.post(
    "/{workflow_id}/execute",
    summary="Execute workflow",
    description="Manually execute a workflow for an entity"
)
async def execute_workflow(
    workflow_id: UUID = Path(..., description="Workflow ID"),
    request: ExecuteWorkflowRequest = Body(...),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Manually execute a workflow for a specific entity.

    This endpoint allows manual workflow execution:
    - For testing workflows
    - For re-running failed workflows
    - For triggering workflows outside of automatic triggers

    Note: Workflows are also auto-triggered on proposal submission.

    Request body:
    ```json
    {
      "entity_type": "proposal",
      "entity_id": "uuid",
      "inputs": {
        "submitter_email": "user@example.com",
        "amount": 50000
      }
    }
    ```
    """
    orchestration_service = WorkflowOrchestrationService(session)

    # Build context with user info
    workflow_context = request.inputs or {}
    workflow_context['user_id'] = str(current_user.id)
    workflow_context['initiated_by'] = current_user.email

    result = await orchestration_service.start_workflow_run(
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id or current_user.account_id,
        definition_id=workflow_id,
        target_entity_type=request.entity_type,
        target_entity_id=request.entity_id,
        context=workflow_context
    )

    if not result.success:
        return {
            "success": False,
            "message": result.message,
            "errors": result.errors,
            "data": None
        }

    return {
        "success": True,
        "message": result.message,
        "data": result.data
    }


# ============================================================================
# Get Workflow Run Status
# ============================================================================
@router.get(
    "/runs/{workflow_run_id}/status",
    summary="Get workflow run status",
    description="Get the current status of a workflow run"
)
async def get_workflow_run_status(
    workflow_run_id: UUID = Path(..., description="Workflow Run ID"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get the current status of a workflow run.

    - Returns run status, progress, and context
    - Useful for tracking execution
    """
    query_service = WorkflowQueryService(session)

    # Get workflow run details
    run_result = await query_service.get_workflow_run(
        workflow_run_id=workflow_run_id,
        account_id=current_user.account_id
    )
    workflow_run = run_result.data if run_result.success else None

    if not workflow_run:
        return {
            "success": False,
            "message": "Workflow run not found",
            "errors": ["Workflow run not found"],
            "data": None
        }

    result = ServiceResult.success_result(
        message="Workflow run status retrieved",
        data={
            "run_id": str(workflow_run.id),
            "status": workflow_run.status,
            "current_step": workflow_run.current_step,
            "context": workflow_run.context
        }
    )

    if not result.success:
        return {
            "success": False,
            "message": result.message,
            "errors": result.errors,
            "data": None
        }

    return {
        "success": True,
        "message": result.message,
        "data": result.data
    }


# ============================================================================
# Approve/Reject Step
# ============================================================================
@router.post(
    "/runs/{workflow_run_id}/steps/{step_id}/approve",
    summary="Approve or reject workflow step",
    description="Make an approval decision for a workflow step"
)
async def approve_workflow_step(
    workflow_run_id: UUID = Path(..., description="Workflow Run ID"),
    step_id: str = Path(..., description="Step ID"),
    # decision: str = Body(..., embed=True, description="Decision: 'approved' or 'rejected'"),
    # comment: str = Body(None, embed=True, description="Optional comment"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Approve or reject a workflow step.

    - Records the approval decision
    - Progresses workflow to next step (if approved)
    - Completes workflow if this was the last step
    - Fails workflow if rejected

    Request body:
    ```json
    {
      "decision": "approved",  // or "rejected"
      "comment": "Looks good!"  // optional
    }
    ```
    """
    approval_service = WorkflowApprovalService(session)

    # Validate decision
    # if decision.lower() not in ['approved', 'rejected']:
    #     return {
    #         "success": False,
    #         "message": "Invalid decision. Must be 'approved' or 'rejected'",
    #         "errors": ["Invalid decision value"],
    #         "data": None
    #     }

    # Use approve_workflow_step from ApprovalService
    # Note: ApprovalService automatically finds the current pending step
    # The step_id from the URL is ignored as the service handles step resolution
    result = await approval_service.approve_workflow_step(
        workflow_run_id=workflow_run_id,
        user_id=current_user.id,
        comment='Approved by user'
    )

    if not result.success:
        # Return appropriate HTTP status based on error type
        status_code = 400  # Bad Request
        if "already processed" in result.message.lower():
            status_code = 409  # Conflict
        elif "not found" in result.message.lower():
            status_code = 404  # Not Found
        elif "not in approvable state" in result.message.lower():
            status_code = 422  # Unprocessable Entity

        return {
            "success": False,
            "message": result.message,
            "errors": result.errors,
            "data": None,
            "status_code": status_code
        }

    return {
        "success": True,
        "message": result.message,
        "data": result.data
    }


# ============================================================================
# Get Pending Approvals
# ============================================================================
@router.get(
    "/approvals/pending",
    summary="Get pending approvals",
    description="Get list of pending approvals for current user"
)
async def get_pending_approvals(
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get list of pending approvals for the current user.

    Returns workflows waiting for approval where the user has permission to approve.
    """
    query_service = WorkflowQueryService(session)

    result = await query_service.get_pending_approval_steps(
        account_id=current_user.account_id,
        user_id=current_user.id
    )

    if not result.success:
        return {
            "success": False,
            "message": result.message,
            "errors": result.errors,
            "data": None
        }

    return {
        "success": True,
        "message": result.message,
        "data": {
            "pending_approvals": result.data,
            "count": len(result.data or [])
        }
    }


