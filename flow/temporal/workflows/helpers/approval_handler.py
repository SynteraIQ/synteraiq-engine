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
from flow.temporal.config import ACTIVITY_TASK_QUEUE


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
    # Runtime auto-approval: same person as requesting HOD (cross-util donor step)
    metadata = getattr(step, "metadata", None) or {}
    requesting_hod_user_id = metadata.get("requesting_hod_user_id")
    donor_hod_user_id = metadata.get("donor_hod_user_id")
    if requesting_hod_user_id and donor_hod_user_id:
        if str(requesting_hod_user_id) == str(donor_hod_user_id):
            workflow.logger.info(
                f"✅ [APPROVAL-HANDLER] Auto-approving step {step.id}: "
                f"Donor HOD same as requesting HOD (user_id={donor_hod_user_id})",
                extra={"step_id": step.id, "workflow_run_id": str(workflow_run_id)},
            )
            current_time = workflow.now()
            decided_at = current_time.replace(tzinfo=None) if getattr(current_time, "tzinfo", None) else current_time
            actor_uuid = UUID(str(donor_hod_user_id))
            decision = ApprovalDecision(
                step_id=step.id,
                decision="approved",
                actor_id=actor_uuid,
                comment="Auto-approved: Same person as requesting HOD",
                decided_at=decided_at,
            )
            approval_decisions[step.id] = decision
            await update_step_status_func(
                step_id=step.id,
                status="approved",
                completed_at=decided_at,
            )
            return "approved"

    timeout_hours = step.inputs.get("timeout_hours", 72)

    workflow.logger.info(
        f"🔍 [APPROVAL-HANDLER] Starting approval decision wait | "
        f"step_id={step.id}, step_name={step.name}, timeout_hours={timeout_hours}",
        extra={
            "step_id": step.id,
            "step_name": step.name,
            "workflow_run_id": str(workflow_run_id),
            "timeout_hours": timeout_hours,
        }
    )

    # Track that step is waiting for event
    try:
        await track_event_func(
            event_type="step_waiting_for_event",
            step_id=step.id,
            step_name=step.name,
            metadata={"wait_event": "approval_decision", "timeout_hours": timeout_hours}
        )
    except Exception as e:
        workflow.logger.warning(
            f"⚠️ [APPROVAL-HANDLER] Failed to track waiting event (non-critical) | "
            f"step_id={step.id}, error={str(e)}",
            extra={
                "step_id": step.id,
                "workflow_run_id": str(workflow_run_id),
                "error": str(e),
            }
        )
        # Don't fail the workflow for tracking errors

    # Update step status to waiting
    try:
        await update_step_status_func(
            step_id=step.id,
            status="waiting"
        )
        workflow.logger.info(
            f"✅ [APPROVAL-HANDLER] Step status updated to 'waiting' | step_id={step.id}",
            extra={
                "step_id": step.id,
                "workflow_run_id": str(workflow_run_id),
                "status": "waiting",
            }
        )
    except Exception as e:
        workflow.logger.error(
            f"❌ [APPROVAL-HANDLER] FAILED to update step status to 'waiting' at start | "
            f"step_id={step.id}, error={str(e)}",
            extra={
                "step_id": step.id,
                "step_name": step.name,
                "workflow_run_id": str(workflow_run_id),
                "intended_status": "waiting",
                "error": str(e),
                "error_type": type(e).__name__,
            },
            exc_info=True
        )
        raise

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

            # Store project selections if provided (for cross-util HOD allocations)
            if decision.project_selections:
                workflow_state.outputs[step.id]["project_selections"] = decision.project_selections
                workflow.logger.info(f"💰 Project selections received: {len(decision.project_selections)} projects")

            # Store approved_amount when provided. Only the final approval step's value is used at
            # workflow completion (see record_workflow_completed in workflow_persistence.py).
            if decision.approved_amount is not None:
                workflow_state.outputs[step.id]["approved_amount"] = decision.approved_amount
                workflow.logger.info(f"💰 Approved amount override: {decision.approved_amount}")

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

                # Update step status to "on_hold" so UI can show Release button (persist hold_reason for timeline)
                try:
                    await update_step_status_func(
                        step_id=step.id,
                        status="on_hold",
                        result={"hold_reason": decision.comment or ""}
                    )
                    workflow.logger.info(
                        f"✅ [APPROVAL-HANDLER] Step status updated to 'on_hold' | step_id={step.id}",
                        extra={
                            "step_id": step.id,
                            "workflow_run_id": str(workflow_run_id),
                            "status": "on_hold",
                        }
                    )
                except Exception as e:
                    workflow.logger.error(
                        f"❌ [APPROVAL-HANDLER] FAILED to update step status to 'on_hold' | "
                        f"step_id={step.id}, error={str(e)}",
                        extra={
                            "step_id": step.id,
                            "workflow_run_id": str(workflow_run_id),
                            "intended_status": "on_hold",
                            "error": str(e),
                            "error_type": type(e).__name__,
                        },
                        exc_info=True
                    )
                    raise

                # Update entity status (proposal) to on_hold via lifecycle handler
                await workflow.execute_activity(
                    "record_workflow_held",
                    args=[{
                        "workflow_run_id": str(workflow_run_id),
                        "step_id": step.id,
                        "reason": decision.comment
                    }],
                    task_queue=ACTIVITY_TASK_QUEUE,
                    start_to_close_timeout=timedelta(seconds=30)
                )

                # Notify submitter (email + in-app) — non-fatal on failure
                try:
                    _hold_ctx = {**workflow_state.context, "step_id": step.id}
                    await workflow.execute_activity(
                        "send_approval_decision_notification_activity",
                        args=[{
                            "agent_type": step.agent_type or "",
                            "decision": "hold",
                            "decided_by": str(decision.actor_id),
                            "comment": decision.comment or "",
                            "context": _hold_ctx,
                        }],
                        task_queue=ACTIVITY_TASK_QUEUE,
                        start_to_close_timeout=timedelta(seconds=30),
                    )
                except Exception as notify_e:
                    workflow.logger.warning(
                        f"⚠️ [APPROVAL-HANDLER] Hold notification failed (non-critical) | "
                        f"step_id={step.id}, error={notify_e}",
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
                    workflow.logger.info(
                        f"▶️ [RELEASE] Step released from hold | "
                        f"step_id={step.id} | step_name={step.name}"
                    )
                    # Update outputs with release info
                    workflow_state.outputs[step.id].update({
                        "released_by": str(new_decision.actor_id),
                        "released_at": new_decision.decided_at.isoformat() if hasattr(new_decision.decided_at, 'isoformat') else str(new_decision.decided_at),
                        "release_comment": new_decision.comment
                    })

                    # Update step status back to "waiting" so UI reflects resume state
                    workflow.logger.info(
                        f"📝 [RELEASE] Updating step status to 'waiting' | "
                        f"step_id={step.id}",
                        extra={
                            "step_id": step.id,
                            "workflow_run_id": str(workflow_run_id),
                        }
                    )
                    try:
                        await update_step_status_func(
                            step_id=step.id,
                            status="waiting"
                        )
                        workflow.logger.info(
                            f"✅ [RELEASE] Step status updated to 'waiting' | "
                            f"step_id={step.id}",
                            extra={
                                "step_id": step.id,
                                "workflow_run_id": str(workflow_run_id),
                                "status": "waiting",
                            }
                        )
                    except Exception as e:
                        workflow.logger.error(
                            f"❌ [APPROVAL-HANDLER] FAILED to update step status to 'waiting' after release | "
                            f"step_id={step.id}, error={str(e)}",
                            extra={
                                "step_id": step.id,
                                "workflow_run_id": str(workflow_run_id),
                                "intended_status": "waiting",
                                "error": str(e),
                                "error_type": type(e).__name__,
                            },
                            exc_info=True
                        )
                        raise

                    # Update entity status (proposal) back to pending_approval via lifecycle handler
                    workflow.logger.info(
                        f"🔄 [RELEASE] Calling record_workflow_released activity | "
                        f"workflow_run_id={workflow_run_id} | step_id={step.id}"
                    )
                    result = await workflow.execute_activity(
                        "record_workflow_released",
                        args=[{
                            "workflow_run_id": str(workflow_run_id),
                            "step_id": step.id
                        }],
                        task_queue=ACTIVITY_TASK_QUEUE,
                        start_to_close_timeout=timedelta(seconds=30)
                    )
                    workflow.logger.info(
                        f"✅ [RELEASE] record_workflow_released completed | "
                        f"result={result}"
                    )

                    # Notify submitter that proposal is back in approval queue
                    try:
                        _rel_ctx = {**workflow_state.context, "step_id": step.id}
                        await workflow.execute_activity(
                            "send_approval_decision_notification_activity",
                            args=[{
                                "agent_type": step.agent_type or "",
                                "decision": "release",
                                "decided_by": str(new_decision.actor_id),
                                "comment": new_decision.comment or "",
                                "context": _rel_ctx,
                            }],
                            task_queue=ACTIVITY_TASK_QUEUE,
                            start_to_close_timeout=timedelta(seconds=30),
                        )
                    except Exception as notify_e:
                        workflow.logger.warning(
                            f"⚠️ [APPROVAL-HANDLER] Release notification failed (non-critical) | "
                            f"step_id={step.id}, error={notify_e}",
                        )

                    # Clear the release decision so wait_condition doesn't retrigger
                    del approval_decisions[step.id]

                    # After release, continue loop to wait for final approval/rejection
                    workflow.logger.info(f"▶️ [RELEASE] Step released - continuing to wait for final decision")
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
                if decision.approved_amount is not None:
                    workflow_state.outputs[step.id]["approved_amount"] = decision.approved_amount

            # Exit loop when we have a final decision (approved/rejected)
            if decision.decision in ["approved", "rejected"]:
                break

        # Execute business logic based on decision (either original or post-hold)
        workflow.logger.info(f"🔍 [APPROVAL-HANDLER] Processing decision: '{decision.decision}' for step {step.id}")

        if decision.decision == "approved":
            workflow.logger.info(f"✅ [APPROVAL-HANDLER] Approval received for step {step.id}")

            # Save HOD project selections for cross-util flow
            # ALWAYS call activity if this is a cross-util flow (even if HOD cleared all selections)
            # This ensures workflow context is updated for SPG condition evaluation
            is_cross_util_flow = workflow_state.context.get("cross_util_request_id") is not None
            project_selections = decision.project_selections or []

            if is_cross_util_flow:
                workflow.logger.info(
                    f"💰 Processing HOD allocations (cross-util flow) | "
                    f"step={step.id} | "
                    f"projects={len(project_selections)} | "
                    f"total_amount={sum(s.get('amount', 0) for s in project_selections) if project_selections else 0}"
                )

                try:
                    # Call activity to save allocations and calculate shortfall
                    # Activity handles empty selections (sets shortfall = full requested amount)
                    allocation_result = await workflow.execute_activity(
                        "save_cross_util_allocations",
                        args=[{
                            "step_id": step.id,
                            "workflow_run_id": str(workflow_run_id),
                            "project_selections": project_selections,  # Can be empty list
                            "allocated_by": str(decision.actor_id),
                            "context": workflow_state.context
                        }],
                        task_queue=ACTIVITY_TASK_QUEUE,
                        start_to_close_timeout=timedelta(seconds=60)
                    )

                    # Update workflow context with shortfall info for condition evaluation
                    # Using generic names - not tied to specific step type (HOD/SPG/etc)
                    if allocation_result:
                        workflow_state.context["remaining_shortfall"] = allocation_result.get("remaining_shortfall", 0)
                        workflow_state.context["total_allocated"] = allocation_result.get("total_allocated", 0)
                        if allocation_result.get("remaining_shortfall_display") is not None:
                            workflow_state.context["remaining_shortfall_display"] = allocation_result["remaining_shortfall_display"]
                        if allocation_result.get("total_allocated_display") is not None:
                            workflow_state.context["total_allocated_display"] = allocation_result["total_allocated_display"]
                        if allocation_result.get("currency_unit"):
                            workflow_state.context["cross_util_currency_unit"] = allocation_result["currency_unit"]

                        workflow.logger.info(
                            f"📊 HOD Allocation Summary | "
                            f"allocated={allocation_result.get('total_allocated', 0)} | "
                            f"remaining_shortfall={allocation_result.get('remaining_shortfall', 0)}"
                        )
                except Exception as e:
                    workflow.logger.error(
                        f"❌ Failed to save cross-util allocations for approval step {step.id}",
                        extra={
                            "step_id": step.id,
                            "step_name": step.name,
                            "workflow_run_id": str(workflow_run_id),
                            "error": str(e),
                            "error_type": type(e).__name__,
                            "project_selections_count": len(project_selections) if project_selections else 0,
                        },
                        exc_info=True
                    )
                    # For empty selections, still set context defaults so condition evaluation works
                    if not project_selections:
                        requested = workflow_state.context.get("cross_util_requested_amount", 0)
                        workflow_state.context["remaining_shortfall"] = requested
                        workflow_state.context["total_allocated"] = 0
                        workflow.logger.warning(
                            f"⚠️ Setting default shortfall context after error | "
                            f"remaining_shortfall={requested}",
                            extra={
                                "step_id": step.id,
                                "workflow_run_id": str(workflow_run_id),
                            }
                        )

            # Update step status to approved in database
            workflow.logger.info(
                f"🔍 [APPROVAL-HANDLER] BEFORE step status update | "
                f"step_id={step.id}, status='approved', decided_at={decision.decided_at}",
                extra={
                    "step_id": step.id,
                    "step_name": step.name,
                    "workflow_run_id": str(workflow_run_id),
                    "status": "approved",
                    "decided_at": decision.decided_at.isoformat() if hasattr(decision.decided_at, 'isoformat') else str(decision.decided_at),
                }
            )
            try:
                await update_step_status_func(
                    step_id=step.id,
                    status="approved",
                    completed_at=decision.decided_at
                )
                workflow.logger.info(
                    f"✅ [APPROVAL-HANDLER] Step status update SUCCESS | "
                    f"step_id={step.id}, status='approved'",
                    extra={
                        "step_id": step.id,
                        "workflow_run_id": str(workflow_run_id),
                        "status": "approved",
                    }
                )
            except Exception as e:
                workflow.logger.error(
                    f"❌ [APPROVAL-HANDLER] FAILED to update step status to 'approved' | "
                    f"step_id={step.id}, error={str(e)}",
                    extra={
                        "step_id": step.id,
                        "step_name": step.name,
                        "workflow_run_id": str(workflow_run_id),
                        "intended_status": "approved",
                        "error": str(e),
                        "error_type": type(e).__name__,
                    },
                    exc_info=True
                )
                # Re-raise to let workflow handle the failure
                raise

            # Note: Entity-specific business logic (budget allocation, etc.)
            # is handled by the lifecycle handler (on_workflow_completed) after ALL steps complete

        elif decision.decision == "rejected":
            workflow.logger.info(
                f"❌ [APPROVAL-HANDLER] Rejection received for step {step.id}",
                extra={
                    "step_id": step.id,
                    "step_name": step.name,
                    "workflow_run_id": str(workflow_run_id),
                    "decision": "rejected",
                }
            )
            # Note: No business logic executed here!
            # All entity-specific business logic (budget release, status updates, etc.)
            # is handled by the lifecycle handler (on_workflow_completed) when workflow fails

            # Update step status to rejected (persist rejection_reason for timeline)
            try:
                await update_step_status_func(
                    step_id=step.id,
                    status="rejected",
                    completed_at=decision.decided_at,
                    result={"rejection_reason": decision.comment or ""}
                )
                workflow.logger.info(
                    f"✅ [APPROVAL-HANDLER] Step status update SUCCESS | "
                    f"step_id={step.id}, status='rejected'",
                    extra={
                        "step_id": step.id,
                        "workflow_run_id": str(workflow_run_id),
                        "status": "rejected",
                    }
                )
            except Exception as e:
                workflow.logger.error(
                    f"❌ [APPROVAL-HANDLER] FAILED to update step status to 'rejected' | "
                    f"step_id={step.id}, error={str(e)}",
                    extra={
                        "step_id": step.id,
                        "step_name": step.name,
                        "workflow_run_id": str(workflow_run_id),
                        "intended_status": "rejected",
                        "error": str(e),
                        "error_type": type(e).__name__,
                    },
                    exc_info=True
                )
                # Re-raise to let workflow handle the failure
                raise

        # Send notification to submitter
        try:
            _final_ctx = {**workflow_state.context, "step_id": step.id}
            await workflow.execute_activity(
                "send_approval_decision_notification_activity",
                args=[{
                    "agent_type": step.agent_type or "",
                    "decision": decision.decision,
                    "decided_by": str(decision.actor_id),
                    "comment": decision.comment,
                    "context": _final_ctx
                }],
                task_queue=ACTIVITY_TASK_QUEUE,
                start_to_close_timeout=timedelta(seconds=30)
            )
            workflow.logger.info(
                f"✅ [APPROVAL-HANDLER] Notification sent successfully | "
                f"step_id={step.id}, decision={decision.decision}",
                extra={
                    "step_id": step.id,
                    "workflow_run_id": str(workflow_run_id),
                    "decision": decision.decision,
                }
            )
        except Exception as e:
            # Don't fail the workflow if notification fails - it's non-critical
            workflow.logger.warning(
                f"⚠️ [APPROVAL-HANDLER] Failed to send notification (non-critical) | "
                f"step_id={step.id}, error={str(e)}",
                extra={
                    "step_id": step.id,
                    "workflow_run_id": str(workflow_run_id),
                    "decision": decision.decision,
                    "error": str(e),
                    "error_type": type(e).__name__,
                }
            )

        # Return the decision (caller will check and handle rejection)
        # No exception - rejection is a business decision, not an error
        workflow.logger.info(
            f"🔍 [APPROVAL-HANDLER] Returning decision: '{decision.decision}' for step {step.id}",
            extra={
                "step_id": step.id,
                "workflow_run_id": str(workflow_run_id),
                "decision": decision.decision,
            }
        )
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
