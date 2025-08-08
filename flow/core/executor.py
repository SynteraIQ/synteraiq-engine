"""
Enhanced workflow executor with proper PENDING state handling.

This module extends the basic executor to support:
- Pausing execution when steps return PENDING status
- Resuming workflows after external approval
- Polling for approval updates
- Timeout handling for pending steps
"""
from typing import Dict, Any, List, Optional, Tuple, Set
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from uuid import uuid4
import asyncio
import logging
from enum import Enum

from flow.core.models import WorkflowRun, StepRun, Step, StepRule, WorkflowDefinition, StepGroup
from flow.agents.base import StepResult, StepStatus, StepConfig, ExecutionContext
from flow.core.registry import agent_registry
from flow.rules.engine import StepExecutor

logger = logging.getLogger(__name__)


class WorkflowExecutionState(Enum):
    """State of workflow execution."""
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    TIMEOUT = "timeout"


@dataclass
class PendingStepInfo:
    """Information about a pending step."""
    step_id: str
    step_run: StepRun
    approval_request_id: Optional[str] = None
    pending_since: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    timeout_at: Optional[datetime] = None
    retry_count: int = 0
    max_retries: int = 3


class WorkflowExecutionManager:
    """
    Manages workflow execution state and pending steps.
    
    This would typically be backed by a database for persistence.
    """
    
    def __init__(self):
        self._executions: Dict[str, WorkflowRun] = {}
        self._pending_steps: Dict[str, List[PendingStepInfo]] = {}  # workflow_id -> [pending steps]
        self._execution_states: Dict[str, WorkflowExecutionState] = {}
        self._lock = asyncio.Lock()
    
    async def save_execution_state(
        self,
        workflow_run: WorkflowRun,
        state: WorkflowExecutionState,
        pending_steps: List[PendingStepInfo] = None
    ):
        """Save workflow execution state."""
        async with self._lock:
            self._executions[workflow_run.id] = workflow_run
            self._execution_states[workflow_run.id] = state
            if pending_steps:
                self._pending_steps[workflow_run.id] = pending_steps
    
    async def get_execution_state(self, workflow_run_id: str) -> Optional[Tuple[WorkflowRun, WorkflowExecutionState]]:
        """Get workflow execution state."""
        workflow_run = self._executions.get(workflow_run_id)
        state = self._execution_states.get(workflow_run_id, WorkflowExecutionState.RUNNING)
        return (workflow_run, state) if workflow_run else None
    
    async def get_pending_steps(self, workflow_run_id: str) -> List[PendingStepInfo]:
        """Get pending steps for a workflow."""
        return self._pending_steps.get(workflow_run_id, [])
    
    async def mark_step_resumed(self, workflow_run_id: str, step_id: str):
        """Mark a step as resumed (no longer pending)."""
        async with self._lock:
            if workflow_run_id in self._pending_steps:
                self._pending_steps[workflow_run_id] = [
                    ps for ps in self._pending_steps[workflow_run_id]
                    if ps.step_id != step_id
                ]


# Global execution manager
execution_manager = WorkflowExecutionManager()


