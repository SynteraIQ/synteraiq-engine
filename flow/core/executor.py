"""
Workflow executor for step-based execution.

This module provides the main execution engine that orchestrates
step agents to execute workflows.
"""
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import uuid4
import asyncio
import logging

from flow.core.models import WorkflowRun, StepRun, Step, StepRule, WorkflowDefinition, StepGroup
from flow.agents.base import StepResult
from flow.core.registry import agent_registry
from flow.rules.engine import StepExecutor

logger = logging.getLogger(__name__)


async def execute_workflow(
    workflow: WorkflowDefinition, 
    context: Dict[str, Any] = None,
    registry=None
) -> Tuple[WorkflowRun, Dict[str, Any]]:
    """
    Execute a workflow using step agents with full runtime tracking.
    
    This function orchestrates the execution of a workflow by:
    1. Creating a WorkflowRun to track execution
    2. Getting the execution plan (ordered StepGroups)
    3. Executing each group according to its type (parallel/sequential)
    4. Tracking each step with StepRun instances
    5. Collecting outputs and handling errors
    
    Args:
        workflow: The workflow definition to execute
        context: Initial context (shared state)
        
    Returns:
        Tuple of (WorkflowRun with full tracking, Final context with outputs)
    """
    # Initialize context
    if context is None:
        context = {}
    
    # Create WorkflowRun to track execution
    workflow_run = WorkflowRun(
        id=str(uuid4()),
        workflow_name=workflow.name,
        started_at=datetime.now(timezone.utc),
        completed_at=None,
        status="pending",
        context=context.copy()  # Store initial context
    )
    
    # Mark workflow as started
    workflow_run.mark_started()
    
    logger.info(f"Starting workflow execution: {workflow.name} (Run ID: {workflow_run.id})")
    
    # Use provided registry or default
    if registry is None:
        registry = agent_registry
    
    try:
        # Use step_groups directly from WorkflowDefinition
        execution_plan = workflow.step_groups
        logger.info(f"Execution plan has {len(execution_plan)} groups")
        
        # Execute each group
        for group in execution_plan:
            logger.info(f"Executing group '{group.name}' ({group.execution_type}) with {len(group.steps)} steps")
            
            # Execute based on group type with StepRun tracking
            if group.execution_type == "parallel":
                step_runs = await _execute_parallel_group_with_tracking(
                    group, context, workflow_run, registry
                )
            else:
                step_runs = await _execute_sequential_group_with_tracking(
                    group, context, workflow_run, registry
                )
            
            # Check if we should stop on failure
            has_errors = any(sr.status == "error" for sr in step_runs)
            if has_errors and group.stop_on_failure:
                logger.warning(f"Stopping workflow due to errors in group '{group.name}'")
                workflow_run.status = "error"
                break
        
        # Mark workflow completion
        if not workflow_run.has_errors():
            workflow_run.mark_completed(success=True)
        else:
            workflow_run.mark_completed(success=False)
        
        logger.info(f"Workflow execution {workflow_run.status}: "
                   f"{workflow.name} in {workflow_run.total_duration_ms:.2f}ms")
        
    except Exception as e:
        logger.error(f"Workflow execution failed with exception: {str(e)}")
        workflow_run.status = "error"
        workflow_run.mark_completed(success=False)
        # Add error to context
        context["_error"] = str(e)
    
    # Store workflow run info in context for backward compatibility
    context["_workflow_run"] = workflow_run.to_dict()
    
    return workflow_run, context


async def _execute_parallel_group_with_tracking(
    group: StepGroup, 
    context: Dict[str, Any],
    workflow_run: WorkflowRun,
    registry=None
) -> List[StepRun]:
    """
    Execute steps in parallel with StepRun tracking.
    
    Args:
        group: The step group to execute
        context: Shared context
        workflow_run: The workflow run to add step runs to
        
    Returns:
        List of StepRun instances
    """
    logger.info(f"Executing {len(group.steps)} steps in parallel")
    
    # Create StepRun instances for all steps
    step_runs = []
    for step in group.steps:
        step_run = StepRun(
            step_id=step.id,
            name=step.name,
            started_at=datetime.now(timezone.utc),
            completed_at=None,
            status="pending",
            inputs=step.inputs.copy(),
            outputs={}
        )
        step_runs.append(step_run)
        workflow_run.add_step_run(step_run)
    
    # Create tasks for all steps with tracking
    tasks = []
    for step, step_run in zip(group.steps, step_runs):
        task = _execute_step_with_tracking(step, context, step_run, registry)
        tasks.append(task)
    
    # Execute all tasks concurrently
    await asyncio.gather(*tasks, return_exceptions=False)
    
    return step_runs


