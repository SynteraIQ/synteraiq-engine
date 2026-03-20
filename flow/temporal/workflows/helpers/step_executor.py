"""
Step Executor - Step Execution Logic & Agent Orchestration

Handles execution of workflow steps through Temporal activities,
including regular steps and approval steps with proper tracking.
"""

from typing import Dict, Any
from uuid import UUID
from datetime import timedelta
from temporalio import workflow
from temporalio.common import RetryPolicy

from flow.core.models import Step, StepType
from flow.temporal.models import WorkflowInput, StepExecutionInput, StepExecutionResult
from flow.temporal.config import ACTIVITY_TASK_QUEUE


def _evaluate_condition(condition: str, context: Dict[str, Any], entity_type: str = None) -> bool:
    """
    Evaluate a workflow condition against context data.

    Uses generic built-in conditions only (no SQLAlchemy imports allowed in workflow sandbox).
    Entity-specific condition evaluation should be done in activities if needed.

    Args:
        condition: Condition name to evaluate
        context: Workflow context data
        entity_type: Optional entity type (for logging only, not used in evaluation)

    Returns:
        True if condition is met, False otherwise
    """
    # Generic built-in conditions (no SQLAlchemy imports)
    if condition == "always":
        return True
    elif condition == "never":
        return False
    elif condition == "shortfall_exists":
        # Check if shortfall exists in context
        # Can be in multiple places: context.remaining_shortfall, context.shortfall, etc.
        remaining_shortfall = context.get("remaining_shortfall", 0)
        shortfall = context.get("shortfall", 0)
        shortfall_amount = context.get("shortfall_amount", 0)

        # Check if any shortfall value is > 0
        has_shortfall = (
            (isinstance(remaining_shortfall, (int, float)) and remaining_shortfall > 0) or
            (isinstance(shortfall, (int, float)) and shortfall > 0) or
            (isinstance(shortfall_amount, (int, float)) and shortfall_amount > 0)
        )

        workflow.logger.debug(
            f"Evaluating 'shortfall_exists' condition: "
            f"remaining_shortfall={remaining_shortfall}, "
            f"shortfall={shortfall}, "
            f"shortfall_amount={shortfall_amount}, "
            f"result={has_shortfall}"
        )
        return has_shortfall
    else:
        # Unknown condition - log warning and default to True (execute)
        workflow.logger.warning(
            f"Unknown condition '{condition}' for entity_type='{entity_type}', "
            f"defaulting to execute step"
        )
        return True


