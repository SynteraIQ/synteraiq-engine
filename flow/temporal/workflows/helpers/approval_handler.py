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
) -> str:
    """
    Wait for approval decision signal and handle post-approval logic.

    Args:
        step: Approval step configuration
        workflow_run_id: ID of the workflow run
        approval_decisions: Dictionary of approval decisions (step_id -> decision)
        workflow_state: Workflow state object
        track_event_func: Function to track events
        update_step_status_func: Function to update step status

    Returns:
        Decision: "approved", "rejected", or "release"

    Raises:
        Exception: If approval times out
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
        # Loop until we get a final decision (approved/rejected)
        # This handles the hold -> release -> wait again flow
        while True:
            # Wait for signal without built-in timeout (use workflow timer instead)
            await workflow.wait_condition(
                lambda: step.id in approval_decisions
            )

            # Get decision
            decision = approval_decisions[step.id]

            workflow.logger.info(f"🔍 [APPROVAL-HANDLER] Decision received for step {step.id}: decision='{decision.decision}', actor={decision.actor_id}")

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

                # Update step status to "on_hold" so UI can show Release button
                await update_step_status_func(
                    step_id=step.id,
                    status="on_hold"
                )

                # Update entity status to "on_hold"
                await workflow.execute_activity(
                    "update_entity_status_activity",
                    args=[{
                        "entity_type": workflow_state.context.get("entity_type"),
                        "entity_id": str(workflow_state.context.get("entity_id")),
                        "final_status": "on_hold",
                        "decided_by": str(decision.actor_id),
                        "comment": decision.comment
                    }],
                    task_queue=ACTIVITY_TASK_QUEUE,
                    start_to_close_timeout=timedelta(seconds=30)
                )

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

                    # Update step status to "running" - step is now actively being processed again
                    await update_step_status_func(
                        step_id=step.id,
                        status="running"
                    )

                    # Update entity status back to "pending_approval"
                    await workflow.execute_activity(
                        "update_entity_status_activity",
                        args=[{
                            "entity_type": workflow_state.context.get("entity_type"),
                            "entity_id": str(workflow_state.context.get("entity_id")),
                            "final_status": "pending_approval",
                            "decided_by": str(new_decision.actor_id),
                            "comment": new_decision.comment
                        }],
                        task_queue=ACTIVITY_TASK_QUEUE,
                        start_to_close_timeout=timedelta(seconds=30)
                    )

                    # Clear the release decision so wait_condition doesn't retrigger
                    del approval_decisions[step.id]

                    # After release, continue loop to wait for final approval/rejection
                    workflow.logger.info(f"▶️  Step released - continuing to wait for final decision")
                    continue  # Loop back to wait for approval/rejection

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

            # Exit loop when we have a final decision (approved/rejected)
            if decision.decision in ["approved", "rejected"]:
                break

        # Execute business logic based on decision (either original or post-hold)
        workflow.logger.info(f"🔍 [APPROVAL-HANDLER] Processing decision: '{decision.decision}' for step {step.id}")

        if decision.decision == "approved":
            workflow.logger.info(f"✅ [APPROVAL-HANDLER] Executing post-approval business logic for step {step.id}")

            # Call activity to handle entity-specific approval logic
            await workflow.execute_activity(
                "handle_approval_decision_activity",
                args=[{
                    "entity_type": workflow_state.context.get("entity_type"),
                    "entity_id": workflow_state.context.get("entity_id"),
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
            workflow.logger.info(f"❌ [APPROVAL-HANDLER] Executing rejection business logic for step {step.id}")

            # Call activity to handle entity-specific rejection logic
            await workflow.execute_activity(
                "handle_rejection_decision_activity",
                args=[{
                    "entity_type": workflow_state.context.get("entity_type"),
                    "entity_id": workflow_state.context.get("entity_id"),
                    "decided_by": str(decision.actor_id),
                    "decision": "rejected",
                    "reason": decision.comment or "No reason provided",
                    "step_id": step.id,
                    "business_role_code": step.inputs.get("business_role_code")
                }],
                task_queue=ACTIVITY_TASK_QUEUE,
                start_to_close_timeout=timedelta(seconds=60)
            )

            workflow.logger.info(f"❌ [APPROVAL-HANDLER] Rejection business logic completed for step {step.id}")

            # Update step status to rejected
            await update_step_status_func(
                step_id=step.id,
                status="rejected",
                completed_at=decision.decided_at
            )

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

        # Return the decision (caller will check and handle rejection)
        # No exception - rejection is a business decision, not an error
        workflow.logger.info(f"🔍 [APPROVAL-HANDLER] Returning decision: '{decision.decision}' for step {step.id}")
        return decision.decision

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