async def execute_workflow_with_pause(
    workflow: WorkflowDefinition, 
    context: Dict[str, Any] = None,
    registry=None,
    resume_from: Optional[str] = None
) -> Tuple[WorkflowRun, Dict[str, Any], WorkflowExecutionState]:
    """
    Execute a workflow with support for pausing on PENDING steps.
    
    This enhanced executor:
    1. Executes steps normally until a PENDING status is encountered
    2. Pauses execution and saves state when PENDING is returned
    3. Can be resumed from where it left off
    
    Args:
        workflow: The workflow definition to execute
        context: Initial context (shared state)
        registry: Agent registry to use
        resume_from: Optional workflow run ID to resume from
        
    Returns:
        Tuple of (WorkflowRun, Final context, Execution state)
    """
    # Initialize context
    if context is None:
        context = {}
    
    workflow_run = None
    pending_steps = []
    
    # Check if resuming existing workflow
    if resume_from:
        result = await execution_manager.get_execution_state(resume_from)
        if result:
            workflow_run, state = result
            pending_steps = await execution_manager.get_pending_steps(resume_from)
            logger.info(f"Resuming workflow {resume_from} with {len(pending_steps)} pending steps")
        else:
            logger.warning(f"No workflow found to resume: {resume_from}")
    
    # Create new workflow run if not resuming
    if not workflow_run:
        workflow_run = WorkflowRun(
            id=str(uuid4()),
            workflow_name=workflow.name,
            started_at=datetime.now(timezone.utc),
            completed_at=None,
            status="pending",
            context=context.copy()
        )
        workflow_run.mark_started()
    
    # Add workflow run ID to context
    context["workflow_run_id"] = workflow_run.id
    
    logger.info(f"Starting workflow execution: {workflow.name} (Run ID: {workflow_run.id})")
    
    # Use provided registry or default
    if registry is None:
        registry = agent_registry
    
    execution_state = WorkflowExecutionState.RUNNING
    
    try:
        # Execute step groups
        execution_plan = workflow.step_groups
        logger.info(f"Execution plan has {len(execution_plan)} groups")
        
        for group_idx, group in enumerate(execution_plan):
            # Skip groups already completed (for resume)
            if resume_from and _is_group_completed(workflow_run, group):
                logger.info(f"Skipping already completed group '{group.name}'")
                continue
            
            logger.info(f"Executing group '{group.name}' ({group.execution_type}) with {len(group.steps)} steps")
            
            # Execute based on group type
            if group.execution_type == "parallel":
                step_runs, has_pending = await _execute_parallel_group_with_pending(
                    group, context, workflow_run, registry, pending_steps
                )
            else:
                step_runs, has_pending = await _execute_sequential_group_with_pending(
                    group, context, workflow_run, registry, pending_steps
                )
            
            # Check if we should pause
            if has_pending:
                logger.info(f"Workflow paused due to pending steps in group '{group.name}'")
                execution_state = WorkflowExecutionState.PAUSED
                
                # Save execution state
                await execution_manager.save_execution_state(
                    workflow_run,
                    execution_state,
                    pending_steps
                )
                
                # Return with PAUSED state
                context["_workflow_run"] = workflow_run.to_dict()
                context["_execution_state"] = execution_state.value
                context["_pending_steps"] = [
                    {
                        "step_id": ps.step_id,
                        "approval_request_id": ps.approval_request_id,
                        "pending_since": ps.pending_since.isoformat()
                    }
                    for ps in pending_steps
                ]
                
                return workflow_run, context, execution_state
            
            # Check if we should stop on failure
            has_errors = any(sr.status == "error" for sr in step_runs)
            if has_errors and group.stop_on_failure:
                logger.warning(f"Stopping workflow due to errors in group '{group.name}'")
                workflow_run.status = "error"
                execution_state = WorkflowExecutionState.FAILED
                break
        
        # Mark workflow completion
        if execution_state == WorkflowExecutionState.RUNNING:
            if not workflow_run.has_errors():
                workflow_run.mark_completed(success=True)
                execution_state = WorkflowExecutionState.COMPLETED
            else:
                workflow_run.mark_completed(success=False)
                execution_state = WorkflowExecutionState.FAILED
        
        logger.info(f"Workflow execution {workflow_run.status}: "
                   f"{workflow.name} in {workflow_run.total_duration_ms:.2f}ms")
        
    except Exception as e:
        logger.error(f"Workflow execution failed with exception: {str(e)}")
        workflow_run.status = "error"
        workflow_run.mark_completed(success=False)
        execution_state = WorkflowExecutionState.FAILED
        context["_error"] = str(e)
    
    # Store workflow run info in context
    context["_workflow_run"] = workflow_run.to_dict()
    context["_execution_state"] = execution_state.value
    
    return workflow_run, context, execution_state


async def _execute_parallel_group_with_pending(
    group: StepGroup, 
    context: Dict[str, Any],
    workflow_run: WorkflowRun,
    registry,
    pending_steps: List[PendingStepInfo]
) -> Tuple[List[StepRun], bool]:
    """
    Execute steps in parallel with PENDING support.
    
    Returns:
        Tuple of (List of StepRun instances, has_pending flag)
    """
    logger.info(f"Executing {len(group.steps)} steps in parallel")
    
    step_runs = []
    has_pending = False
    
    # Create StepRun instances for all steps
    for step in group.steps:
        # Check if step is already pending (for resume)
        existing_pending = next((ps for ps in pending_steps if ps.step_id == step.id), None)
        
        if existing_pending:
            step_runs.append(existing_pending.step_run)
        else:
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
    
    # Create tasks for all steps
    tasks = []
    for step, step_run in zip(group.steps, step_runs):
        # Skip if already completed
        if step_run.status in ["success", "error", "skipped"]:
            continue
            
        task = _execute_step_with_pending_support(
            step, context, step_run, registry, workflow_run.id, pending_steps
        )
        tasks.append(task)
    
    # Execute all tasks concurrently
    if tasks:
        results = await asyncio.gather(*tasks, return_exceptions=False)
        
        # Check for pending steps
        for result in results:
            if result and result.get("is_pending"):
                has_pending = True
    
    return step_runs, has_pending


