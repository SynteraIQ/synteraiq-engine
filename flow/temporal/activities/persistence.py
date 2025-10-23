"""
Database persistence activities.

Clean, focused activities for workflow and step persistence operations.
"""
from typing import Dict, Any, Optional, List
from uuid import UUID, uuid4
from datetime import datetime
import logging
import json

from temporalio import activity
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update

logger = logging.getLogger(__name__)


@activity.defn
async def create_workflow_run_activity(
    workflow_definition: Dict[str, Any],
    context: Dict[str, Any],
    run_id: Optional[str] = None
) -> Dict[str, Any]:
    """
    Create a new workflow run record in the database.
    
    Args:
        workflow_definition: Workflow definition with id, name, version, etc.
        context: Execution context with account_id, user_id, etc.
        run_id: Optional workflow run ID (generated if not provided)
        
    Returns:
        Created workflow run record:
            - id: Workflow run ID
            - workflow_id: Workflow definition ID
            - status: Initial status (running)
            - created_at: Creation timestamp
            - context: Stored context
    """
    from core_platform.db.async_session import get_async_session
    from core_platform.entities.workflow.workflow_run import WorkflowRun
    from core_platform.entities.workflow.constants import RUN_STATUS_RUNNING
    
    run_id = run_id or str(uuid4())
    workflow_id = workflow_definition.get("id", "unknown")
    workflow_name = workflow_definition.get("name", workflow_id)
    
    logger.info(f"[Persistence] Creating workflow run '{run_id}' for workflow '{workflow_name}'")
    
    try:
        async with get_async_session() as session:
            # Create workflow run entity
            workflow_run = WorkflowRun(
                id=UUID(run_id) if isinstance(run_id, str) else run_id,
                workflow_id=workflow_id,
                workflow_name=workflow_name,
                workflow_version=workflow_definition.get("version", "1.0"),
                status=RUN_STATUS_RUNNING,
                account_id=UUID(context.get("account_id")) if context.get("account_id") else None,
                user_id=UUID(context.get("user_id")) if context.get("user_id") else None,
                context=context,
                definition=workflow_definition,
                created_at=datetime.utcnow(),
                started_at=datetime.utcnow()
            )
            
            session.add(workflow_run)
            await session.commit()
            await session.refresh(workflow_run)
            
            logger.info(f"[Persistence] Created workflow run '{run_id}' with status RUNNING")
            
            return {
                "id": str(workflow_run.id),
                "workflow_id": workflow_run.workflow_id,
                "workflow_name": workflow_run.workflow_name,
                "status": workflow_run.status.value,
                "created_at": workflow_run.created_at.isoformat(),
                "context": workflow_run.context
            }
            
    except Exception as e:
        logger.error(f"[Persistence] Failed to create workflow run: {str(e)}")
        # Return minimal record on failure
        return {
            "id": run_id,
            "workflow_id": workflow_id,
            "status": "error",
            "error": str(e),
            "created_at": datetime.utcnow().isoformat()
        }


