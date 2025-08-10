"""
API router for the new Flow workflow engine.

This router provides endpoints for:
- Creating and starting workflows
- Managing workflow approvals 
- Querying workflow status
- Monitoring workflow progress

Integrates with flow/workflow_execution_engine.py for the new workflow engine.
"""
from typing import Optional, List, Dict, Any
from datetime import datetime
from uuid import UUID, uuid4
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import get_async_session
from core_platform.auth.dependencies import get_current_user_account
from flow.workflow_execution_engine import WorkflowService
import logging

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/flow",
    tags=["workflow-flow"],
    responses={404: {"description": "Not found"}},
)


# --- Request/Response Models ---

class WorkflowCreateRequest(BaseModel):
    """Request model for creating a workflow."""
    name: str = Field(..., description="Workflow name")
    description: Optional[str] = Field(None, description="Workflow description")
    steps: List[Dict[str, Any]] = Field(..., description="List of workflow steps")
    groups: Optional[List[Dict[str, Any]]] = Field(None, description="Optional step groups")
    metadata: Optional[Dict[str, Any]] = Field(None, description="Optional metadata")


class WorkflowStartRequest(BaseModel):
    """Request model for starting a workflow."""
    workflow_input: WorkflowCreateRequest = Field(..., description="Workflow definition")
    context: Dict[str, Any] = Field(..., description="Execution context")


class WorkflowStartResponse(BaseModel):
    """Response model for workflow start."""
    run_id: str = Field(..., description="Workflow run ID")
    status: str = Field(..., description="Workflow status")
    temporal_id: Optional[str] = Field(None, description="Temporal workflow ID if available")
    message: str = Field(..., description="Status message")
    total_steps: int = Field(..., description="Total number of steps")
    context: Dict[str, Any] = Field(..., description="Execution context")


class ApprovalRequest(BaseModel):
    """Request model for workflow step approval."""
    decision: bool = Field(..., description="True to approve, False to reject")
    comment: Optional[str] = Field(None, description="Optional comment")


class ApprovalResponse(BaseModel):
    """Response model for approval action."""
    success: bool = Field(..., description="Whether approval was processed successfully")
    step_id: str = Field(..., description="Step ID that was approved/rejected")
    decision: bool = Field(..., description="Decision made")
    message: str = Field(..., description="Status message")
    decided_by: Optional[str] = Field(None, description="User who made the decision")
    comment: Optional[str] = Field(None, description="Decision comment")


class WorkflowStatusResponse(BaseModel):
    """Response model for workflow status."""
    run_id: str = Field(..., description="Workflow run ID")
    status: str = Field(..., description="Current workflow status")
    workflow_name: str = Field(..., description="Workflow name")
    started_at: str = Field(..., description="Start timestamp")
    completed_at: Optional[str] = Field(None, description="Completion timestamp")
    current_step: Optional[str] = Field(None, description="Currently executing step ID")
    progress: Dict[str, Any] = Field(..., description="Progress information")
    steps: List[Dict[str, Any]] = Field(..., description="Step details")
    pending_approvals: List[Dict[str, Any]] = Field(..., description="Pending approval requests")
    failed_steps: List[str] = Field(..., description="Failed step IDs")
    context: Dict[str, Any] = Field(..., description="Workflow context")
    metadata: Optional[Dict[str, Any]] = Field(None, description="Workflow metadata")
    message: str = Field(..., description="Status message")


# --- API Endpoints ---

@router.post("/workflows/start", response_model=WorkflowStartResponse)
async def start_workflow(
    request: WorkflowStartRequest,
    session: AsyncSession = Depends(get_async_session),
    current_user = Depends(get_current_user_account)
) -> WorkflowStartResponse:
    """
    Start a new workflow execution.
    
    Creates and starts a workflow with the provided definition and context.
    Supports both simple workflows with direct steps and complex workflows with step groups.
    
    Args:
        request: Workflow start request with definition and context
        session: Database session
        current_user: Current authenticated user
        
    Returns:
        WorkflowStartResponse with run details
        
    Raises:
        HTTPException 400: If workflow definition is invalid
        HTTPException 500: If workflow start fails
    """
    try:
        # Get workflow service with session
        service = WorkflowService(session)
        await service.initialize()
        
        # Add user and account info to context
        enriched_context = {
            **request.context,
            "user_id": current_user["user"]["id"],
            "account_id": current_user["account"]["id"],
            "initiated_by": current_user["user"]["email"],
            "initiated_at": datetime.utcnow().isoformat()
        }
        
        # Convert workflow input to dict
        workflow_input_dict = request.workflow_input.dict()
        
        logger.info(
            f"Starting workflow '{workflow_input_dict.get('name')}'",
            extra={
                "user_id": current_user["user"]["id"],
                "account_id": current_user["account"]["id"],
                "workflow_name": workflow_input_dict.get("name"),
                "step_count": len(workflow_input_dict.get("steps", []))
            }
        )
        
        # Start workflow
        result = await service.start_workflow_run(workflow_input_dict, enriched_context)
        
        # Check if start was successful
        if not result.get("run_id"):
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result.get("message", "Failed to start workflow")
            )
        
        response = WorkflowStartResponse(**result)
        
        logger.info(
            f"Successfully started workflow run {response.run_id}",
            extra={
                "run_id": response.run_id,
                "status": response.status,
                "total_steps": response.total_steps
            }
        )
        
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to start workflow: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to start workflow: {str(e)}"
        )


