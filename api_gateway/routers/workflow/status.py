"""
Workflow Status API Router

Provides workflow run status information for frontend consumption.
Shows real-time status from WorkflowRun and StepRuns.
"""

from typing import List, Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel

from api_gateway.dependencies import get_db_session, get_current_user, CurrentUser
from core_platform.entities.core.workflow import WorkflowRun
from core_platform.entities.core.workflow.workflow_run import StepRun

router = APIRouter(
    prefix="/api/v1/workflow/workflows",
    tags=["Workflow Status"]
)

class WorkflowStepResponse(BaseModel):
    step_id: str
    step_name: str
    step_type: str
    status: str
    assigned_to: Optional[str] = None
    assigned_to_name: Optional[str] = None
    completed_by: Optional[str] = None
    completed_by_name: Optional[str] = None
    completed_at: Optional[str] = None
    comments: Optional[str] = None
    decision: Optional[str] = None
    step_order: int = 0

class WorkflowStatusResponse(BaseModel):
    workflow_run_id: str
    status: str
    current_step: Optional[str] = None
    steps: List[WorkflowStepResponse]
    created_at: str
    updated_at: str

@router.get("/{workflow_run_id}/status", response_model=WorkflowStatusResponse)
async def get_workflow_status(
    workflow_run_id: UUID,
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> WorkflowStatusResponse:
    """
    Get workflow run status with all steps.
    
    Returns real-time status from WorkflowRun and StepRuns.
    """
    # Import here to avoid circular imports
    from sqlalchemy.orm import selectinload
    from sqlalchemy import select
    
    # Get workflow run with step runs
    stmt = select(WorkflowRun).options(
        selectinload(WorkflowRun.step_runs)
    ).where(WorkflowRun.id == workflow_run_id)
    
    result = await session.execute(stmt)
    workflow_run = result.scalar_one_or_none()
    
    if not workflow_run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workflow run {workflow_run_id} not found"
        )
    
    # Verify access - check account
    if workflow_run.account_id != current_user.account_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this workflow run"
        )
    
    # Convert step runs to response format
    steps = []
    current_step = None
    
    if workflow_run.step_runs:
        # Sort by step order
        sorted_steps = sorted(workflow_run.step_runs, key=lambda x: getattr(x, 'step_order', 0))
        
        for step_run in sorted_steps:
            step_response = WorkflowStepResponse(
                step_id=str(step_run.id),
                step_name=step_run.step_name,
                step_type=step_run.step_type,
                status=step_run.status,
                assigned_to=str(step_run.assigned_to) if step_run.assigned_to else None,
                assigned_to_name=None,  # Could be populated from User table if needed
                completed_by=None,  # Could be populated from created_by/updated_by
                completed_by_name=None,
                completed_at=step_run.completed_at.isoformat() if step_run.completed_at else None,
                comments=step_run.comments,
                decision=step_run.decision,
                step_order=getattr(step_run, 'step_order', 0)
            )
            steps.append(step_response)
            
            # Determine current step (first pending step)
            if step_run.status in ['PENDING', 'RUNNING'] and current_step is None:
                current_step = step_run.step_name
    
    return WorkflowStatusResponse(
        workflow_run_id=str(workflow_run.id),
        status=workflow_run.status,
        current_step=current_step,
        steps=steps,
        created_at=workflow_run.created_at.isoformat(),
        updated_at=workflow_run.updated_at.isoformat()
    )