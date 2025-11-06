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


class ApprovalRejectedException(Exception):
    """Custom exception for approval rejections (not a failure, but a business decision)"""
    def __init__(self, step_id: str, comment: str, decided_by: str):
        self.step_id = step_id
        self.comment = comment
        self.decided_by = decided_by
        super().__init__(f"Approval rejected for step {step_id}: {comment}")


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

        # Handle hold first - it may change the decision
        if decision.decision == "hold":
            workflow.logger.info(f"⏸️  Putting step {step.id} on hold")
            # Store hold info in outputs
            workflow_state.outputs[step.id].update({
                "held_by": str(decision.actor_id),
                "held_at": decision.decided_at.isoformat() if hasattr(decision.decided_at, 'isoformat') else str(decision.decided_at),
                "hold_reason": decision.comment
            })

            # Wait for release or final decision (approve/reject)
            workflow.logger.info(f"⏸️  Step on hold - waiting for release or final decision")
            await workflow.wait_condition(
                lambda: step.id in approval_decisions and approval_decisions[step.id].decision in ["approved", "rejected", "release"]
            )

            # Get the next decision
            new_decision = approval_decisions[step.id]
            workflow.logger.info(f"Received decision after hold: {new_decision.decision}")

            if new_decision.decision == "release":
                workflow.logger.info(f"▶️  Step released from hold")
                # Update outputs with release info
                workflow_state.outputs[step.id].update({
                    "released_by": str(new_decision.actor_id),
                    "released_at": new_decision.decided_at.isoformat() if hasattr(new_decision.decided_at, 'isoformat') else str(new_decision.decided_at),
                    "release_comment": new_decision.comment
                })
                # After release, workflow continues waiting for approval (return without completing step)
                return

            # If approved/rejected directly (without release), use that decision
            workflow.logger.info(f"Processing {new_decision.decision} decision after hold")
            decision = new_decision
            # Update stored decision in outputs
            workflow_state.outputs[step.id].update({
                "decision": decision.decision,
                "decided_by": str(decision.actor_id),
                "comment": decision.comment,
                "decided_at": decision.decided_at.isoformat() if hasattr(decision.decided_at, 'isoformat') else str(decision.decided_at)
            })

        # Execute business logic based on decision (either original or post-hold)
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

        # If rejected, raise custom exception so workflow can handle it properly
        if decision.decision == "rejected":
            raise ApprovalRejectedException(
                step_id=step.id,
                comment=decision.comment or "No reason provided",
                decided_by=str(decision.actor_id)
            )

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
