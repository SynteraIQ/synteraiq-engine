"""
Database persistence activities.

Clean, focused activities for workflow and step persistence operations.
"""
from typing import Dict, Any, Optional, List
from uuid import UUID, uuid4
from datetime import datetime, timezone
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
    from core_platform.constants import RUN_STATUS_RUNNING
    
    run_id = run_id or str(uuid4())
    
    # Extract workflow definition ID from context (most reliable source)
    workflow_id = (
        context.get("workflow", {}).get("definition_id") or  # From context.workflow.definition_id
        workflow_definition.get("id") or                      # Fallback to definition.id
        "unknown"
    )
    workflow_name = workflow_definition.get("name", workflow_id)
    
    logger.info(
        f"[Persistence] Initializing workflow run '{run_id}' "
        f"for workflow '{workflow_name}' (def_id: {workflow_id})"
    )
    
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
            
            # Store workflow definition info in context
            enriched_context = {
                **context,
                "workflow_id": workflow_id,
                "workflow_name": workflow_name,
                "workflow_version": workflow_definition.get("version", "1.0"),
                "workflow_definition": workflow_definition
            }
            
            # Extract entity info from context
            entity_info = context.get("entity", {})
            entity_type = entity_info.get("type", context.get("entity_type", "workflow"))
            entity_id = entity_info.get("id", context.get("entity_id", run_id))
            
            # Get account_id and workspace_id
            account_id = context.get("account_id")
            workspace_id = context.get("workspace_id", account_id)  # Use account_id as fallback
            user_id = context.get("user_id") or context.get("user", {}).get("id")
            
            # Check if workflow run already exists (created by service layer)
            run_uuid = UUID(run_id) if isinstance(run_id, str) else run_id
            stmt = select(WorkflowRun).where(WorkflowRun.id == run_uuid)
            result = await session.execute(stmt)
            existing_run = result.scalar_one_or_none()
            
            if existing_run:
                # Update existing workflow run with enriched context
                logger.info(f"[Persistence] Workflow run '{run_id}' already exists, updating context")
                existing_run.context = enriched_context
                existing_run.status = RUN_STATUS_RUNNING
                if not existing_run.started_at:
                    existing_run.started_at = datetime.now(timezone.utc).replace(tzinfo=None)
                
                await session.commit()
                await session.refresh(existing_run)
                
                logger.info(f"[Persistence] Updated existing workflow run '{run_id}'")
                
                return {
                    "id": str(existing_run.id),
                    "workflow_id": workflow_id,
                    "workflow_name": workflow_name,
                    "status": existing_run.status,
                    "created_at": existing_run.created_at.isoformat(),
                    "context": existing_run.context
                }
            else:
                # Create new workflow run
                logger.info(f"[Persistence] Creating new workflow run '{run_id}'")
                workflow_run = WorkflowRun(
                    id=run_uuid,
                    workflow_definition_id=UUID(workflow_id) if workflow_id != "unknown" else run_uuid,
                    entity_type=entity_type,
                    entity_id=UUID(entity_id) if entity_id else run_uuid,
                    run_number=run_id[:8],  # Use first 8 chars of run_id as run_number
                    status=RUN_STATUS_RUNNING,
                    account_id=UUID(account_id) if account_id else None,
                    workspace_id=UUID(workspace_id) if workspace_id else None,
                    started_by=UUID(user_id) if user_id else run_uuid,
                    context=enriched_context,
                    created_at=datetime.now(timezone.utc).replace(tzinfo=None),
                    started_at=datetime.now(timezone.utc).replace(tzinfo=None)
                )
                
                session.add(workflow_run)
                await session.commit()
                await session.refresh(workflow_run)
                
                logger.info(f"[Persistence] Created workflow run '{run_id}' with status RUNNING")
                
                return {
                    "id": str(workflow_run.id),
                    "workflow_id": workflow_id,
                    "workflow_name": workflow_name,
                    "status": workflow_run.status,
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
            "created_at": datetime.now(timezone.utc).replace(tzinfo=None).isoformat()
        }


