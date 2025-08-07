"""
API router for workflow management and resubmission.

This router provides endpoints for:
- Workflow resubmission
- Workflow status queries
- Workflow history retrieval
"""
from typing import Dict, Any, Optional
from uuid import UUID
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.session import get_async_session
from core_platform.services.workflow_service import WorkflowExecutionService
from core_platform.auth.dependencies import get_current_user_account
import logging

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/workflows",
    tags=["workflows"],
    responses={404: {"description": "Not found"}},
)


class WorkflowResubmitRequest(BaseModel):
    """Request model for workflow resubmission."""
    original_run_id: UUID = Field(..., description="ID of the original workflow run to resubmit")
    updated_context: Dict[str, Any] = Field(..., description="Updated context for the new run")
    revision_comment: str = Field(..., description="Comment explaining the resubmission")


class WorkflowResubmitResponse(BaseModel):
    """Response model for workflow resubmission."""
    new_workflow_run_id: UUID
    status: str
    original_run_id: UUID
    revision_comment: str
    revision_number: int = Field(default=1)
    created_at: datetime
    temporal_workflow_id: Optional[str] = None
    
    class Config:
        orm_mode = True


class WorkflowStatusResponse(BaseModel):
    """Response model for workflow status."""
    workflow_run_id: UUID
    status: str
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    current_step: Optional[str]
    total_steps: int
    completed_steps: int
    error_message: Optional[str] = None
    
    class Config:
        orm_mode = True


class WorkflowHistoryResponse(BaseModel):
    """Response model for workflow history."""
    workflow_run_id: UUID
    status: str
    created_at: datetime
    resubmission_count: int = 0
    resubmissions: list[Dict[str, Any]] = []
    
    class Config:
        orm_mode = True


@router.post("/runs/{workflow_run_id}/resubmit", response_model=WorkflowResubmitResponse)
async def resubmit_workflow(
    workflow_run_id: UUID,
    request: WorkflowResubmitRequest,
    session: AsyncSession = Depends(get_async_session),
    current_user = Depends(get_current_user_account)
) -> WorkflowResubmitResponse:
    """
    Resubmit a workflow run with updated context.
    
    This endpoint creates a new workflow run linked to the original,
    preserving the audit trail while allowing for context corrections.
    
    Args:
        workflow_run_id: ID of the workflow run to resubmit
        request: Resubmission request with updated context and comment
        session: Database session
        current_user: Current authenticated user
        
    Returns:
        WorkflowResubmitResponse with new workflow run details
        
    Raises:
        HTTPException 404: If original workflow run not found
        HTTPException 403: If user lacks permission to resubmit
    """
    logger.info(
        f"Resubmitting workflow run {workflow_run_id}",
        extra={
            "user_id": current_user["user"]["id"],
            "original_run_id": str(workflow_run_id),
            "revision_comment": request.revision_comment
        }
    )
    
    try:
        # Initialize service
        service = WorkflowExecutionService(session)
        
        # Get Temporal client if available (mock for now)
        temporal_client = None  # In production, get from dependency
        
        # Perform resubmission
        new_run = await service.resubmit_workflow(
            original_run_id=workflow_run_id,
            revision_comment=request.revision_comment,
            updated_context=request.updated_context,
            user_id=UUID(current_user["user"]["id"]),
            temporal_client=temporal_client
        )
        
        # Build response
        response = WorkflowResubmitResponse(
            new_workflow_run_id=new_run.id,
            status=new_run.status.value if hasattr(new_run.status, 'value') else new_run.status,
            original_run_id=workflow_run_id,
            revision_comment=new_run.revision_comment,
            revision_number=new_run.metadata.get("revision_number", 1) if new_run.metadata else 1,
            created_at=new_run.created_at,
            temporal_workflow_id=new_run.metadata.get("temporal_workflow_id") if new_run.metadata else None
        )
        
        logger.info(
            f"Successfully created resubmission {new_run.id}",
            extra={
                "new_run_id": str(new_run.id),
                "status": response.status
            }
        )
        
        return response
        
    except ValueError as e:
        logger.error(f"Resubmission failed: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Unexpected error during resubmission: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to resubmit workflow"
        )


