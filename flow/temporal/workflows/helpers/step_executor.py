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


def _evaluate_condition(condition: str, context: Dict[str, Any], entity_type: str = None) -> bool:
    """
    Evaluate a workflow condition against context data.

    Delegates to entity-specific condition evaluators from EntityConfigRegistry.
    Falls back to built-in generic conditions if entity-specific evaluation fails.

    Args:
        condition: Condition name to evaluate
        context: Workflow context data
        entity_type: Optional entity type for entity-specific condition evaluation

    Returns:
        True if condition is met, False otherwise
    """
    # Try entity-specific condition evaluator first
    if entity_type:
        try:
            from core_platform.services.workflow.entity_config_registry import get_entity_config_registry
            registry = get_entity_config_registry()
            config = registry.get_config(entity_type)
            return config.evaluate_condition(condition, context)
        except (ValueError, KeyError) as e:
            # Entity type not registered or condition not found
            # Fall through to generic conditions
            workflow.logger.debug(
                f"Entity-specific condition evaluation failed for entity_type='{entity_type}', "
                f"condition='{condition}': {e}. Trying generic conditions."
            )

    # Generic built-in conditions
    if condition == "always":
        return True
    elif condition == "never":
        return False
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
    # Check if this is an approval_chain step (composite step that expands at runtime)
    is_approval_chain = step.type.value == "approval_chain"

    if is_approval_chain:
        workflow.logger.info(
            f"Expanding approval_chain step: {step.name}",
            extra={
                "step_id": step.id,
                "step_type": step.type.value,
                "agent_type": step.agent_type
            }
        )

        # Expand approval_chain into concrete approval steps via activity
        result = await execute_approval_chain_expansion(
            step=step,
            workflow_run_id=workflow_run_id,
            workflow_input=workflow_input,
            workflow_state=workflow_state,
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


async def execute_approval_chain_expansion(
    step: Step,
    workflow_run_id: UUID,
    workflow_input: WorkflowInput,
    workflow_state: Any,
    wait_for_approval_func
) -> StepExecutionResult:
    """
    Expand and execute an approval_chain composite step.

    Args:
        step: Approval chain step configuration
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

    # Mark approval_chain step as expanding
    await workflow.execute_activity(
        "record_step_started",
        args=[{
            "workflow_run_id": str(workflow_run_id),
            "step_id": step.id,
            "status": "expanding",
            "started_at": workflow.now().isoformat()
        }],
        task_queue=ACTIVITY_TASK_QUEUE,
        start_to_close_timeout=timedelta(seconds=10)
    )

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

        # If no steps expanded (e.g., amount below threshold), mark as completed
        if not expanded_step_ids:
            await workflow.execute_activity(
                "record_step_completed",
                args=[{
                    "workflow_run_id": str(workflow_run_id),
                    "step_id": step.id,
                    "status": "skipped",
                    "outputs": {"skipped": True, "reason": "No approvals required (below threshold)"},
                    "completed_at": workflow.now().isoformat()
                }],
                task_queue=ACTIVITY_TASK_QUEUE,
                start_to_close_timeout=timedelta(seconds=10)
            )

            return StepExecutionResult(
                step_id=step.id,
                status="skipped",
                outputs={"skipped": True, "reason": "No approvals required (below threshold)"}
            )

        # Execute each expanded approval step sequentially
        # Note: For parallel execution, we would launch all at once
        # For now, implementing sequential execution
        all_expanded_results = []

        for expanded_step_id in expanded_step_ids:
            # Load expanded step from database
            expanded_step_data = await workflow.execute_activity(
                "load_step_for_execution",
                args=[{
                    "workflow_run_id": str(workflow_run_id),
                    "step_id": expanded_step_id
                }],
                task_queue=ACTIVITY_TASK_QUEUE,
                start_to_close_timeout=timedelta(seconds=10)
            )

            # Convert to Step object (simplified - would need proper conversion)
            from flow.core.models import Step as FlowStep, StepType
            expanded_step = FlowStep(
                id=expanded_step_data["step_id"],
                name=expanded_step_data["step_name"],
                type=StepType.APPROVAL,
                agent_type=expanded_step_data.get("agent_type", "approval_agent"),
                inputs=expanded_step_data.get("inputs", {}),
                metadata=expanded_step_data.get("metadata", {})
            )

            # Execute expanded approval step
            expanded_result = await execute_step_with_agent(
                step=expanded_step,
                workflow_run_id=workflow_run_id,
                workflow_input=workflow_input,
                workflow_state=workflow_state,
                approval_decisions={},
                wait_for_approval_func=wait_for_approval_func
            )

            all_expanded_results.append({
                "step_id": expanded_step_id,
                "status": expanded_result.status,
                "outputs": expanded_result.outputs
            })

            # If any step failed/rejected, stop execution
            if expanded_result.status in ["failed", "rejected"]:
                workflow.logger.warning(
                    f"Approval chain step {expanded_step_id} failed/rejected, stopping chain",
                    extra={
                        "step_id": expanded_step_id,
                        "status": expanded_result.status
                    }
                )
                break

        # Mark approval_chain step as completed
        await workflow.execute_activity(
            "record_step_completed",
            args=[{
                "workflow_run_id": str(workflow_run_id),
                "step_id": step.id,
                "status": "completed",
                "outputs": {
                    "expanded_steps": all_expanded_results,
                    "total_expanded": len(expanded_step_ids),
                    "completed": len(all_expanded_results)
                },
                "completed_at": workflow.now().isoformat()
            }],
            task_queue=ACTIVITY_TASK_QUEUE,
            start_to_close_timeout=timedelta(seconds=10)
        )

        return StepExecutionResult(
            step_id=step.id,
            status="completed",
            outputs={
                "expanded_steps": all_expanded_results,
                "total_expanded": len(expanded_step_ids)
            }
        )

    except Exception as e:
        workflow.logger.error(
            f"Approval chain expansion failed: {e}",
            extra={"step_id": step.id, "error": str(e)}
        )

        # Mark approval_chain as failed
        await workflow.execute_activity(
            "record_step_completed",
            args=[{
                "workflow_run_id": str(workflow_run_id),
                "step_id": step.id,
                "status": "failed",
                "outputs": {"error": str(e)},
                "completed_at": workflow.now().isoformat()
            }],
            task_queue=ACTIVITY_TASK_QUEUE,
            start_to_close_timeout=timedelta(seconds=10)
        )

        raise
