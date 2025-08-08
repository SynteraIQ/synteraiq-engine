"""
GroupWorkflow for executing step groups.

This workflow provides a clean abstraction for executing groups of steps
either sequentially or in parallel, using StepWorkflow for individual steps.
"""
from dataclasses import dataclass, field
from typing import Dict, Any, List, Optional
from datetime import timedelta
from enum import Enum
import logging

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.workflow import (
    ChildWorkflowOptions,
    ParentClosePolicy
)

from flow.temporal.workflows.step_workflow import (
    StepWorkflow,
    StepInput,
    StepResult,
    StepStatus
)

logger = logging.getLogger(__name__)


class GroupExecutionMode(Enum):
    """Execution mode for step groups."""
    SEQUENTIAL = "sequential"
    PARALLEL = "parallel"


@dataclass
class StepDefinition:
    """Definition of a step within a group."""
    id: str
    name: str
    type: str  # task, approval, notification
    agent_type: Optional[str] = None
    inputs: Dict[str, Any] = field(default_factory=dict)
    rules: Optional[List[Dict[str, Any]]] = None
    timeout_minutes: int = 60
    retry_attempts: int = 3
    critical: bool = True  # If true, failure stops group execution (sequential only)
    skip_on_rule_failure: bool = False


@dataclass
class GroupInput:
    """Input for GroupWorkflow execution."""
    group_id: str
    group_name: str
    mode: GroupExecutionMode
    steps: List[StepDefinition]
    context: Dict[str, Any] = field(default_factory=dict)
    workflow_run_id: Optional[str] = None
    continue_on_failure: bool = False  # For parallel mode
    accumulate_outputs: bool = True  # Whether to pass outputs between sequential steps


@dataclass
class GroupResult:
    """Result from GroupWorkflow execution."""
    group_id: str
    group_name: str
    mode: GroupExecutionMode
    total_steps: int
    completed_steps: int
    failed_steps: int
    skipped_steps: int
    step_results: List[StepResult]
    accumulated_outputs: Dict[str, Any] = field(default_factory=dict)
    duration_seconds: float = 0.0
    status: str = "completed"  # completed, failed, partial


