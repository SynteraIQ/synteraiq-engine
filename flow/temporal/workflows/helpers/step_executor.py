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


# Task queue for activities
ACTIVITY_TASK_QUEUE = "workflow-execution-queue"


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
    await workflow.execute_activity(
        "record_step_completed",
        args=[{
            "workflow_run_id": str(workflow_run_id),
            "step_id": step.id,
            "status": result.get("status", "completed"),
            "outputs": result.get("outputs", {}),
            "completed_at": workflow.now().isoformat()
        }],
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