@activity.defn
async def update_step_status_activity(
    workflow_run_id: str,
    step_id: str,
    status: str,
    outputs: Optional[Dict[str, Any]] = None,
    error: Optional[str] = None
) -> Dict[str, Any]:
    """
    Update the status of a workflow step.
    
    Args:
        workflow_run_id: ID of the workflow run
        step_id: ID of the step to update
        status: New status (running, completed, failed, etc.)
        outputs: Optional step outputs
        error: Optional error message
        
    Returns:
        Updated step record:
            - step_id: Step ID
            - status: Updated status
            - updated_at: Update timestamp
    """
    from flow.core.db import get_async_session
    from flow.core.entities import WorkflowStep, StepStatus as EntityStepStatus
    
    logger.info(
        f"[Persistence] Updating step '{step_id}' in workflow '{workflow_run_id}' "
        f"to status '{status}'"
    )
    
    try:
        async with get_async_session() as session:
            # Find or create step record
            stmt = select(WorkflowStep).where(
                WorkflowStep.workflow_run_id == UUID(workflow_run_id),
                WorkflowStep.step_id == step_id
            )
            result = await session.execute(stmt)
            step = result.scalar_one_or_none()
            
            if not step:
                # Create new step record
                step = WorkflowStep(
                    workflow_run_id=UUID(workflow_run_id),
                    step_id=step_id,
                    status=EntityStepStatus(status.upper()),
                    started_at=datetime.utcnow() if status == "running" else None,
                    completed_at=datetime.utcnow() if status in ["completed", "failed"] else None,
                    outputs=outputs or {},
                    error=error
                )
                session.add(step)
            else:
                # Update existing step
                step.status = EntityStepStatus(status.upper())
                step.outputs = outputs or step.outputs
                step.error = error or step.error
                step.updated_at = datetime.utcnow()
                
                if status == "running" and not step.started_at:
                    step.started_at = datetime.utcnow()
                elif status in ["completed", "failed", "error"]:
                    step.completed_at = datetime.utcnow()
            
            await session.commit()
            await session.refresh(step)
            
            logger.info(f"[Persistence] Updated step '{step_id}' to status '{status}'")
            
            return {
                "step_id": step.step_id,
                "status": step.status.value,
                "updated_at": step.updated_at.isoformat(),
                "outputs": step.outputs,
                "error": step.error
            }
            
    except Exception as e:
        logger.error(f"[Persistence] Failed to update step status: {str(e)}")
        return {
            "step_id": step_id,
            "status": status,
            "error": str(e),
            "updated_at": datetime.utcnow().isoformat()
        }


@activity.defn
async def complete_workflow_run_activity(
    workflow_run_id: str,
    status: str,
    outputs: Optional[Dict[str, Any]] = None,
    error: Optional[str] = None
) -> Dict[str, Any]:
    """
    Mark a workflow run as completed.
    
    Args:
        workflow_run_id: ID of the workflow run to complete
        status: Final status (completed, failed, cancelled)
        outputs: Optional workflow outputs
        error: Optional error message
        
    Returns:
        Updated workflow run record:
            - id: Workflow run ID
            - status: Final status
            - completed_at: Completion timestamp
            - duration_seconds: Total execution time
    """
    from core_platform.db.async_session import get_async_session
    from core_platform.entities.workflow.workflow_run import WorkflowRun
    from core_platform.entities.workflow.constants import RUN_STATUS_RUNNING
    
    logger.info(f"[Persistence] Completing workflow run '{workflow_run_id}' with status '{status}'")
    
    try:
        async with get_async_session() as session:
            # Get workflow run
            stmt = select(WorkflowRun).where(WorkflowRun.id == UUID(workflow_run_id))
            result = await session.execute(stmt)
            workflow_run = result.scalar_one_or_none()
            
            if not workflow_run:
                logger.error(f"[Persistence] Workflow run '{workflow_run_id}' not found")
                return {
                    "id": workflow_run_id,
                    "status": "error",
                    "error": "Workflow run not found",
                    "completed_at": datetime.utcnow().isoformat()
                }
            
            # Update workflow run
            workflow_run.status = WorkflowStatus(status.upper())
            workflow_run.completed_at = datetime.utcnow()
            workflow_run.outputs = outputs or workflow_run.outputs
            workflow_run.error = error or workflow_run.error
            
            # Calculate duration
            if workflow_run.started_at:
                duration = (workflow_run.completed_at - workflow_run.started_at).total_seconds()
            else:
                duration = 0
            
            await session.commit()
            await session.refresh(workflow_run)
            
            logger.info(
                f"[Persistence] Completed workflow run '{workflow_run_id}' "
                f"with status '{status}' after {duration:.2f} seconds"
            )
            
            return {
                "id": str(workflow_run.id),
                "status": workflow_run.status.value,
                "completed_at": workflow_run.completed_at.isoformat(),
                "duration_seconds": duration,
                "outputs": workflow_run.outputs,
                "error": workflow_run.error
            }
            
    except Exception as e:
        logger.error(f"[Persistence] Failed to complete workflow run: {str(e)}")
        return {
            "id": workflow_run_id,
            "status": status,
            "error": str(e),
            "completed_at": datetime.utcnow().isoformat()
        }


