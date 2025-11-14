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

from flow.core.models import Step
from flow.temporal.models import WorkflowInput, StepExecutionInput, StepExecutionResult
from flow.temporal.config import ACTIVITY_TASK_QUEUE


def _evaluate_condition(condition: str, context: Dict[str, Any]) -> bool:
    """
    Evaluate a workflow condition against context data.

    Built-in conditions:
    - "shortfall_exists": True if shortfall_after_hod > 0
    - "no_shortfall": True if shortfall_after_hod == 0

    Args:
        condition: Condition name to evaluate
        context: Workflow context data

    Returns:
        True if condition is met, False otherwise
    """
    if condition == "shortfall_exists":
        # Execute step only if shortfall remains after HOD allocation
        # Use tolerance to handle floating point precision issues
        shortfall = context.get("shortfall_after_hod", 0)
        TOLERANCE = 0.01  # 1 paisa tolerance for floating point comparison
        return shortfall > TOLERANCE

    elif condition == "no_shortfall":
        # Execute step only if no shortfall (HOD covered full amount)
        # Use tolerance to handle floating point precision issues
        shortfall = context.get("shortfall_after_hod", 0)
        TOLERANCE = 0.01  # 1 paisa tolerance for floating point comparison
        return abs(shortfall) <= TOLERANCE

    else:
        # Unknown condition - log warning and default to True (execute)
        workflow.logger.warning(
            f"Unknown condition '{condition}', defaulting to execute step"
        )
        return True


async def execute_regular_step(
    step: Step,
    workflow_run_id: UUID,
    workflow_input: WorkflowInput,
    workflow_state: Any
) -> StepExecutionResult:
    """
    Execute a regular (non-approval) step via Temporal activity.

    Args:
        step: Step configuration to execute
        workflow_run_id: ID of the workflow run
        workflow_input: Original workflow input
        workflow_state: Workflow state object containing context

    Returns:
        Step execution result

    Raises:
        Exception: If step execution fails
    """
    # Check if step is conditional and should be skipped
    if step.metadata.get("conditional") and step.metadata.get("when"):
        condition = step.metadata["when"]
        should_execute = _evaluate_condition(condition, workflow_state.context)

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
    await workflow.execute_activity(
        "record_step_started",
        args=[{
            "workflow_run_id": str(workflow_run_id),
            "step_id": step.id,
            "started_at": workflow.now().isoformat(),
            "timeout_hours": step.timeout_seconds / 3600 if step.timeout_seconds else None
        }],
        task_queue=ACTIVITY_TASK_QUEUE,
        start_to_close_timeout=timedelta(seconds=10)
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
    result = await execute_regular_step(
        step=step,
        workflow_run_id=workflow_run_id,
        workflow_input=workflow_input,
        workflow_state=workflow_state
    )

    # If approval step, wait for decision
    if is_approval_step:
        await wait_for_approval_func(step, None)

    return result