async def _execute_sequential_group_with_tracking(
    group: StepGroup,
    context: Dict[str, Any],
    workflow_run: WorkflowRun,
    registry=None
) -> List[StepRun]:
    """
    Execute steps sequentially with StepRun tracking.
    
    Args:
        group: The step group to execute
        context: Shared context
        workflow_run: The workflow run to add step runs to
        
    Returns:
        List of StepRun instances
    """
    logger.info(f"Executing {len(group.steps)} steps sequentially")
    
    step_runs = []
    
    for step in group.steps:
        # Create StepRun
        step_run = StepRun(
            step_id=step.id,
            name=step.name,
            started_at=datetime.now(timezone.utc),
            completed_at=None,
            status="pending",
            inputs=step.inputs.copy(),
            outputs={}
        )
        workflow_run.add_step_run(step_run)
        
        # Execute step with tracking
        await _execute_step_with_tracking(step, context, step_run, registry)
        step_runs.append(step_run)
        
        # Stop on error if configured
        if step_run.status == "error" and group.stop_on_failure:
            logger.warning(f"Stopping group execution due to error in step '{step.id}'")
            break
    
    return step_runs


async def _execute_parallel_group(group: StepGroup, context: Dict[str, Any]) -> List[StepResult]:
    """
    Execute steps in parallel using asyncio.gather.
    
    Args:
        group: The step group to execute
        context: Shared context
        
    Returns:
        List of StepResults
    """
    logger.info(f"Executing {len(group.steps)} steps in parallel")
    
    # Create tasks for all steps
    tasks = []
    for step in group.steps:
        task = _execute_step(step, context)
        tasks.append(task)
    
    # Execute all tasks concurrently
    results = await asyncio.gather(*tasks, return_exceptions=True)
    
    # Convert exceptions to StepResults
    processed_results = []
    for i, result in enumerate(results):
        if isinstance(result, Exception):
            step = group.steps[i]
            processed_results.append(StepResult(
                step_id=step.id,
                status="error",
                output={},
                error=str(result)
            ))
        else:
            processed_results.append(result)
    
    return processed_results


async def _execute_sequential_group(group: StepGroup, context: Dict[str, Any]) -> List[StepResult]:
    """
    Execute steps sequentially (one after another).
    
    Args:
        group: The step group to execute
        context: Shared context
        
    Returns:
        List of StepResults
    """
    logger.info(f"Executing {len(group.steps)} steps sequentially")
    
    results = []
    
    for step in group.steps:
        # Execute step
        result = await _execute_step(step, context)
        results.append(result)
        
        # Stop on error if configured
        if result.status == "error" and group.stop_on_failure:
            logger.warning(f"Stopping group execution due to error in step '{step.id}'")
            break
    
    return results


async def _execute_step_with_tracking(
    step: Step,
    context: Dict[str, Any],
    step_run: StepRun,
    registry=None
) -> None:
    """
    Execute a single step with StepRun tracking.
    
    Args:
        step: The step to execute
        context: Shared context
        step_run: The StepRun instance to update
    """
    logger.info(f"Executing step '{step.id}' using agent '{step.uses}'")
    
    # Mark step as started
    step_run.mark_started()
    
    # Use provided registry or default
    if registry is None:
        registry = agent_registry
    
    # Execute the step (with rule evaluation)
    try:
        result = await _execute_step(step, context, registry)
        
        # Update StepRun with results
        if result.status.value == "success":
            logger.info(f"Step '{step.id}' completed successfully")
            step_run.mark_completed(
                success=True,
                outputs=result.outputs
            )
            # Store output in context for other steps to access
            context[f"step_{step.id}"] = result.outputs
        elif result.status.value == "skipped":
            logger.info(f"Step '{step.id}' was skipped")
            step_run.mark_skipped(
                reason=result.outputs.get("reason", "Rule evaluation")
            )
            # Store skip info in context
            context[f"step_{step.id}"] = result.outputs
        else:
            logger.warning(f"Step '{step.id}' failed: {result.error}")
            step_run.mark_completed(
                success=False,
                outputs=result.outputs,
                error=result.error
            )
        
    except Exception as e:
        logger.error(f"Unexpected error in step '{step.id}': {str(e)}")
        step_run.mark_completed(
            success=False,
            error=str(e)
        )