@activity.defn
async def get_workflow_run_activity(workflow_run_id: str) -> Dict[str, Any]:
    """
    Get workflow run details from database.
    
    Args:
        workflow_run_id: ID of the workflow run
        
    Returns:
        Workflow run details including steps
    """
    from flow.core.db import get_async_session
    from flow.core.entities import WorkflowRun, WorkflowStep
    
    logger.info(f"[Persistence] Getting workflow run '{workflow_run_id}'")
    
    try:
        async with get_async_session() as session:
            # Get workflow run with steps
            stmt = select(WorkflowRun).where(WorkflowRun.id == UUID(workflow_run_id))
            result = await session.execute(stmt)
            workflow_run = result.scalar_one_or_none()
            
            if not workflow_run:
                return {
                    "found": False,
                    "error": f"Workflow run '{workflow_run_id}' not found"
                }
            
            # Get all steps for this workflow
            stmt = select(WorkflowStep).where(
                WorkflowStep.workflow_run_id == UUID(workflow_run_id)
            ).order_by(WorkflowStep.created_at)
            result = await session.execute(stmt)
            steps = result.scalars().all()
            
            # Serialize workflow run
            return {
                "found": True,
                "id": str(workflow_run.id),
                "workflow_id": workflow_run.workflow_id,
                "workflow_name": workflow_run.workflow_name,
                "status": workflow_run.status.value,
                "created_at": workflow_run.created_at.isoformat(),
                "started_at": workflow_run.started_at.isoformat() if workflow_run.started_at else None,
                "completed_at": workflow_run.completed_at.isoformat() if workflow_run.completed_at else None,
                "context": workflow_run.context,
                "outputs": workflow_run.outputs,
                "error": workflow_run.error,
                "steps": [
                    {
                        "step_id": step.step_id,
                        "status": step.status.value,
                        "started_at": step.started_at.isoformat() if step.started_at else None,
                        "completed_at": step.completed_at.isoformat() if step.completed_at else None,
                        "outputs": step.outputs,
                        "error": step.error
                    }
                    for step in steps
                ]
            }
            
    except Exception as e:
        logger.error(f"[Persistence] Failed to get workflow run: {str(e)}")
        return {
            "found": False,
            "error": str(e)
        }


@activity.defn
async def list_workflow_runs_activity(
    account_id: Optional[str] = None,
    workflow_id: Optional[str] = None,
    status: Optional[str] = None,
    limit: int = 100
) -> List[Dict[str, Any]]:
    """
    List workflow runs with optional filtering.
    
    Args:
        account_id: Filter by account ID
        workflow_id: Filter by workflow definition ID
        status: Filter by status
        limit: Maximum number of results
        
    Returns:
        List of workflow run summaries
    """
    from core_platform.db.async_session import get_async_session
    from core_platform.entities.workflow.workflow_run import WorkflowRun
    from core_platform.entities.workflow.constants import RUN_STATUS_RUNNING
    
    logger.info(
        f"[Persistence] Listing workflow runs "
        f"(account={account_id}, workflow={workflow_id}, status={status})"
    )
    
    try:
        async with get_async_session() as session:
            # Build query
            stmt = select(WorkflowRun)
            
            if account_id:
                stmt = stmt.where(WorkflowRun.account_id == UUID(account_id))
            if workflow_id:
                stmt = stmt.where(WorkflowRun.workflow_id == workflow_id)
            if status:
                stmt = stmt.where(WorkflowRun.status == WorkflowStatus(status.upper()))
            
            stmt = stmt.order_by(WorkflowRun.created_at.desc()).limit(limit)
            
            result = await session.execute(stmt)
            workflow_runs = result.scalars().all()
            
            logger.info(f"[Persistence] Found {len(workflow_runs)} workflow runs")
            
            return [
                {
                    "id": str(run.id),
                    "workflow_id": run.workflow_id,
                    "workflow_name": run.workflow_name,
                    "status": run.status.value,
                    "created_at": run.created_at.isoformat(),
                    "completed_at": run.completed_at.isoformat() if run.completed_at else None,
                    "account_id": str(run.account_id) if run.account_id else None,
                    "user_id": str(run.user_id) if run.user_id else None
                }
                for run in workflow_runs
            ]
            
    except Exception as e:
        logger.error(f"[Persistence] Failed to list workflow runs: {str(e)}")
        return []