@workflow.defn
class GroupWorkflow:
    """
    Workflow for executing a group of steps.
    
    This workflow:
    1. Takes a group of step definitions
    2. Executes them according to the specified mode (sequential/parallel)
    3. Uses StepWorkflow as child workflows for each step
    4. Handles output accumulation for sequential execution
    5. Returns consolidated results
    """
    
    @workflow.run
    async def run(self, input_data: GroupInput) -> GroupResult:
        """
        Execute a group of steps.
        
        Args:
            input_data: Group execution configuration
            
        Returns:
            GroupResult with all step results
        """
        start_time = workflow.now()
        
        workflow.logger.info(
            f"[GroupWorkflow] Starting group '{input_data.group_name}' "
            f"with {len(input_data.steps)} steps in {input_data.mode.value} mode"
        )
        
        # Execute based on mode
        if input_data.mode == GroupExecutionMode.PARALLEL:
            step_results = await self._execute_parallel(input_data)
        else:  # SEQUENTIAL
            step_results = await self._execute_sequential(input_data)
        
        # Calculate statistics
        completed = sum(1 for r in step_results if r.status == StepStatus.COMPLETED)
        failed = sum(1 for r in step_results if r.status == StepStatus.FAILED)
        skipped = sum(1 for r in step_results if r.status == StepStatus.SKIPPED)
        
        # Determine overall status
        if failed > 0 and not input_data.continue_on_failure:
            status = "failed"
        elif completed == len(step_results):
            status = "completed"
        elif completed > 0:
            status = "partial"
        else:
            status = "failed"
        
        # Collect accumulated outputs
        accumulated_outputs = {}
        if input_data.accumulate_outputs:
            for result in step_results:
                if result.status == StepStatus.COMPLETED:
                    accumulated_outputs[result.step_id] = result.outputs
        
        duration = (workflow.now() - start_time).total_seconds()
        
        workflow.logger.info(
            f"[GroupWorkflow] Group '{input_data.group_name}' completed: "
            f"{completed}/{len(step_results)} succeeded, {failed} failed, {skipped} skipped"
        )
        
        return GroupResult(
            group_id=input_data.group_id,
            group_name=input_data.group_name,
            mode=input_data.mode,
            total_steps=len(input_data.steps),
            completed_steps=completed,
            failed_steps=failed,
            skipped_steps=skipped,
            step_results=step_results,
            accumulated_outputs=accumulated_outputs,
            duration_seconds=duration,
            status=status
        )
    
    async def _execute_parallel(self, input_data: GroupInput) -> List[StepResult]:
        """
        Execute all steps in parallel.
        
        Args:
            input_data: Group input configuration
            
        Returns:
            List of step results
        """
        workflow.logger.info(
            f"[GroupWorkflow] Executing {len(input_data.steps)} steps in parallel"
        )
        
        # Configure child workflow options
        child_options = ChildWorkflowOptions(
            parent_close_policy=ParentClosePolicy.TERMINATE,
            retry_policy=RetryPolicy(
                maximum_attempts=1  # Let StepWorkflow handle its own retries
            )
        )
        
        # Start all child workflows
        child_handles = []
        for step_def in input_data.steps:
            # Convert StepDefinition to StepInput
            step_input = self._create_step_input(step_def, input_data)
            
            # Generate unique workflow ID
            workflow_id = f"{input_data.workflow_run_id or 'group'}-{input_data.group_id}-{step_def.id}"
            
            # Start child workflow
            handle = await workflow.start_child_workflow(
                StepWorkflow.run,
                step_input,
                id=workflow_id,
                **child_options.__dict__
            )
            
            child_handles.append((step_def, handle))
        
        # Wait for all child workflows
        results = []
        for step_def, handle in child_handles:
            try:
                result = await handle
                results.append(result)
                
                workflow.logger.debug(
                    f"[GroupWorkflow] Step '{step_def.name}' completed with status: {result.status}"
                )
                
            except Exception as e:
                # Create error result
                workflow.logger.error(
                    f"[GroupWorkflow] Step '{step_def.name}' failed: {str(e)}"
                )
                
                results.append(StepResult(
                    step_id=step_def.id,
                    step_name=step_def.name,
                    status=StepStatus.FAILED,
                    error=str(e),
                    error_type="ChildWorkflowError"
                ))
                
                # Stop if continue_on_failure is False
                if not input_data.continue_on_failure:
                    workflow.logger.warning(
                        f"[GroupWorkflow] Stopping parallel execution due to failure "
                        f"(continue_on_failure=False)"
                    )
                    # Cancel remaining workflows
                    for _, remaining_handle in child_handles[len(results):]:
                        try:
                            await remaining_handle.cancel()
                        except:
                            pass
                    
                    # Add cancelled results for remaining steps
                    for remaining_step, _ in child_handles[len(results):]:
                        results.append(StepResult(
                            step_id=remaining_step.id,
                            step_name=remaining_step.name,
                            status=StepStatus.SKIPPED,
                            skipped_reason="Previous step failed"
                        ))
                    break
        
        return results
    
    async def _execute_sequential(self, input_data: GroupInput) -> List[StepResult]:
        """
        Execute steps sequentially, optionally accumulating outputs.
        
        Args:
            input_data: Group input configuration
            
        Returns:
            List of step results
        """
        workflow.logger.info(
            f"[GroupWorkflow] Executing {len(input_data.steps)} steps sequentially"
        )
        
        results = []
        accumulated_context = dict(input_data.context)
        
        # Configure child workflow options
        child_options = ChildWorkflowOptions(
            parent_close_policy=ParentClosePolicy.TERMINATE,
            retry_policy=RetryPolicy(
                maximum_attempts=1
            )
        )
        
        for step_def in input_data.steps:
            # Check if we should continue
            if results and results[-1].status == StepStatus.FAILED and step_def.critical:
                workflow.logger.warning(
                    f"[GroupWorkflow] Skipping step '{step_def.name}' due to critical failure"
                )
                
                # Add skipped result
                results.append(StepResult(
                    step_id=step_def.id,
                    step_name=step_def.name,
                    status=StepStatus.SKIPPED,
                    skipped_reason="Previous critical step failed"
                ))
                continue
            
            # Create step input with accumulated context
            step_input = self._create_step_input(
                step_def,
                input_data,
                accumulated_context if input_data.accumulate_outputs else input_data.context
            )
            
            # Generate workflow ID
            workflow_id = f"{input_data.workflow_run_id or 'group'}-{input_data.group_id}-{step_def.id}"
            
            try:
                # Execute step
                result = await workflow.execute_child_workflow(
                    StepWorkflow.run,
                    step_input,
                    id=workflow_id,
                    **child_options.__dict__
                )
                
                results.append(result)
                
                workflow.logger.debug(
                    f"[GroupWorkflow] Step '{step_def.name}' completed with status: {result.status}"
                )
                
                # Accumulate outputs for next step
                if input_data.accumulate_outputs and result.status == StepStatus.COMPLETED:
                    accumulated_context.update(result.outputs)
                    workflow.logger.debug(
                        f"[GroupWorkflow] Added {len(result.outputs)} outputs to context"
                    )
                
                # Stop on critical failure
                if result.status == StepStatus.FAILED and step_def.critical:
                    workflow.logger.error(
                        f"[GroupWorkflow] Critical step '{step_def.name}' failed, stopping execution"
                    )
                    
                    # Skip remaining steps
                    for remaining_step in input_data.steps[len(results):]:
                        results.append(StepResult(
                            step_id=remaining_step.id,
                            step_name=remaining_step.name,
                            status=StepStatus.SKIPPED,
                            skipped_reason="Critical step failed"
                        ))
                    break
                    
            except Exception as e:
                workflow.logger.error(
                    f"[GroupWorkflow] Step '{step_def.name}' execution failed: {str(e)}"
                )
                
                # Create error result
                result = StepResult(
                    step_id=step_def.id,
                    step_name=step_def.name,
                    status=StepStatus.FAILED,
                    error=str(e),
                    error_type="ChildWorkflowError"
                )
                results.append(result)
                
                # Stop on critical failure
                if step_def.critical:
                    # Skip remaining
                    for remaining_step in input_data.steps[len(results):]:
                        results.append(StepResult(
                            step_id=remaining_step.id,
                            step_name=remaining_step.name,
                            status=StepStatus.SKIPPED,
                            skipped_reason="Critical step failed"
                        ))
                    break
        
        return results
    
    def _create_step_input(
        self,
        step_def: StepDefinition,
        group_input: GroupInput,
        context: Optional[Dict[str, Any]] = None
    ) -> StepInput:
        """
        Convert StepDefinition to StepInput.
        
        Args:
            step_def: Step definition
            group_input: Group input data
            context: Optional context override
            
        Returns:
            StepInput for StepWorkflow
        """
        return StepInput(
            step_id=step_def.id,
            step_name=step_def.name,
            step_type=step_def.type,
            agent_type=step_def.agent_type,
            inputs=step_def.inputs,
            context=context or group_input.context,
            rules=step_def.rules,
            timeout_minutes=step_def.timeout_minutes,
            retry_attempts=step_def.retry_attempts,
            critical=step_def.critical,
            skip_on_rule_failure=step_def.skip_on_rule_failure,
            workflow_run_id=group_input.workflow_run_id
        )