async def _execute_step(step: Step, context: Dict[str, Any], registry=None) -> StepResult:
    """
    Execute a single step using the appropriate agent with rule evaluation.
    
    Args:
        step: The step to execute
        context: Shared context
        
    Returns:
        StepResult
    """
    logger.info(f"Preparing to execute step '{step.id}' using agent '{step.uses}'")
    
    # Check if step has rules for conditional execution
    step_rules = _extract_step_rules(step, context)
    
    if step_rules:
        logger.debug(f"Step '{step.id}' has {len(step_rules)} rules")
        # Create a StepExecutor for rule evaluation
        executor = StepExecutor()
        
        # Create a mock StepRun for rule evaluation
        mock_step_run = StepRun(
            step_id=step.id,
            name=step.name,
            started_at=datetime.now(timezone.utc),
            completed_at=None,
            status="pending",
            inputs={},
            outputs={}
        )
        
        # Evaluate rules
        should_execute, reason = executor.should_execute_step(
            mock_step_run,
            context,
            step_rules
        )
        
        if not should_execute:
            # Skip the step based on rule evaluation
            logger.info(f"Skipping step '{step.id}': {reason}")
            from flow.agents.base import StepStatus
            return StepResult(
                step_id=step.id,
                status=StepStatus.SKIPPED,
                outputs={"skipped": True, "reason": reason},
                error=None
            )
    else:
        logger.debug(f"Step '{step.id}' has no rules - executing unconditionally")
    
    # No rules or rules passed - execute the step
    logger.info(f"Executing step '{step.id}' using agent '{step.uses}'")
    
    # Get the appropriate agent
    agent = registry.get(step.uses)
    
    if not agent:
        logger.error(f"No agent found for type '{step.uses}'")
        from flow.agents.base import StepStatus
        return StepResult(
            step_id=step.id,
            status=StepStatus.ERROR,
            outputs={},
            error=f"No agent registered for type '{step.uses}'"
        )
    
    # Create StepConfig and ExecutionContext for the new agent interface
    from flow.agents.base import StepConfig, ExecutionContext
    
    step_config = StepConfig(
        id=step.id,
        name=step.name,
        type=step.type,
        inputs=step.inputs
    )
    
    exec_context = ExecutionContext(
        workflow_run_id=context.get("workflow_run_id", ""),
        account_id=context.get("account_id", ""),
        user_id=context.get("user_id", ""),
        inputs=context,
        outputs={}
    )
    
    # Execute the step
    try:
        result = await agent.execute(step_config, exec_context)
        
        # Log the result
        if result.status.value == "success":
            logger.info(f"Step '{step.id}' completed successfully")
        else:
            logger.warning(f"Step '{step.id}' failed: {result.error}")
        
        return result
        
    except Exception as e:
        logger.error(f"Unexpected error in step '{step.id}': {str(e)}")
        from flow.agents.base import StepStatus
        return StepResult(
            step_id=step.id,
            status=StepStatus.ERROR,
            outputs={},
            error=str(e)
        )


def _extract_step_rules(step: Step, context: Dict[str, Any]) -> Optional[List]:
    """
    Extract rules from step definition or context.
    
    Args:
        step: The step to extract rules from
        context: Workflow context that may contain rules
        
    Returns:
        List of StepRule objects or None if no rules
    """
    # Simply return the rules from the Step object if they exist
    if hasattr(step, 'rules') and step.rules:
        return step.rules
    
    # For backward compatibility, check inputs for rule definitions
    rules = []
    
    if hasattr(step, 'inputs') and step.inputs:
        step_inputs = step.inputs
        
        # Import the StepRule from rules.engine for backward compatibility
        from flow.rules.engine import StepRule as EngineStepRule
        
        # Check for rule definitions in inputs
        if 'rules' in step_inputs:
            for rule_def in step_inputs['rules']:
                rule = EngineStepRule(
                    id=rule_def.get('id', f"rule_{len(rules)}"),
                    currency=rule_def.get('currency', 'INR'),
                    min_amount=rule_def.get('min_amount'),
                    max_amount=rule_def.get('max_amount'),
                    department=rule_def.get('department'),
                    category=rule_def.get('category'),
                    required_fields=rule_def.get('required_fields'),
                    conditions=rule_def.get('conditions')
                )
                rules.append(rule)
        
        # Check for direct threshold rules (backward compatibility)
        if 'threshold' in step_inputs:
            # Create rule from threshold
            rule = EngineStepRule(
                id=f"{step.id}_threshold",
                min_amount=step_inputs.get('min_threshold'),
                max_amount=step_inputs.get('threshold') or step_inputs.get('max_threshold')
            )
            rules.append(rule)
    
    return rules if rules else None


# Helper function to create workflow from dict
def create_workflow(workflow_dict: Dict[str, Any]) -> WorkflowDefinition:
    """Create WorkflowDefinition from dictionary."""
    steps = [
        Step(
            id=s["id"],
            uses=s["uses"],
            inputs=s.get("inputs", {}),
            name=s.get("name")
        )
        for s in workflow_dict["steps"]
    ]
    
    return WorkflowDefinition(
        steps=steps,
        groups=workflow_dict["groups"],
        flow=workflow_dict["flow"],
        name=workflow_dict.get("name", "Unnamed Workflow")
    )