async def execute_regular_step(
    step: Step,
    workflow_run_id: UUID,
    workflow_input: WorkflowInput,
    workflow_state: Any,
    skip_completion_recording: bool = False
) -> StepExecutionResult:
    """
    Execute a regular (non-approval) step via Temporal activity.

    Args:
        step: Step configuration to execute
        workflow_run_id: ID of the workflow run
        workflow_input: Original workflow input
        workflow_state: Workflow state object containing context
        skip_completion_recording: If True, skip recording step completion (for approval steps that record after decision)

    Returns:
        Step execution result

    Raises:
        Exception: If step execution fails
    """
    # Check if step is conditional and should be skipped
    if step.metadata.get("conditional") and step.metadata.get("when"):
        condition = step.metadata["when"]
        should_execute = _evaluate_condition(
            condition,
            workflow_state.context,
            entity_type=workflow_input.entity_type
        )

        if not should_execute:
            workflow.logger.info(
                f"⏭️  Skipping step '{step.name}' | "
                f"condition='{condition}' evaluated to False | "
                f"step_id={step.id}"
            )
            # Return skipped result
            return StepExecutionResult(
                step_id=step.id,
                status="skipped",
                outputs={"skipped": True, "reason": f"Condition not met: {condition}"}
            )

        workflow.logger.info(
            f"✅ Condition met for step '{step.name}' | "
            f"condition='{condition}' | "
            f"step_id={step.id}"
        )

    # Log step details for debugging
    workflow.logger.info(
        f"execute_regular_step - Step details",
        extra={
            "step_id": step.id,
            "step_name": step.name,
            "step_type": step.type.value,
            "agent_type": step.agent_type,
            "step_inputs": step.inputs
        }
    )

    # Prepare activity input
    activity_input = StepExecutionInput(
        workflow_run_id=workflow_run_id,
        step=step,
        context=workflow_state.context,
        entity_type=workflow_input.entity_type,
        entity_id=workflow_input.entity_id,
        workspace_id=workflow_input.workspace_id,
        account_id=workflow_input.account_id
    )

    # Log the full activity input being sent
    workflow.logger.info(
        f"execute_regular_step - Activity input prepared",
        extra={
            "step_id": step.id,
            "entity_type": workflow_input.entity_type,
            "entity_id": str(workflow_input.entity_id),
            "workspace_id": str(workflow_input.workspace_id),
            "account_id": str(workflow_input.account_id),
            "context_keys": list(workflow_state.context.keys())
        }
    )

    # Configure retry policy
    retry_policy = None
    if step.retries > 0:
        retry_policy = RetryPolicy(
            initial_interval=timedelta(seconds=step.retries),
            backoff_coefficient=2.0,
            maximum_interval=timedelta(seconds=60),
            maximum_attempts=step.retries
        )

    # Record step start in database
    # For approval steps, record_step_started will skip setting started_at
    # (it will be set when approval decision is made)
    step_started_result = await workflow.execute_activity(
        "record_step_started",
        args=[{
            "workflow_run_id": str(workflow_run_id),
            "step_id": step.id,
            "started_at": workflow.now().isoformat(),
            "timeout_hours": step.timeout_seconds / 3600 if step.timeout_seconds else None,
            "step_type": step.type.value  # Pass step_type to help record_step_started identify approval steps
        }],
        task_queue=ACTIVITY_TASK_QUEUE,
        start_to_close_timeout=timedelta(seconds=30)
    )

    # record_step_started resolves business_role / role / dynamic / user assignment → assigned_to
    # and persists to step_run.context, but ApprovalAgent only reads step.inputs["approvers"].
    _resolved = step_started_result.get("assigned_to") or []
    if step.type == StepType.APPROVAL and _resolved:
        _inputs = dict(step.inputs or {})
        if not _inputs.get("approvers"):
            _inputs["approvers"] = list(_resolved)
            step.inputs = _inputs
            workflow.logger.info(
                f"execute_regular_step - Injected {len(_resolved)} approver(s) from record_step_started"
            )

    # Execute activity
    workflow.logger.info(f"execute_regular_step - Calling execute_step_activity for step {step.id}")

    result: Dict[str, Any] = await workflow.execute_activity(
        "execute_step_activity",
        args=[activity_input],
        task_queue=ACTIVITY_TASK_QUEUE,
        start_to_close_timeout=timedelta(seconds=step.timeout_seconds or 300),
        retry_policy=retry_policy,
        heartbeat_timeout=timedelta(seconds=30)
    )

    # Log the result received from activity
    workflow.logger.info(
        f"execute_regular_step - Activity result received",
        extra={
            "step_id": step.id,
            "status": result.get("status"),
            "has_outputs": bool(result.get("outputs")),
            "has_error": bool(result.get("error")),
            "error": result.get("error")
        }
    )

    # Record step completion in database
    # Skip for approval steps - they record completion after approval decision is made
    if not skip_completion_recording:
        # Only set completed_at for actually completed steps
        step_status = result.get("status", "completed")
        is_terminal_status = step_status in ["completed", "approved", "rejected", "failed", "skipped", "cancelled"]

        activity_args = {
            "workflow_run_id": str(workflow_run_id),
            "step_id": step.id,
            "status": step_status,
            "outputs": result.get("outputs", {})
        }

        # Only include completed_at for terminal statuses
        if is_terminal_status:
            activity_args["completed_at"] = workflow.now().isoformat()

        await workflow.execute_activity(
            "record_step_completed",
            args=[activity_args],
            task_queue=ACTIVITY_TASK_QUEUE,
            start_to_close_timeout=timedelta(seconds=10)
        )
    else:
        workflow.logger.info(
            f"Skipping step completion recording for step {step.id} - will be recorded after approval decision"
        )

    return StepExecutionResult(**result)


async def execute_step_with_agent(
    step: Step,
    workflow_run_id: UUID,
    workflow_input: WorkflowInput,
    workflow_state: Any,
    approval_decisions: Dict[str, Any],
    wait_for_approval_func
) -> StepExecutionResult:
    """
    Execute a step with appropriate handling for approval vs regular steps.

    Args:
        step: Step configuration
        workflow_run_id: Workflow run ID
        workflow_input: Original workflow input
        workflow_state: Workflow state
        approval_decisions: Dictionary of approval decisions
        wait_for_approval_func: Function to wait for approval decision

    Returns:
        Step execution result
    """
    # Check if this is an approval_chain step (composite step that expands at runtime)
    # NOTE: approval_chain steps should NOT exist as step_runs - they should be expanded at submission time.
    # This code path is kept for backward compatibility but should not be hit for new workflows.
    is_approval_chain = step.type.value == "approval_chain"

    if is_approval_chain:
        workflow.logger.warning(
            f"⚠️ APPROVAL_CHAIN step encountered in step_run - this should have been expanded at submission time. "
            f"Expanding now for backward compatibility: {step.name}",
            extra={
                "step_id": step.id,
                "step_type": step.type.value,
                "agent_type": step.agent_type,
                "workflow_run_id": str(workflow_run_id),
                "note": "This indicates a legacy workflow or expansion was missed at submission"
            }
        )

        # Expand approval_chain into concrete approval steps via activity
        # NOTE: This should not happen for new workflows where step_runs are pre-expanded
        result = await execute_approval_chain_expansion(
            step=step,
            workflow_run_id=workflow_run_id,
            workflow_input=workflow_input,
            workflow_state=workflow_state,
            approval_decisions=approval_decisions,
            wait_for_approval_func=wait_for_approval_func
        )

        return result

    # Check if this is an approval step
    is_approval_step = step.type.value == "approval"

    workflow.logger.info(
        f"Executing step: {step.name}",
        extra={
            "step_id": step.id,
            "step_type": step.type.value,
            "is_approval": is_approval_step,
            "agent_type": step.agent_type
        }
    )

    # Execute the step via activity (agent handles sending notifications)
    # For approval steps, skip completion recording - it will be recorded after approval decision
    result = await execute_regular_step(
        step=step,
        workflow_run_id=workflow_run_id,
        workflow_input=workflow_input,
        workflow_state=workflow_state,
        skip_completion_recording=is_approval_step
    )

    # If approval step, wait for decision (this will record the final status)
    if is_approval_step:
        await wait_for_approval_func(step, None)

    return result