@activity.defn
async def update_step_status_activity(
    workflow_run_id: str,
    step_id: str,
    status: str,
    result_data: Optional[Dict[str, Any]] = None,
    error_message: Optional[str] = None
) -> Dict[str, Any]:
    """
    Update the status of a workflow step.
    
    Args:
        workflow_run_id: ID of the workflow run
        step_id: ID of the step to update
        status: New status (running, completed, failed, etc.)
        result_data: Optional step result data
        error_message: Optional error message
        
    Returns:
        Updated step record:
            - step_id: Step ID
            - status: Updated status
            - updated_at: Update timestamp
    """
    from core_platform.db.async_session import AsyncSessionLocal
    from core_platform.entities.workflow.step_run import StepRun as WorkflowStep
    
    logger.info(
        f"[Persistence] Updating step '{step_id}' in workflow '{workflow_run_id}' "
        f"to status '{status}'"
    )
    
    # Sanitize result_data to ensure it's JSON serializable
    clean_result = {}
    if result_data:
        try:
            # Convert to JSON and back to ensure it's clean
            clean_result = json.loads(json.dumps(result_data, default=str))
        except Exception as e:
            logger.warning(f"[Persistence] Could not serialize result data: {e}, using empty dict")
            clean_result = {}
    
    try:
        async with AsyncSessionLocal() as session:
            # First get the workflow run to extract workspace_id and account_id
            from core_platform.entities.workflow.workflow_run import WorkflowRun
            
            workflow_run_stmt = select(WorkflowRun).where(WorkflowRun.id == UUID(workflow_run_id))
            workflow_run_result = await session.execute(workflow_run_stmt)
            workflow_run = workflow_run_result.scalar_one_or_none()
            
            if not workflow_run:
                logger.error(f"[Persistence] WorkflowRun '{workflow_run_id}' not found")
                return {
                    "step_id": step_id,
                    "status": "error",
                    "error": f"WorkflowRun '{workflow_run_id}' not found",
                    "updated_at": datetime.now(timezone.utc).replace(tzinfo=None).isoformat()
                }
            
            # Find or create step record
            stmt = select(WorkflowStep).where(
                WorkflowStep.workflow_run_id == UUID(workflow_run_id),
                WorkflowStep.step_id == step_id
            )
            query_result = await session.execute(stmt)
            step = query_result.scalar_one_or_none()
            
            if not step:
                # Create new step record with workspace_id and account_id from workflow_run
                step = WorkflowStep(
                    workflow_run_id=UUID(workflow_run_id),
                    step_id=step_id,
                    step_name=step_id,  # Use step_id as name initially
                    step_type="action",  # Default step type
                    status=status.lower(),
                    started_at=datetime.now(timezone.utc).replace(tzinfo=None) if status == "running" else None,
                    completed_at=datetime.now(timezone.utc).replace(tzinfo=None) if status in ["completed", "failed"] else None,
                    result=clean_result,
                    error_message=error_message,
                    workspace_id=workflow_run.workspace_id,
                    account_id=workflow_run.account_id
                )
                session.add(step)
            else:
                # Update existing step
                step.status = status.lower()
                if clean_result:
                    step.result = clean_result
                step.error_message = error_message or step.error_message
                step.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
                
                if status == "running" and not step.started_at:
                    step.started_at = datetime.now(timezone.utc).replace(tzinfo=None)
                elif status in ["completed", "failed", "error"]:
                    step.completed_at = datetime.now(timezone.utc).replace(tzinfo=None)
            
            await session.commit()
            await session.refresh(step)
            
            logger.info(f"[Persistence] Updated step '{step_id}' to status '{status}'")
            
            return {
                "step_id": step.step_id,
                "status": step.status,
                "updated_at": step.updated_at.isoformat(),
                "result": step.result,
                "error_message": step.error_message
            }
            
    except Exception as e:
        logger.error(f"[Persistence] Failed to update step status: {str(e)}")
        return {
            "step_id": step_id,
            "status": status,
            "error": str(e),
            "updated_at": datetime.now(timezone.utc).replace(tzinfo=None).isoformat()
        }