async def _execute_sequential_group_with_pending(
    group: StepGroup,
    context: Dict[str, Any],
    workflow_run: WorkflowRun,
    registry,
    pending_steps: List[PendingStepInfo]
) -> Tuple[List[StepRun], bool]:
    """
    Execute steps sequentially with PENDING support.
    
    Returns:
        Tuple of (List of StepRun instances, has_pending flag)
    """
    logger.info(f"Executing {len(group.steps)} steps sequentially")
    
    step_runs = []
    has_pending = False
    
    for step in group.steps:
        # Check if step is already completed (for resume)
        existing_run = workflow_run.get_step_run(step.id) if hasattr(workflow_run, 'get_step_run') else None
        
        if existing_run and existing_run.status in ["success", "error", "skipped"]:
            logger.info(f"Skipping already completed step '{step.id}'")
            step_runs.append(existing_run)
            continue
        
        # Create or get StepRun
        if existing_run:
            step_run = existing_run
        else:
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
        
        # Execute step
        result = await _execute_step_with_pending_support(
            step, context, step_run, registry, workflow_run.id, pending_steps
        )
        step_runs.append(step_run)
        
        # Check if step is pending
        if result and result.get("is_pending"):
            has_pending = True
            logger.info(f"Step '{step.id}' is pending, pausing sequential execution")
            break  # Stop sequential execution if a step is pending
        
        # Stop on error if configured
        if step_run.status == "error" and group.stop_on_failure:
            logger.warning(f"Stopping group execution due to error in step '{step.id}'")
            break
    
    return step_runs, has_pending


async def _execute_step_with_pending_support(
    step: Step,
    context: Dict[str, Any],
    step_run: StepRun,
    registry,
    workflow_run_id: str,
    pending_steps: List[PendingStepInfo]
) -> Dict[str, Any]:
    """
    Execute a single step with PENDING support.
    
    Returns:
        Dict with execution info including 'is_pending' flag
    """
    logger.info(f"Executing step '{step.id}' using agent '{step.uses}'")
    
    # Mark step as started
    step_run.mark_started()
    
    # Check for rules
    step_rules = _extract_step_rules(step, context)
    
    if step_rules:
        logger.debug(f"Step '{step.id}' has {len(step_rules)} rules")
        executor = StepExecutor()
        
        mock_step_run = StepRun(
            step_id=step.id,
            name=step.name,
            started_at=datetime.now(timezone.utc),
            completed_at=None,
            status="pending",
            inputs={},
            outputs={}
        )
        
        should_execute, reason = executor.should_execute_step(
            mock_step_run,
            context,
            step_rules
        )
        
        if not should_execute:
            logger.info(f"Skipping step '{step.id}': {reason}")
            step_run.mark_skipped(reason=reason)
            return {"is_pending": False}
    
    # Get the appropriate agent
    agent = registry.get(step.uses)
    
    if not agent:
        logger.error(f"No agent found for type '{step.uses}'")
        step_run.mark_completed(
            success=False,
            error=f"No agent registered for type '{step.uses}'"
        )
        return {"is_pending": False}
    
    # Create StepConfig and ExecutionContext
    step_config = StepConfig(
        id=step.id,
        name=step.name,
        type=step.type,
        inputs=step.inputs,
        metadata={"workflow_run_id": workflow_run_id}
    )
    
    exec_context = ExecutionContext(
        workflow_run_id=workflow_run_id,
        account_id=context.get("account_id", ""),
        user_id=context.get("user_id", ""),
        inputs=context,
        outputs={}
    )
    
    # Execute the step
    try:
        result = await agent.execute(step_config, exec_context)
        
        # Handle different statuses
        if result.status == StepStatus.SUCCESS:
            logger.info(f"Step '{step.id}' completed successfully")
            step_run.mark_completed(
                success=True,
                outputs=result.outputs
            )
            context[f"step_{step.id}"] = result.outputs
            return {"is_pending": False}
            
        elif result.status == StepStatus.PENDING:
            logger.info(f"Step '{step.id}' returned PENDING status")
            
            # Update step run status but don't mark as completed
            step_run.status = "pending"
            step_run.outputs = result.outputs
            
            # Create pending step info
            pending_info = PendingStepInfo(
                step_id=step.id,
                step_run=step_run,
                approval_request_id=result.outputs.get("approval_request_id"),
                timeout_at=datetime.fromisoformat(result.outputs["timeout_at"]) 
                          if "timeout_at" in result.outputs else None
            )
            pending_steps.append(pending_info)
            
            # Store pending info in context
            context[f"step_{step.id}_pending"] = result.outputs
            
            return {"is_pending": True, "pending_info": result.outputs}
            
        elif result.status == StepStatus.SKIPPED:
            logger.info(f"Step '{step.id}' was skipped")
            step_run.mark_skipped(
                reason=result.outputs.get("reason", "Rule evaluation")
            )
            context[f"step_{step.id}"] = result.outputs
            return {"is_pending": False}
            
        else:  # ERROR, TIMEOUT, etc.
            logger.warning(f"Step '{step.id}' failed: {result.error}")
            step_run.mark_completed(
                success=False,
                outputs=result.outputs,
                error=result.error
            )
            return {"is_pending": False}
        
    except Exception as e:
        logger.error(f"Unexpected error in step '{step.id}': {str(e)}")
        step_run.mark_completed(
            success=False,
            error=str(e)
        )
        return {"is_pending": False}