@workflow.defn
class SimpleGroupWorkflow:
    """
    Simplified version for basic group execution.
    
    Just executes steps without complex error handling or output accumulation.
    """
    
    @workflow.run
    async def run(
        self,
        steps: List[Dict[str, Any]],
        context: Dict[str, Any],
        mode: str = "sequential"
    ) -> List[StepResult]:
        """
        Execute a simple group of steps.
        
        Args:
            steps: List of step configurations
            context: Execution context
            mode: "sequential" or "parallel"
            
        Returns:
            List of step results
        """
        workflow.logger.info(f"[SimpleGroupWorkflow] Executing {len(steps)} steps")
        
        results = []
        
        if mode == "parallel":
            # Start all in parallel
            handles = []
            for step in steps:
                handle = await workflow.start_child_workflow(
                    StepWorkflow.run,
                    StepInput(
                        step_id=step.get("id", "unknown"),
                        step_name=step.get("name", ""),
                        step_type=step.get("type", "task"),
                        context=context
                    ),
                    id=f"simple-step-{step.get('id', 'unknown')}"
                )
                handles.append(handle)
            
            # Collect results
            for handle in handles:
                try:
                    result = await handle
                    results.append(result)
                except Exception as e:
                    results.append(StepResult(
                        step_id="unknown",
                        step_name="",
                        status=StepStatus.FAILED,
                        error=str(e)
                    ))
        else:
            # Execute sequentially
            for step in steps:
                try:
                    result = await workflow.execute_child_workflow(
                        StepWorkflow.run,
                        StepInput(
                            step_id=step.get("id", "unknown"),
                            step_name=step.get("name", ""),
                            step_type=step.get("type", "task"),
                            context=context
                        ),
                        id=f"simple-step-{step.get('id', 'unknown')}"
                    )
                    results.append(result)
                except Exception as e:
                    results.append(StepResult(
                        step_id=step.get("id", "unknown"),
                        step_name=step.get("name", ""),
                        status=StepStatus.FAILED,
                        error=str(e)
                    ))
        
        return results