@activity.defn
async def complete_workflow_run_activity(
    workflow_run_id: str,
    status: str,
    context_update: Optional[Dict[str, Any]] = None,
    error_message: Optional[str] = None
) -> Dict[str, Any]:
    """
    Mark a workflow run as completed.
    
    Args:
        workflow_run_id: ID of the workflow run to complete
        status: Final status (completed, failed, cancelled)
        context_update: Optional context updates (including outputs)
        error_message: Optional error message
        
    Returns:
        Updated workflow run record:
            - id: Workflow run ID
            - status: Final status
            - completed_at: Completion timestamp
            - duration_seconds: Total execution time
    """
    from core_platform.db.async_session import get_async_session
    from core_platform.entities.workflow.workflow_run import WorkflowRun
    from core_platform.constants import RUN_STATUS_RUNNING
    
    logger.info(f"[Persistence] Completing workflow run '{workflow_run_id}' with status '{status}'")
    
    try:
        async with AsyncSessionLocal() as session:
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
                    "completed_at": datetime.now(timezone.utc).replace(tzinfo=None).isoformat()
                }
            
            # Update workflow run
            workflow_run.status = status.lower()
            workflow_run.completed_at = datetime.now(timezone.utc).replace(tzinfo=None)
            if context_update:
                # Merge context updates
                workflow_run.context = {**workflow_run.context, **context_update}
            workflow_run.error_message = error_message or workflow_run.error_message
            
            # Calculate duration (ensure both are timezone-naive for subtraction)
            if workflow_run.started_at:
                # Normalize both to timezone-naive datetime
                completed_at_naive = workflow_run.completed_at.replace(tzinfo=None) if workflow_run.completed_at.tzinfo else workflow_run.completed_at
                started_at_naive = workflow_run.started_at.replace(tzinfo=None) if workflow_run.started_at.tzinfo else workflow_run.started_at
                duration = (completed_at_naive - started_at_naive).total_seconds()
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
                "status": workflow_run.status,
                "completed_at": workflow_run.completed_at.isoformat(),
                "duration_seconds": duration,
                "context": workflow_run.context,
                "error_message": workflow_run.error_message
            }
            
    except Exception as e:
        logger.error(f"[Persistence] Failed to complete workflow run: {str(e)}")
        return {
            "id": workflow_run_id,
            "status": status,
            "error": str(e),
            "completed_at": datetime.now(timezone.utc).replace(tzinfo=None).isoformat()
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
    from core_platform.db.async_session import AsyncSessionLocal
    from core_platform.entities.workflow.workflow_run import WorkflowRun
    from core_platform.entities.workflow.step_run import StepRun as WorkflowStep
    
    logger.info(f"[Persistence] Getting workflow run '{workflow_run_id}'")
    
    try:
        async with AsyncSessionLocal() as session:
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
            # Extract workflow_id and workflow_name from context (see TODO above about schema mismatch)
            ctx = workflow_run.context or {}
            return {
                "found": True,
                "id": str(workflow_run.id),
                "workflow_id": ctx.get("workflow_id", str(workflow_run.workflow_definition_id)),
                "workflow_name": ctx.get("workflow_name", "Unknown"),
                "status": workflow_run.status,
                "created_at": workflow_run.created_at.isoformat(),
                "started_at": workflow_run.started_at.isoformat() if workflow_run.started_at else None,
                "completed_at": workflow_run.completed_at.isoformat() if workflow_run.completed_at else None,
                "context": workflow_run.context,
                "error_message": workflow_run.error_message,
                "steps": [
                    {
                        "step_id": step.step_id,
                        "status": step.status,
                        "started_at": step.started_at.isoformat() if step.started_at else None,
                        "completed_at": step.completed_at.isoformat() if step.completed_at else None,
                        "result": step.result,
                        "error_message": step.error_message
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
    from core_platform.constants import RUN_STATUS_RUNNING
    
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
                stmt = stmt.where(WorkflowRun.workflow_definition_id == UUID(workflow_id))
            if status:
                stmt = stmt.where(WorkflowRun.status == status.lower())
            
            stmt = stmt.order_by(WorkflowRun.created_at.desc()).limit(limit)
            
            result = await session.execute(stmt)
            workflow_runs = result.scalars().all()
            
            logger.info(f"[Persistence] Found {len(workflow_runs)} workflow runs")
            
            return [
                {
                    "id": str(run.id),
                    "workflow_id": (run.context or {}).get("workflow_id", str(run.workflow_definition_id)),
                    "workflow_name": (run.context or {}).get("workflow_name", "Unknown"),
                    "status": run.status,
                    "created_at": run.created_at.isoformat(),
                    "completed_at": run.completed_at.isoformat() if run.completed_at else None,
                    "account_id": str(run.account_id) if run.account_id else None,
                    "user_id": str(run.started_by) if run.started_by else None
                }
                for run in workflow_runs
            ]
            
    except Exception as e:
        logger.error(f"[Persistence] Failed to list workflow runs: {str(e)}")
        return []