"""
Event Tracker - Workflow Event Tracking & State Management

Handles workflow event tracking and step status updates through Temporal activities.
Provides fault-tolerant event logging with automatic retries.
"""

from typing import Dict, Any, Optional
from uuid import UUID
from datetime import datetime, timedelta
from temporalio import workflow
from temporalio.common import RetryPolicy

from flow.temporal.config import ACTIVITY_TASK_QUEUE


async def track_workflow_event(
    workflow_run_id: UUID,
    event_type: str,
    step_id: Optional[str] = None,
    step_name: Optional[str] = None,
    actor_id: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None
) -> None:
    """
    Track a workflow event through Temporal activity.

    Args:
        workflow_run_id: ID of the workflow run
        event_type: Type of event (e.g., "step_started", "approval_requested")
        step_id: Optional step ID
        step_name: Optional step name
        actor_id: Optional actor who triggered the event
        metadata: Optional additional event metadata
    """
    try:
        await workflow.execute_activity(
            "track_workflow_event_activity",
            args=[{
                "workflow_run_id": str(workflow_run_id),
                "event_type": event_type,
                "step_id": step_id,
                "step_name": step_name,
                "actor_id": actor_id,
                "actor_type": "system",
                "metadata": metadata or {}
            }],
            task_queue=ACTIVITY_TASK_QUEUE,
            start_to_close_timeout=timedelta(seconds=30),
            retry_policy=RetryPolicy(
                maximum_attempts=3,
                initial_interval=timedelta(seconds=1)
            )
        )
    except Exception as e:
        workflow.logger.error(
            f"Failed to track event",
            extra={"event_type": event_type, "error": str(e)}
        )


async def update_step_status(
    workflow_run_id: UUID,
    step_id: str,
    status: str,
    started_at: Optional[datetime] = None,
    completed_at: Optional[datetime] = None,
    result: Optional[Dict[str, Any]] = None,
    error_message: Optional[str] = None,
) -> None:
    """
    Update step status through Temporal activity.

    Post-commit notifications are inferred in the engine from ``status`` and ``result``
    (e.g. ``decided_by`` for submitter emails; ``waiting`` triggers approver pending flow).

    Args:
        workflow_run_id: ID of the workflow run
        step_id: Step identifier
        status: New status (e.g., "running", "completed", "failed")
        started_at: Optional start timestamp
        completed_at: Optional completion timestamp
        result: Optional step execution result
        error_message: Optional error message if failed
    """
    try:
        data: Dict[str, Any] = {
            "workflow_run_id": str(workflow_run_id),
            "step_id": step_id,
            "status": status
        }

        if started_at:
            data["started_at"] = started_at.isoformat()
        if completed_at:
            data["completed_at"] = completed_at.isoformat()
        if result:
            data["result"] = result
        if error_message:
            data["error_message"] = error_message

        await workflow.execute_activity(
            "update_step_status_activity",
            args=[data],
            task_queue=ACTIVITY_TASK_QUEUE,
            start_to_close_timeout=timedelta(seconds=30),
            retry_policy=RetryPolicy(
                maximum_attempts=3,
                initial_interval=timedelta(seconds=1)
            )
        )
    except Exception as e:
        workflow.logger.error(
            f"Failed to update step status",
            extra={"step_id": step_id, "status": status, "error": str(e)}
        )
        # Re-raise for critical transitions so the workflow fails loudly
        # instead of silently leaving steps stuck at 'pending'.
        _critical = {"waiting", "approved", "rejected", "on_hold"}
        if status in _critical:
            raise
