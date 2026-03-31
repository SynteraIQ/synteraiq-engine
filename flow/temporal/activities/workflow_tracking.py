"""
Workflow Tracking Activities

Generic activities for tracking workflow events and updating step status.
These activities provide a unified interface for persisting workflow state changes
to the database.
"""
from temporalio import activity
from typing import Dict, Any
from datetime import datetime
from uuid import UUID
import asyncio

from core_platform.utils.logging import get_logger

logger = get_logger(__name__)

# StepRun statuses that may trigger engine notifications after commit
_STEP_NOTIFY_STATUSES = frozenset({"waiting", "on_hold", "approved", "rejected"})


def _activity_correlation_ids() -> Dict[str, str]:
    try:
        info = activity.info()
        return {
            "temporal_workflow_id": info.workflow_id,
            "temporal_run_id": info.run_id,
            "temporal_activity_id": str(info.activity_id),
        }
    except Exception:
        return {}


@activity.defn
async def track_workflow_event_activity(data: Dict[str, Any]) -> None:
    """
    Generic activity to track any workflow event.
    
    Creates a WorkflowTrackingEvent record in the database for audit trail
    and observability. This activity handles all event types using a single
    generic interface.
    
    Args:
        data: Event data dictionary containing:
            - workflow_run_id (UUID): The workflow run this event belongs to
            - event_type (str): Type of event (e.g., "workflow_started", "step_completed")
            - step_id (str, optional): Step identifier if event is step-related
            - step_name (str, optional): Step name for readability
            - actor_id (UUID, optional): User who triggered the event
            - actor_type (str, optional): Type of actor (user, system, integration)
            - previous_state (dict, optional): State before the event
            - new_state (dict, optional): State after the event
            - metadata (dict, optional): Additional event-specific data
    """
    from core_platform.db.async_session import get_async_session
    from core_platform.entities.workflow.workflow_tracking_event import WorkflowTrackingEvent
    from core_platform.entities.workflow.workflow_run import WorkflowRun
    from sqlalchemy import select
    
    workflow_run_id = UUID(data["workflow_run_id"])
    
    async for session in get_async_session():
        # Get account_id and workspace_id from workflow_run
        stmt = select(WorkflowRun).where(WorkflowRun.id == workflow_run_id)
        result = await session.execute(stmt)
        workflow_run = result.scalar_one_or_none()
        
        if not workflow_run:
            # Wait a bit and retry once (for transaction commit propagation)
            logger.warning(
                f"WorkflowRun {workflow_run_id} not found for tracking event, waiting for transaction commit..."
            )
            await asyncio.sleep(0.5)  # Wait 500ms for transaction to commit
            
            # Refresh session and retry
            await session.rollback()  # Clear any cached state
            result = await session.execute(stmt)
            workflow_run = result.scalar_one_or_none()
            
            if not workflow_run:
                logger.error(
                    f"WorkflowRun {workflow_run_id} not found after retry, skipping event tracking",
                    exc_info=False,
                )
                return
        
        event = WorkflowTrackingEvent(
            workflow_run_id=workflow_run_id,
            event_type=data["event_type"],
            timestamp=datetime.utcnow(),
            step_id=data.get("step_id"),
            step_name=data.get("step_name"),
            actor_id=UUID(data["actor_id"]) if data.get("actor_id") else None,
            actor_type=data.get("actor_type", "system"),
            previous_state=data.get("previous_state"),
            new_state=data.get("new_state"),
            event_metadata=data.get("metadata", {}),
            account_id=workflow_run.account_id,
            workspace_id=workflow_run.workspace_id
        )
        session.add(event)
        await session.commit()
        
        logger.info(
            f"Tracked event: {data['event_type']} for workflow {data['workflow_run_id']}",
            extra={
                "workflow_run_id": data["workflow_run_id"],
                "event_type": data["event_type"],
                "step_id": data.get("step_id")
            }
        )


