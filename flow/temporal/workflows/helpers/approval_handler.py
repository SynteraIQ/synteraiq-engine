"""
Approval Handler - Approval Decision Waiting & Processing

Handles waiting for approval decisions via Temporal signals and executing
post-approval business logic through activities.
"""

import asyncio
from typing import Dict, Any
from uuid import UUID
from datetime import timedelta
from temporalio import workflow

from flow.core.models import Step
from flow.temporal.models import ApprovalDecision


# Task queue for activities
ACTIVITY_TASK_QUEUE = "workflow-execution-queue"


async def wait_for_approval_decision(
    step: Step,
    workflow_run_id: UUID,
    approval_decisions: Dict[str, ApprovalDecision],
    workflow_state: Any,
    track_event_func,
    update_step_status_func
) -> None:
    """
    Wait for approval decision signal and handle post-approval logic.

    Args:
        step: Approval step configuration
        workflow_run_id: ID of the workflow run
        approval_decisions: Dictionary of approval decisions (step_id -> decision)
        workflow_state: Workflow state object
        track_event_func: Function to track events
        update_step_status_func: Function to update step status

    Raises:
        Exception: If approval is rejected or times out
    """
    timeout_hours = step.inputs.get("timeout_hours", 72)

    workflow.logger.info(f"Waiting for approval decision on step {step.id}")

    # Track that step is waiting for event
    await track_event_func(
        event_type="step_waiting_for_event",
        step_id=step.id,
        step_name=step.name,
        metadata={"wait_event": "approval_decision", "timeout_hours": timeout_hours}
    )

    # Update step status to waiting
    await update_step_status_func(
        step_id=step.id,
        status="waiting"
    )

    try:
        # Wait for signal without built-in timeout (use workflow timer instead)
        await workflow.wait_condition(
            lambda: step.id in approval_decisions
        )

        # Get decision
        decision = approval_decisions[step.id]

        # Store decision in outputs
        if step.id not in workflow_state.outputs:
            workflow_state.outputs[step.id] = {}
        workflow_state.outputs[step.id].update({
            "decision": decision.decision,
            "decided_by": str(decision.actor_id),
            "comment": decision.comment,
            "decided_at": decision.decided_at.isoformat() if hasattr(decision.decided_at, 'isoformat') else str(decision.decided_at)
        })

        workflow.logger.info(f"Approval decision received: {decision.decision}")

        # Execute business logic based on decision
        if decision.decision == "approved":
            workflow.logger.info(f"Executing post-approval business logic for step {step.id}")

            # Call activity to handle entity-specific approval logic
            await workflow.execute_activity(
                "handle_approval_decision_activity",
                args=[{
                    "entity_type": step.inputs.get("entity_type"),
                    "entity_id": step.inputs.get("entity_id"),
                    "decided_by": str(decision.actor_id),
                    "decision": "approved",
                    "comment": decision.comment,
                    "action": step.inputs.get("action", "approval"),
                    "step_id": step.id,
                    "business_role_code": step.inputs.get("business_role_code")
                }],
                task_queue=ACTIVITY_TASK_QUEUE,
                start_to_close_timeout=timedelta(seconds=60)
            )

            workflow.logger.info(f"✅ Post-approval business logic completed for step {step.id}")

        elif decision.decision == "rejected":
            workflow.logger.info(f"Executing rejection business logic for step {step.id}")

            # Call activity to handle entity-specific rejection logic
            await workflow.execute_activity(
                "handle_rejection_decision_activity",
                args=[{
                    "entity_type": step.inputs.get("entity_type"),
                    "entity_id": step.inputs.get("entity_id"),
                    "decided_by": str(decision.actor_id),
                    "decision": "rejected",
                    "reason": decision.comment or "No reason provided",
                    "step_id": step.id,
                    "business_role_code": step.inputs.get("business_role_code")
                }],
                task_queue=ACTIVITY_TASK_QUEUE,
                start_to_close_timeout=timedelta(seconds=60)
            )

            workflow.logger.info(f"✅ Rejection business logic completed for step {step.id}")

        # Send notification to submitter
        await workflow.execute_activity(
            "send_approval_decision_notification_activity",
            args=[{
                "agent_type": step.agent_type,
                "decision": decision.decision,
                "decided_by": str(decision.actor_id),
                "comment": decision.comment,
                "context": workflow_state.context
            }],
            task_queue=ACTIVITY_TASK_QUEUE,
            start_to_close_timeout=timedelta(seconds=30)
        )

        # If rejected, fail the step
        if decision.decision == "rejected":
            raise Exception(f"Approval rejected: {decision.comment}")

    except asyncio.TimeoutError:
        workflow.logger.warning(f"Approval timed out for step {step.id}")

        # Send timeout notification
        await workflow.execute_activity(
            "send_approval_timeout_notification_activity",
            args=[{
                "agent_type": step.agent_type,
                "context": workflow_state.context
            }],
            task_queue=ACTIVITY_TASK_QUEUE,
            start_to_close_timeout=timedelta(seconds=30)
        )

        raise