@router.get("/runs/{workflow_run_id}/status", response_model=WorkflowStatusResponse)
async def get_workflow_status(
    workflow_run_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user = Depends(get_current_user_account)
) -> WorkflowStatusResponse:
    """
    Get the current status of a workflow run.
    
    Args:
        workflow_run_id: ID of the workflow run
        session: Database session
        current_user: Current authenticated user
        
    Returns:
        WorkflowStatusResponse with current status details
        
    Raises:
        HTTPException 404: If workflow run not found
    """
    try:
        service = WorkflowExecutionService(session)
        workflow_run = await service.get_workflow_run(workflow_run_id)
        
        if not workflow_run:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Workflow run {workflow_run_id} not found"
            )
        
        # Get current step
        current_step = await service.get_current_step(workflow_run_id)
        
        # Count steps
        total_steps = len(workflow_run.step_runs) if workflow_run.step_runs else 0
        completed_steps = sum(
            1 for step in workflow_run.step_runs
            if step.status in ["approved", "rejected", "skipped"]
        ) if workflow_run.step_runs else 0
        
        return WorkflowStatusResponse(
            workflow_run_id=workflow_run.id,
            status=workflow_run.status.value if hasattr(workflow_run.status, 'value') else workflow_run.status,
            started_at=workflow_run.started_at,
            completed_at=workflow_run.completed_at,
            current_step=current_step.step_id if current_step else None,
            total_steps=total_steps,
            completed_steps=completed_steps,
            error_message=workflow_run.error_message
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting workflow status: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get workflow status"
        )


@router.get("/runs/{workflow_run_id}/history", response_model=WorkflowHistoryResponse)
async def get_workflow_history(
    workflow_run_id: UUID,
    include_resubmissions: bool = True,
    session: AsyncSession = Depends(get_async_session),
    current_user = Depends(get_current_user_account)
) -> WorkflowHistoryResponse:
    """
    Get the complete history of a workflow run including resubmissions.
    
    Args:
        workflow_run_id: ID of the workflow run
        include_resubmissions: Whether to include resubmission chain
        session: Database session
        current_user: Current authenticated user
        
    Returns:
        WorkflowHistoryResponse with history details
        
    Raises:
        HTTPException 404: If workflow run not found
    """
    try:
        service = WorkflowExecutionService(session)
        workflow_run = await service.get_workflow_run(workflow_run_id)
        
        if not workflow_run:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Workflow run {workflow_run_id} not found"
            )
        
        # Build resubmission history
        resubmissions = []
        if include_resubmissions and workflow_run.metadata:
            # In production, query for actual resubmissions
            resubmission_count = workflow_run.metadata.get("resubmission_count", 0)
            # Mock data for demonstration
            if resubmission_count > 0:
                resubmissions = [
                    {
                        "id": str(workflow_run.metadata.get("latest_resubmission_id")),
                        "revision_number": resubmission_count,
                        "created_at": datetime.utcnow().isoformat(),
                        "status": "running"
                    }
                ]
        
        return WorkflowHistoryResponse(
            workflow_run_id=workflow_run.id,
            status=workflow_run.status.value if hasattr(workflow_run.status, 'value') else workflow_run.status,
            created_at=workflow_run.created_at,
            resubmission_count=len(resubmissions),
            resubmissions=resubmissions
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting workflow history: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get workflow history"
        )


@router.post("/runs/{workflow_run_id}/cancel")
async def cancel_workflow(
    workflow_run_id: UUID,
    reason: str = "User requested cancellation",
    session: AsyncSession = Depends(get_async_session),
    current_user = Depends(get_current_user_account)
) -> Dict[str, Any]:
    """
    Cancel a running workflow.
    
    Args:
        workflow_run_id: ID of the workflow run to cancel
        reason: Cancellation reason
        session: Database session
        current_user: Current authenticated user
        
    Returns:
        Cancellation confirmation
        
    Raises:
        HTTPException 404: If workflow run not found
    """
    logger.info(f"Cancelling workflow run {workflow_run_id}: {reason}")
    
    try:
        # In production, update database and send Temporal signal
        # For now, return mock response
        return {
            "workflow_run_id": str(workflow_run_id),
            "status": "cancelled",
            "cancel_reason": reason,
            "cancelled_by": current_user["user"]["id"],
            "cancelled_at": datetime.utcnow().isoformat()
        }
        
    except Exception as e:
        logger.error(f"Error cancelling workflow: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to cancel workflow"
        )