@activity.defn
async def update_step_status_activity(data: Dict[str, Any]) -> None:
    """
    Update StepRun status and timestamps.
    
    Updates the status, timestamps, results, and error information for a step run.
    This provides real-time status updates for UI queries and workflow monitoring.
    
    Args:
        data: Step status update data containing:
            - workflow_run_id (UUID): The workflow run ID
            - step_id (str): The step identifier
            - status (str): New status (running, completed, failed, waiting, etc.)
            - started_at (datetime, optional): When the step started executing
            - completed_at (datetime, optional): When the step completed
            - result (dict, optional): Step execution result data
            - error_message (str, optional): Error message if step failed
            - result (dict, optional): May include decided_by / comment for submitter emails (engine)
    """
    from core_platform.db.async_session import get_async_session
    from core_platform.entities.workflow.step_run import StepRun
    from sqlalchemy import select
    
    async for session in get_async_session():
        # Find the step run
        stmt = select(StepRun).where(
            StepRun.workflow_run_id == UUID(data["workflow_run_id"]),
            StepRun.step_definition_id == data["step_id"]  # data["step_id"] contains definition ID from Temporal
        )
        result = await session.execute(stmt)
        step_run = result.scalar_one_or_none()
        
        if not step_run:
            logger.warning(
                f"StepRun not found for step {data['step_id']}",
                extra={
                    "workflow_run_id": data["workflow_run_id"],
                    "step_id": data["step_id"]
                }
            )
            return
        
        # Update status
        old_status = step_run.status
        logger.info(
            f"🔍 [UPDATE-STEP-STATUS] BEFORE updating step status | "
            f"workflow_run_id={data['workflow_run_id']}, step_id={data['step_id']}, "
            f"old_status={old_status}, new_status={data['status']}"
        )

        step_run.status = data["status"]

        # Update timestamps
        if data.get("started_at"):
            if isinstance(data["started_at"], str):
                step_run.started_at = datetime.fromisoformat(data["started_at"])  # type: ignore[assignment]
            else:
                step_run.started_at = data["started_at"]  # type: ignore[assignment]

        if data.get("completed_at"):
            if isinstance(data["completed_at"], str):
                step_run.completed_at = datetime.fromisoformat(data["completed_at"])  # type: ignore[assignment]
            else:
                step_run.completed_at = data["completed_at"]  # type: ignore[assignment]

        # Update result/error
        if data.get("result"):
            step_run.result = data["result"]
        if data.get("error_message"):
            step_run.error_message = data["error_message"]

        await session.commit()

        logger.info(
            f"🔍 [UPDATE-STEP-STATUS] AFTER commit - step status updated | "
            f"workflow_run_id={data['workflow_run_id']}, step_id={data['step_id']}, "
            f"status={data['status']}, completed_at={data.get('completed_at')}"
        )

        # Engine-owned notifications (only statuses that may trigger mail).
        # Skip when the status hasn't actually changed to avoid duplicate dispatches
        # (the workflow calls _update_step_status twice for approval steps).
        st = str(data["status"])
        if st in _STEP_NOTIFY_STATUSES and old_status != st:
            step_result = data.get("result") if isinstance(data.get("result"), dict) else None
            from core_platform.db.async_session import get_async_session_context
            from core_platform.services.workflow.step_run_notifications import (
                dispatch_notifications_for_step_transition,
            )

            tid = _activity_correlation_ids()
            logger.info(
                f"[UPDATE-STEP-STATUS] invoking step_run_notifications workflow_run_id={data['workflow_run_id']} "
                f"step_id={data['step_id']} status={st} has_result={step_result is not None}",
                extra={
                    "component": "step_status_activity",
                    "workflow_run_id": str(data["workflow_run_id"]),
                    "step_id": data["step_id"],
                    "status": st,
                },
            )
            try:
                async with get_async_session_context() as notify_session:
                    await dispatch_notifications_for_step_transition(
                        notify_session,
                        workflow_run_id=UUID(data["workflow_run_id"]),
                        step_id=data["step_id"],
                        new_status=st,
                        step_result=step_result,
                        log_extra=tid or None,
                    )
            except Exception as notify_err:
                logger.warning(
                    f"update_step_status post-commit notifications failed (non-critical): {notify_err}",
                    extra={
                        "component": "step_status_activity",
                        "workflow_run_id": str(data["workflow_run_id"]),
                        "step_id": data["step_id"],
                    },
                    exc_info=True,
                )