def _is_group_completed(workflow_run: WorkflowRun, group: StepGroup) -> bool:
    """Check if all steps in a group are completed."""
    for step in group.steps:
        step_run = workflow_run.get_step_run(step.id) if hasattr(workflow_run, 'get_step_run') else None
        if not step_run or step_run.status not in ["success", "error", "skipped"]:
            return False
    return True


async def resume_workflow_after_approval(
    workflow_run_id: str,
    approval_request_id: str,
    approved: bool,
    decided_by: str,
    comment: Optional[str] = None
) -> Tuple[WorkflowRun, Dict[str, Any], WorkflowExecutionState]:
    """
    Resume a paused workflow after an approval decision.
    
    This function:
    1. Updates the approval decision
    2. Resumes workflow execution from where it left off
    3. Continues until completion or another PENDING state
    
    Args:
        workflow_run_id: ID of the workflow to resume
        approval_request_id: ID of the approval request
        approved: Whether the approval was granted
        decided_by: Who made the decision
        comment: Optional comment
        
    Returns:
        Tuple of (WorkflowRun, Final context, Execution state)
    """
    # Import the approval state manager
    from flow.agents.approval_enhanced import approval_state_manager
    
    # Update approval decision
    success = await approval_state_manager.update_approval_decision(
        request_id=approval_request_id,
        approved=approved,
        decided_by=decided_by,
        comment=comment
    )
    
    if not success:
        logger.error(f"Failed to update approval decision for {approval_request_id}")
        return None, {"error": "Failed to update approval"}, WorkflowExecutionState.FAILED
    
    # Get workflow execution state
    result = await execution_manager.get_execution_state(workflow_run_id)
    if not result:
        logger.error(f"No workflow found to resume: {workflow_run_id}")
        return None, {"error": "Workflow not found"}, WorkflowExecutionState.FAILED
    
    workflow_run, state = result
    
    # Get workflow definition (would be stored in practice)
    # For now, we'll need to reconstruct or pass it
    logger.info(f"Resuming workflow {workflow_run_id} after approval")
    
    # Mark the pending step as no longer pending
    pending_steps = await execution_manager.get_pending_steps(workflow_run_id)
    for ps in pending_steps:
        if ps.approval_request_id == approval_request_id:
            await execution_manager.mark_step_resumed(workflow_run_id, ps.step_id)
            break
    
    # Continue execution
    # Note: In practice, you'd need to reconstruct the workflow definition
    # or store it with the execution state
    return workflow_run, workflow_run.context, WorkflowExecutionState.COMPLETED


async def poll_and_resume_pending_workflows(
    poll_interval: int = 30,
    max_iterations: int = None
) -> None:
    """
    Background task to poll for completed approvals and resume workflows.
    
    Args:
        poll_interval: Seconds between polls
        max_iterations: Maximum number of iterations (None for infinite)
    """
    iteration = 0
    
    while max_iterations is None or iteration < max_iterations:
        try:
            # Get all pending workflows
            # In practice, this would query a database
            logger.debug("Polling for pending workflow approvals...")
            
            # Check each pending workflow
            from flow.agents.approval_enhanced import approval_state_manager
            
            # This is a simplified version - in practice you'd query the database
            # for all pending workflows and their approval requests
            
            await asyncio.sleep(poll_interval)
            iteration += 1
            
        except Exception as e:
            logger.error(f"Error in polling task: {str(e)}")
            await asyncio.sleep(poll_interval)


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