@router.get("/workflows/{run_id}/status", response_model=WorkflowStatusResponse)
async def get_workflow_status(
    run_id: str,
    session: AsyncSession = Depends(get_async_session),
    current_user = Depends(get_current_user_account)
) -> WorkflowStatusResponse:
    """
    Get the current status of a workflow run.
    
    Returns detailed information about the workflow execution including:
    - Current status and progress
    - Step execution details
    - Pending approval requests
    - Error information if applicable
    
    Args:
        run_id: Workflow run identifier
        session: Database session
        current_user: Current authenticated user
        
    Returns:
        WorkflowStatusResponse with detailed status information
        
    Raises:
        HTTPException 404: If workflow run not found
        HTTPException 500: If status retrieval fails
    """
    try:
        # Get workflow service with session
        service = WorkflowService(session)
        await service.initialize()
        
        logger.info(f"Getting status for workflow run {run_id}")
        
        # Get workflow status
        result = await service.get_workflow_status(run_id)
        
        # Check if workflow was found
        if result.get("status") == "not_found":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=result.get("message", f"Workflow run {run_id} not found")
            )
        
        # Check if there was an error
        if result.get("status") == "error":
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result.get("message", "Failed to retrieve workflow status")
            )
        
        response = WorkflowStatusResponse(**result)
        
        logger.info(
            f"Retrieved status for workflow run {run_id}: {response.status}",
            extra={
                "run_id": run_id,
                "status": response.status,
                "progress": response.progress
            }
        )
        
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get workflow status: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get workflow status: {str(e)}"
        )


@router.post("/workflows/steps/{step_id}/approve", response_model=ApprovalResponse)
async def approve_workflow_step(
    step_id: str,
    request: ApprovalRequest,
    session: AsyncSession = Depends(get_async_session),
    current_user = Depends(get_current_user_account)
) -> ApprovalResponse:
    """
    Approve or reject a workflow step.
    
    Processes approval decisions for workflow steps that require manual approval.
    The step_id can be either a step ID or an approval request ID.
    
    Args:
        step_id: Step identifier or approval request ID
        request: Approval decision and optional comment
        session: Database session
        current_user: Current authenticated user
        
    Returns:
        ApprovalResponse with decision details
        
    Raises:
        HTTPException 404: If step not found or not pending approval
        HTTPException 500: If approval processing fails
    """
    try:
        # Get workflow service with session
        service = WorkflowService(session)
        await service.initialize()
        
        user_id = current_user["user"]["id"]
        
        logger.info(
            f"Processing approval for step {step_id}",
            extra={
                "step_id": step_id,
                "decision": request.decision,
                "user_id": user_id,
                "has_comment": bool(request.comment)
            }
        )
        
        # Process approval
        result = await service.approve_step(
            step_id=step_id,
            user_id=user_id,
            decision=request.decision,
            comment=request.comment
        )
        
        # Check if approval was successful
        if not result.get("success"):
            if "not found" in result.get("message", "").lower():
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=result.get("message", "Step not found or not pending approval")
                )
            else:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=result.get("message", "Failed to process approval")
                )
        
        response = ApprovalResponse(
            success=result["success"],
            step_id=result["step_id"],
            decision=result["decision"],
            message=result["message"],
            decided_by=result.get("decided_by"),
            comment=result.get("comment")
        )
        
        logger.info(
            f"Successfully processed approval for step {step_id}",
            extra={
                "step_id": response.step_id,
                "decision": response.decision,
                "decided_by": response.decided_by
            }
        )
        
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to process approval: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process approval: {str(e)}"
        )


@router.get("/workflows/user/pending")
async def get_user_pending_approvals(
    session: AsyncSession = Depends(get_async_session),
    current_user = Depends(get_current_user_account),
    limit: int = Query(50, ge=1, le=100, description="Maximum number of results")
) -> Dict[str, Any]:
    """
    Get pending approvals for the current user.
    
    Returns a list of workflow steps that are waiting for approval from
    the current user, including context and approval details.
    
    Args:
        session: Database session
        current_user: Current authenticated user
        limit: Maximum number of results to return
        
    Returns:
        Dictionary with pending approvals list
    """
    try:
        user_id = current_user["user"]["id"]
        
        logger.info(f"Getting pending approvals for user {user_id}")
        
        # For MVP, return empty list since we don't have user-specific approval tracking yet
        # In production, this would query the approval state manager
        pending_approvals = []
        
        return {
            "user_id": user_id,
            "pending_approvals": pending_approvals,
            "total_count": len(pending_approvals),
            "limit": limit,
            "message": "No pending approvals found" if not pending_approvals else f"Found {len(pending_approvals)} pending approvals"
        }
        
    except Exception as e:
        logger.error(f"Failed to get pending approvals: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get pending approvals: {str(e)}"
        )


@router.get("/workflows/health")
async def workflow_service_health(
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Check the health of the workflow service.
    
    Returns health status and basic service information.
    
    Returns:
        Dictionary with health status
    """
    try:
        # Get workflow service with session
        service = WorkflowService(session)
        await service.initialize()
        
        # Basic health check
        health_info = {
            "status": "healthy",
            "service": "workflow-flow",
            "timestamp": datetime.utcnow().isoformat(),
            "temporal_available": service.temporal_client is not None,
            "active_runs": len(service._active_runs),
            "version": "1.0.0"
        }
        
        logger.info("Workflow service health check completed", extra=health_info)
        
        return health_info
        
    except Exception as e:
        logger.error(f"Workflow service health check failed: {str(e)}")
        return {
            "status": "unhealthy",
            "service": "workflow-flow",
            "timestamp": datetime.utcnow().isoformat(),
            "error": str(e),
            "version": "1.0.0"
        }