@activity.defn
async def initialize_step_runs_activity(data: Dict[str, Any]) -> None:
    """
    Create StepRun records for all steps in workflow.

    Initializes the database records for all steps in a workflow definition.
    This is called at workflow start to pre-create step run records with
    "pending" status, which are then updated as the workflow progresses.

    This activity is idempotent - it will skip creating step runs that already exist.

    Args:
        data: Initialization data containing:
            - workflow_run_id (UUID): The workflow run ID
            - steps (list): Flat list of step dicts with id, name, type, sequence, inputs
            - account_id (UUID): Account ID for tenant scoping
            - workspace_id (UUID): Workspace ID for workspace scoping
    """
    from core_platform.db.async_session import get_async_session
    from core_platform.entities.workflow.step_run import StepRun
    from core_platform.entities.workflow.workflow_run import WorkflowRun
    from sqlalchemy import select
    
    async for session in get_async_session():
        steps = data["steps"]
        workflow_run_id = UUID(data["workflow_run_id"])
        account_id = UUID(data.get("account_id")) if data.get("account_id") else None
        workspace_id = UUID(data.get("workspace_id")) if data.get("workspace_id") else None

        # CRITICAL: Verify workflow_run exists before creating step_runs
        # This handles transaction isolation issues where the workflow_run
        # was just committed in a different session
        workflow_run_query = select(WorkflowRun.id).where(WorkflowRun.id == workflow_run_id)
        workflow_run_result = await session.execute(workflow_run_query)
        workflow_run_exists = workflow_run_result.scalar_one_or_none()

        if not workflow_run_exists:
            # Wait a bit and retry once (for transaction commit propagation)
            logger.warning(
                f"Workflow run {workflow_run_id} not found, waiting for transaction commit..."
            )
            await asyncio.sleep(0.5)  # Wait 500ms for transaction to commit

            # Refresh session and retry
            await session.rollback()  # Clear any cached state
            workflow_run_result = await session.execute(workflow_run_query)
            workflow_run_exists = workflow_run_result.scalar_one_or_none()

            if not workflow_run_exists:
                error_msg = (
                    f"WorkflowRun {workflow_run_id} not found in database. "
                    f"The workflow_run must be created and committed before starting the Temporal workflow."
                )
                logger.error(error_msg, exc_info=False)
                raise ValueError(error_msg)

        logger.info(f"Verified workflow_run {workflow_run_id} exists")

        # Check if step runs already exist for this workflow
        existing_query = select(StepRun.step_definition_id).where(
            StepRun.workflow_run_id == workflow_run_id
        )
        result = await session.execute(existing_query)
        existing_step_ids = {row[0] for row in result.fetchall()}

        step_count = 0
        skipped_count = 0

        # Create step runs for all steps that don't already exist
        for step in steps:
            step_id = step["id"]

            # Skip approval_chain steps - they expand at runtime
            if step.get("type") == "approval_chain":
                logger.info(
                    f"Skipping approval_chain step {step_id} - will expand at runtime",
                    extra={
                        "workflow_run_id": str(workflow_run_id),
                        "step_id": step_id
                    }
                )
                continue

            # Skip if already exists
            if step_id in existing_step_ids:
                skipped_count += 1
                logger.debug(
                    f"Step run already exists for step {step_id}, skipping",
                    extra={
                        "workflow_run_id": str(workflow_run_id),
                        "step_id": step_id
                    }
                )
                continue

            step_run = StepRun(
                workflow_run_id=workflow_run_id,
                step_definition_id=step_id,
                step_name=step["name"],
                step_type=step.get("type", "action"),
                status="pending",
                sequence=step.get("sequence", 0),
                context=step.get("inputs", {}),
                account_id=account_id,
                workspace_id=workspace_id
            )
            session.add(step_run)
            step_count += 1
        
        if step_count > 0:
            await session.commit()
        
        logger.info(
            f"Initialized {step_count} step runs for workflow {workflow_run_id} (skipped {skipped_count} existing)",
            extra={
                "workflow_run_id": str(workflow_run_id),
                "step_count": step_count,
                "skipped_count": skipped_count
            }
        )

