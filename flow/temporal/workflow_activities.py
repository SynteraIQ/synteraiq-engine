"""
Temporal activities for workflow and step run persistence.

These activities handle database operations for persisting workflow execution
state, providing durability and audit trail for workflow runs.
"""
from typing import Dict, Any, Optional, List
from datetime import datetime
from uuid import UUID, uuid4
import json
import logging

from temporalio import activity
from sqlalchemy.ext.asyncio import AsyncSession

# Mock for testing - replace with actual imports in production
# from core_platform.db.session import get_async_session
# from core_platform.data_layer.workflow_repository import WorkflowRunRepository, StepRunRepository

# Mock implementations for testing
async def get_async_session():
    """Mock database session for testing."""
    class MockSession:
        async def commit(self): pass
        async def execute(self, stmt): pass
        async def refresh(self, obj): pass
        def add(self, obj): pass
        def add_all(self, objs): pass
    yield MockSession()

class WorkflowRunRepository:
    """Mock repository for testing."""
    def __init__(self, session): pass
    async def create(self, data): return str(uuid4())
    async def update_status(self, *args, **kwargs): pass
    async def get_by_id(self, id, **kwargs): return None

class StepRunRepository:
    """Mock repository for testing."""
    def __init__(self, session): pass
    async def create(self, data): return str(uuid4())
    async def update_status(self, *args, **kwargs): pass
    async def bulk_create(self, data): return [str(uuid4()) for _ in data]
    async def list_by_workflow_run(self, id): return []

logger = logging.getLogger(__name__)


@activity.defn
async def create_workflow_run(data: Dict[str, Any]) -> str:
    """
    Create a new WorkflowRun in the database.
    
    Args:
        data: Dictionary containing WorkflowRun data including:
            - workflow_id: ID of the workflow definition
            - template_id: Optional template ID
            - target_entity_type: Type of entity (e.g., "CapExProposal")
            - target_entity_id: ID of the target entity
            - status: Initial status (usually "pending")
            - started_at: Start timestamp
            - context: Execution context
            - account_id: Account ID
            - created_by: User ID who initiated
            
    Returns:
        The created WorkflowRun ID as string
    """
    async for session in get_async_session():
        try:
            repo = WorkflowRunRepository(session)
            
            # Ensure required fields
            workflow_run_data = {
                "id": data.get("id") or str(uuid4()),
                "workflow_id": data.get("workflow_id"),
                "template_id": data.get("template_id"),
                "target_entity_type": data.get("target_entity_type", "Generic"),
                "target_entity_id": data.get("target_entity_id") or str(uuid4()),
                "status": data.get("status", "pending"),
                "started_at": datetime.fromisoformat(data["started_at"]) if isinstance(data.get("started_at"), str) else data.get("started_at"),
                "context": data.get("context", {}),
                "account_id": data.get("account_id"),
                "created_by": data.get("created_by") or data.get("user_id")
            }
            
            workflow_run_id = await repo.create(workflow_run_data)
            
            logger.info(f"Created WorkflowRun with ID: {workflow_run_id}")
            return workflow_run_id
            
        except Exception as e:
            logger.error(f"Failed to create WorkflowRun: {str(e)}")
            raise


@activity.defn
async def update_workflow_run(
    workflow_run_id: str,
    status: str,
    completed_at: Optional[str] = None,
    error: Optional[str] = None,
    outputs: Optional[Dict[str, Any]] = None
) -> None:
    """
    Update WorkflowRun status and completion information.
    
    Args:
        workflow_run_id: The workflow run ID to update
        status: New status (e.g., "completed", "error", "cancelled")
        completed_at: Completion timestamp in ISO format
        error: Error message if workflow failed
        outputs: Final outputs from workflow execution
    """
    async for session in get_async_session():
        try:
            repo = WorkflowRunRepository(session)
            
            await repo.update_status(
                workflow_run_id=workflow_run_id,
                status=status,
                completed_at=completed_at,
                error=error,
                outputs=outputs
            )
            
            logger.info(f"Updated WorkflowRun {workflow_run_id} to status: {status}")
            
        except Exception as e:
            logger.error(f"Failed to update WorkflowRun {workflow_run_id}: {str(e)}")
            raise