async def execute_approval_chain_expansion(
    step: Step,
    workflow_run_id: UUID,
    workflow_input: WorkflowInput,
    workflow_state: Any,
    approval_decisions: Dict[str, Any],
    wait_for_approval_func
) -> StepExecutionResult:
    """
    Expand and execute an approval_chain step group.

    NOTE: approval_chain is a logical container - NO step_run is created for it.
    This function only expands into child approval steps and executes them.

    Args:
        step: Approval chain step configuration from workflow definition
        workflow_run_id: Workflow run ID
        workflow_input: Original workflow input
        workflow_state: Workflow state
        wait_for_approval_func: Function to wait for approval decision

    Returns:
        Step execution result summarizing all expanded steps
    """
    workflow.logger.info(
        f"execute_approval_chain_expansion - Expanding approval chain: {step.name}",
        extra={
            "step_id": step.id,
            "workflow_run_id": str(workflow_run_id),
            "context_keys": list(workflow_state.context.keys())
        }
    )

    # Track start time for duration calculation
    start_time = workflow.now()

    # NOTE: No record_step_started call - approval_chain has no step_run

    # Expand approval_chain into concrete approval steps via activity
    try:
        expansion_result: Dict[str, Any] = await workflow.execute_activity(
            "expand_approval_chain",
            args=[{
                "workflow_run_id": str(workflow_run_id),
                "step_id": step.id,
                "workflow_context": workflow_state.context,
                "entity_type": workflow_input.entity_type,
                "entity_id": str(workflow_input.entity_id),
                "workspace_id": str(workflow_input.workspace_id),
                "account_id": str(workflow_input.account_id)
            }],
            task_queue=ACTIVITY_TASK_QUEUE,
            start_to_close_timeout=timedelta(seconds=30)
        )

        expanded_step_ids = expansion_result.get("expanded_step_ids", [])

        workflow.logger.info(
            f"Approval chain expanded into {len(expanded_step_ids)} steps",
            extra={
                "step_id": step.id,
                "expanded_count": len(expanded_step_ids),
                "expanded_step_ids": expanded_step_ids
            }
        )

        # If no steps expanded (e.g., amount below threshold), return skipped result
        if not expanded_step_ids:
            workflow.logger.info(
                f"Approval chain skipped - no approvals required",
                extra={"step_id": step.id}
            )
            # NOTE: No record_step_completed call - approval_chain has no step_run
            end_time = workflow.now()
            duration_ms = int((end_time - start_time).total_seconds() * 1000)
            return StepExecutionResult(
                step_id=step.id,
                status="skipped",
                outputs={"skipped": True, "reason": "No approvals required (below threshold)"},
                duration_ms=duration_ms
            )

        # Child StepRuns have been created in database by expansion activity
        # They will be picked up by the main workflow executor which will:
        # 1. Send notifications
        # 2. Wait for approval decisions
        #
        # We just need to signal that expansion is complete and return.
        # The main workflow loop should reload StepRuns after expansion to pick up children.
        workflow.logger.info(
            f"Approval chain expanded - {len(expanded_step_ids)} child StepRuns created in database",
            extra={
                "step_id": step.id,
                "total_expanded": len(expanded_step_ids),
                "expanded_step_ids": expanded_step_ids,
                "note": "Child StepRuns will be executed by main workflow executor after reload"
            }
        )

        # Calculate expansion duration
        end_time = workflow.now()
        duration_ms = int((end_time - start_time).total_seconds() * 1000)

        # Return "expanded" status - the main workflow executor should reload StepRuns
        # and execute the newly created child StepRuns
        # NOTE: No record_step_completed call - approval_chain has no step_run
        return StepExecutionResult(
            step_id=step.id,
            status="expanded",  # Special status to indicate expansion completed, children need execution
            outputs={
                "expanded_step_ids": expanded_step_ids,
                "total_expanded": len(expanded_step_ids),
                "note": "Child StepRuns created, awaiting execution by main workflow executor",
                "reload_step_runs": True  # Flag to signal main executor to reload StepRuns
            },
            duration_ms=duration_ms
        )

    except Exception as e:
        workflow.logger.error(
            f"Approval chain expansion failed: {e}",
            extra={"step_id": step.id, "error": str(e)}
        )
        # NOTE: No record_step_completed call - approval_chain has no step_run
        # The error will be handled by the workflow executor
        raise