@activity.defn
async def create_step_run(data: Dict[str, Any]) -> str:
    """
    Create a new StepRun for tracking step execution.
    
    Args:
        data: Dictionary containing StepRun data including:
            - workflow_run_id: Parent workflow run ID
            - step_id: Step identifier from workflow definition
            - status: Initial status (usually "pending")
            - started_at: Start timestamp
            - inputs: Step input data
            - assigned_to: Optional user assignment
            - assigned_role: Optional role assignment
            
    Returns:
        The created StepRun ID as string
    """
    async for session in get_async_session():
        try:
            repo = StepRunRepository(session)
            
            # Prepare step run data
            step_run_data = {
                "id": data.get("id") or str(uuid4()),
                "workflow_run_id": data["workflow_run_id"],
                "step_id": data["step_id"],
                "status": data.get("status", "pending"),
                "started_at": datetime.fromisoformat(data["started_at"]) if isinstance(data.get("started_at"), str) else data.get("started_at"),
                "inputs": data.get("inputs", {}),
                "assigned_to": data.get("assigned_to"),
                "assigned_role": data.get("assigned_role")
            }
            
            step_run_id = await repo.create(step_run_data)
            
            logger.info(f"Created StepRun with ID: {step_run_id} for step: {data['step_id']}")
            return step_run_id
            
        except Exception as e:
            logger.error(f"Failed to create StepRun: {str(e)}")
            raise


@activity.defn
async def update_step_run(
    step_run_id: str,
    status: str,
    outputs: Optional[Dict[str, Any]] = None,
    completed_at: Optional[str] = None,
    error: Optional[str] = None
) -> None:
    """
    Update StepRun status and outputs after execution.
    
    Args:
        step_run_id: The step run ID to update
        status: New status (e.g., "success", "error", "skipped")
        outputs: Output data from step execution
        completed_at: Completion timestamp in ISO format
        error: Error message if step failed
    """
    async for session in get_async_session():
        try:
            repo = StepRunRepository(session)
            
            await repo.update_status(
                step_run_id=step_run_id,
                status=status,
                outputs=outputs,
                completed_at=completed_at,
                error=error
            )
            
            logger.info(f"Updated StepRun {step_run_id} to status: {status}")
            
        except Exception as e:
            logger.error(f"Failed to update StepRun {step_run_id}: {str(e)}")
            raise


@activity.defn
async def bulk_create_step_runs(step_runs: List[Dict[str, Any]]) -> List[str]:
    """
    Create multiple StepRuns in a single transaction.
    
    Useful for creating all step runs at workflow start for better tracking.
    
    Args:
        step_runs: List of step run data dictionaries
        
    Returns:
        List of created StepRun IDs
    """
    async for session in get_async_session():
        try:
            repo = StepRunRepository(session)
            
            # Prepare all step runs
            prepared_runs = []
            for data in step_runs:
                step_run_data = {
                    "id": data.get("id") or str(uuid4()),
                    "workflow_run_id": data["workflow_run_id"],
                    "step_id": data["step_id"],
                    "status": data.get("status", "pending"),
                    "started_at": datetime.fromisoformat(data["started_at"]) if isinstance(data.get("started_at"), str) else data.get("started_at"),
                    "inputs": data.get("inputs", {}),
                    "assigned_to": data.get("assigned_to"),
                    "assigned_role": data.get("assigned_role")
                }
                prepared_runs.append(step_run_data)
            
            step_run_ids = await repo.bulk_create(prepared_runs)
            
            logger.info(f"Created {len(step_run_ids)} StepRuns in bulk")
            return step_run_ids
            
        except Exception as e:
            logger.error(f"Failed to bulk create StepRuns: {str(e)}")
            raise


@activity.defn
async def get_workflow_run_status(workflow_run_id: str) -> Dict[str, Any]:
    """
    Get current status of a workflow run.
    
    Args:
        workflow_run_id: The workflow run ID to query
        
    Returns:
        Dictionary with workflow run status and step summaries
    """
    async for session in get_async_session():
        try:
            workflow_repo = WorkflowRunRepository(session)
            step_repo = StepRunRepository(session)
            
            # Get workflow run
            workflow_run = await workflow_repo.get_by_id(workflow_run_id, include_steps=True)
            
            if not workflow_run:
                return {"error": f"WorkflowRun {workflow_run_id} not found"}
            
            # Get step runs
            step_runs = await step_repo.list_by_workflow_run(workflow_run_id)
            
            # Build status summary
            status = {
                "workflow_run_id": str(workflow_run.id),
                "status": workflow_run.status,
                "started_at": workflow_run.started_at.isoformat() if workflow_run.started_at else None,
                "completed_at": workflow_run.completed_at.isoformat() if workflow_run.completed_at else None,
                "target_entity_type": workflow_run.target_entity_type,
                "target_entity_id": str(workflow_run.target_entity_id),
                "total_steps": len(step_runs),
                "completed_steps": sum(1 for s in step_runs if s.status in ["approved", "rejected", "skipped"]),
                "pending_steps": sum(1 for s in step_runs if s.status == "pending"),
                "error_steps": sum(1 for s in step_runs if s.status == "error"),
                "steps": [
                    {
                        "step_id": s.step_id,
                        "status": s.status,
                        "started_at": s.started_at.isoformat() if s.started_at else None,
                        "completed_at": s.completed_at.isoformat() if s.completed_at else None
                    }
                    for s in step_runs
                ]
            }
            
            return status
            
        except Exception as e:
            logger.error(f"Failed to get WorkflowRun status: {str(e)}")
            raise