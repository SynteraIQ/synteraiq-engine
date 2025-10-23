"""
Enhanced Conductor workflow for orchestrating complex workflow executions.

This workflow manages the execution of workflow definitions with:
- Step groups (sequential and parallel execution)
- Child workflows for step execution
- Database status tracking via activities
- Comprehensive error handling and retry policies
- Progress monitoring and cancellation support
"""
from dataclasses import dataclass, field
from typing import Dict, Any, List, Optional
from datetime import timedelta
from enum import Enum
import logging
import uuid

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.workflow import (
    ActivityConfig,
    ChildWorkflowConfig,
    ParentClosePolicy
)

logger = logging.getLogger(__name__)


class StepStatus(Enum):
    """Step execution status."""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    SKIPPED = "skipped"


class GroupExecutionMode(Enum):
    """Step group execution mode."""
    SEQUENTIAL = "sequential"
    PARALLEL = "parallel"


@dataclass
class StepDefinition:
    """Definition of a workflow step."""
    id: str
    name: str
    type: str  # task, approval, notification, etc.
    uses: Optional[str] = None  # Agent type to use
    inputs: Dict[str, Any] = field(default_factory=dict)
    outputs: Dict[str, Any] = field(default_factory=dict)
    rules: Optional[List[Dict[str, Any]]] = None
    timeout_minutes: int = 60
    retry_attempts: int = 3
    critical: bool = True  # If true, failure stops workflow


@dataclass
class StepGroup:
    """Group of steps to execute together."""
    id: str
    name: str
    mode: GroupExecutionMode
    steps: List[StepDefinition]
    continue_on_failure: bool = False


@dataclass
class WorkflowDefinition:
    """Complete workflow definition."""
    id: str
    name: str
    version: str
    description: str
    groups: List[StepGroup]
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ConductorInput:
    """Input for Conductor workflow."""
    workflow_definition: Dict[str, Any]  # WorkflowDefinition as dict
    context: Dict[str, Any]  # Execution context with inputs
    workflow_run_id: Optional[str] = None  # Optional pre-assigned ID
    account_id: Optional[str] = None
    user_id: Optional[str] = None


@dataclass
class ConductorResult:
    """Result of Conductor workflow execution."""
    workflow_run_id: str
    status: str  # completed, failed, cancelled
    completed_groups: int
    total_groups: int
    completed_steps: int
    total_steps: int
    outputs: Dict[str, Any]
    errors: List[str] = field(default_factory=list)
    started_at: str = ""
    completed_at: str = ""
    duration_seconds: float = 0.0


@dataclass
class StepResult:
    """Result from step execution."""
    step_id: str
    status: StepStatus
    outputs: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None


@workflow.defn
class StepWorkflow:
    """
    Child workflow for executing individual steps.
    
    This allows better isolation and parallel execution of steps.
    """
    
    @workflow.run
    async def run(
        self,
        step: Dict[str, Any],
        context: Dict[str, Any],
        workflow_run_id: str
    ) -> StepResult:
        """
        Execute a single step as a child workflow.
        
        Args:
            step: Step definition
            context: Execution context
            workflow_run_id: Parent workflow run ID
            
        Returns:
            StepResult with execution outcome
        """
        step_id = step.get("id", "unknown")
        workflow.logger.info(f"[StepWorkflow] Executing step {step_id}")
        
        # Configure activity options with step-specific timeout
        timeout_minutes = step.get("timeout_minutes", 60)
        retry_attempts = step.get("retry_attempts", 3)
        
        activity_options = ActivityConfig(
            start_to_close_timeout=timedelta(minutes=timeout_minutes),
            schedule_to_close_timeout=timedelta(minutes=timeout_minutes * 2),
            retry_policy=RetryPolicy(
                initial_interval=timedelta(seconds=2),
                maximum_interval=timedelta(minutes=1),
                maximum_attempts=retry_attempts,
                backoff_coefficient=2.0,
                non_retryable_error_types=["ValueError", "ValidationError"]
            )
        )
        
        try:
            # Update step status to RUNNING
            await workflow.execute_activity(
                "update_step_status_activity",
                args=[workflow_run_id, step_id, StepStatus.RUNNING.value, {}],
                **activity_options.__dict__
            )
            
            # Execute the step via activity
            result = await workflow.execute_activity(
                "execute_step_activity",
                args=[step, context, {}],
                **activity_options.__dict__
            )
            
            # Update step status to COMPLETED
            await workflow.execute_activity(
                "update_step_status_activity",
                args=[workflow_run_id, step_id, StepStatus.COMPLETED.value, result],
                **activity_options.__dict__
            )
            
            return StepResult(
                step_id=step_id,
                status=StepStatus.COMPLETED,
                outputs=result.get("outputs", {}),
                error=None
            )
            
        except Exception as e:
            error_msg = str(e)
            workflow.logger.error(f"[StepWorkflow] Step {step_id} failed: {error_msg}")
            
            # Update step status to FAILED
            await workflow.execute_activity(
                "update_step_status_activity",
                args=[workflow_run_id, step_id, StepStatus.FAILED.value, {"error": error_msg}],
                **activity_options.__dict__
            )
            
            return StepResult(
                step_id=step_id,
                status=StepStatus.FAILED,
                outputs={},
                error=error_msg
            )


@workflow.defn
class ConductorWorkflow:
    """
    Enhanced Conductor workflow that orchestrates complex workflow executions.
    
    Features:
    1. Processes workflow definitions with step groups
    2. Executes steps via child workflows for better isolation
    3. Supports parallel and sequential execution modes
    4. Updates database status via activities
    5. Comprehensive error handling and retry policies
    6. Progress tracking and cancellation support
    """
    
    def __init__(self):
        """Initialize workflow state."""
        self.workflow_run_id = ""
        self.current_group_index = 0
        self.completed_groups = []
        self.completed_steps = []
        self.failed_steps = []
        self.outputs = {}
        self.is_cancelled = False
        self.is_paused = False
        self.pause_data = {}
        self.start_time = None
    
    @workflow.run
    async def run(self, input_data: ConductorInput) -> ConductorResult:
        """
        Execute the workflow based on definition.
        
        Args:
            input_data: Conductor input with workflow definition and context
            
        Returns:
            ConductorResult with execution status and outputs
        """
        self.start_time = workflow.now()
        self.workflow_run_id = input_data.workflow_run_id or str(uuid.uuid4())
        
        workflow.logger.info(
            f"[Conductor] Starting workflow {self.workflow_run_id} "
            f"with definition: {input_data.workflow_definition.get('name', 'unknown')}"
        )
        
        # Parse workflow definition
        workflow_def = self._parse_workflow_definition(input_data.workflow_definition)
        
        # Configure default activity options
        default_activity_options = ActivityConfig(
            start_to_close_timeout=timedelta(minutes=5),
            schedule_to_close_timeout=timedelta(minutes=10),
            retry_policy=RetryPolicy(
                initial_interval=timedelta(seconds=1),
                maximum_interval=timedelta(seconds=30),
                maximum_attempts=3,
                backoff_coefficient=2.0
            )
        )
        
        # Initialize workflow run in database
        await self._initialize_workflow_run(
            workflow_def,
            input_data.context,
            input_data.account_id,
            input_data.user_id,
            default_activity_options
        )
        
        try:
            # Process each step group
            for group_index, group in enumerate(workflow_def.groups):
                # Check for cancellation
                if self.is_cancelled:
                    workflow.logger.info(f"[Conductor] Workflow cancelled at group {group.id}")
                    break
                
                # Wait while workflow is paused
                while self.is_paused:
                    workflow.logger.info(f"[Conductor] Workflow paused at group {group.id}")
                    await workflow.sleep(timedelta(seconds=5))  # Check every 5 seconds
                    if self.is_cancelled:
                        break
                
                self.current_group_index = group_index
                workflow.logger.info(
                    f"[Conductor] Processing group {group.id} ({group.mode.value} mode)"
                )
                
                # Execute group based on mode
                if group.mode == GroupExecutionMode.PARALLEL:
                    group_results = await self._execute_parallel_group(
                        group,
                        input_data.context,
                        self.workflow_run_id
                    )
                else:  # SEQUENTIAL
                    group_results = await self._execute_sequential_group(
                        group,
                        input_data.context,
                        self.workflow_run_id
                    )
                
                # Process group results
                group_failed = self._process_group_results(group, group_results)
                
                if group_failed and not group.continue_on_failure:
                    workflow.logger.error(
                        f"[Conductor] Group {group.id} failed and continue_on_failure=False"
                    )
                    break
                
                self.completed_groups.append(group.id)
            
            # Determine final status
            final_status = self._determine_final_status(workflow_def)
            
            # Update workflow run status in database
            await self._finalize_workflow_run(final_status, default_activity_options)
            
            # Calculate duration
            duration = (workflow.now() - self.start_time).total_seconds()
            
            return ConductorResult(
                workflow_run_id=self.workflow_run_id,
                status=final_status,
                completed_groups=len(self.completed_groups),
                total_groups=len(workflow_def.groups),
                completed_steps=len(self.completed_steps),
                total_steps=sum(len(g.steps) for g in workflow_def.groups),
                outputs=self.outputs,
                errors=self.failed_steps,
                started_at=self.start_time.isoformat(),
                completed_at=workflow.now().isoformat(),
                duration_seconds=duration
            )
            
        except Exception as e:
            workflow.logger.error(f"[Conductor] Workflow failed with error: {str(e)}")
            
            # Update workflow status to failed
            await self._finalize_workflow_run("failed", default_activity_options)
            
            duration = (workflow.now() - self.start_time).total_seconds()
            
            return ConductorResult(
                workflow_run_id=self.workflow_run_id,
                status="failed",
                completed_groups=len(self.completed_groups),
                total_groups=len(workflow_def.groups),
                completed_steps=len(self.completed_steps),
                total_steps=sum(len(g.steps) for g in workflow_def.groups),
                outputs=self.outputs,
                errors=self.failed_steps + [str(e)],
                started_at=self.start_time.isoformat(),
                completed_at=workflow.now().isoformat(),
                duration_seconds=duration
            )
    
    def _parse_workflow_definition(self, definition: Dict[str, Any]) -> WorkflowDefinition:
        """Parse workflow definition from dictionary."""
        groups = []
        for group_data in definition.get("groups", []):
            steps = []
            for step_data in group_data.get("steps", []):
                steps.append(StepDefinition(**step_data))
            
            groups.append(StepGroup(
                id=group_data.get("id"),
                name=group_data.get("name"),
                mode=GroupExecutionMode(group_data.get("mode", "sequential")),
                steps=steps,
                continue_on_failure=group_data.get("continue_on_failure", False)
            ))
        
        return WorkflowDefinition(
            id=definition.get("id", "unknown"),
            name=definition.get("name", "Unnamed Workflow"),
            version=definition.get("version", "1.0"),
            description=definition.get("description", ""),
            groups=groups,
            metadata=definition.get("metadata", {})
        )
    
    async def _initialize_workflow_run(
        self,
        workflow_def: WorkflowDefinition,
        context: Dict[str, Any],
        account_id: Optional[str],
        user_id: Optional[str],
        activity_options: ActivityConfig
    ):
        """Initialize workflow run in database."""
        # Handle both ActivityConfig objects and dicts (after serialization)
        options_dict = activity_options.__dict__ if hasattr(activity_options, '__dict__') else activity_options

        # Prepare workflow definition dict for activity
        workflow_definition_dict = {
            "id": workflow_def.id,
            "name": workflow_def.name,
            "version": workflow_def.version,
            "description": workflow_def.description,
            "metadata": workflow_def.metadata
        }

        await workflow.execute_activity(
            "create_workflow_run_activity",
            args=[
                workflow_definition_dict,
                context,
                self.workflow_run_id
            ],
            **options_dict
        )
    
    async def _finalize_workflow_run(
        self,
        status: str,
        activity_options: ActivityConfig
    ):
        """Finalize workflow run in database."""
        # Handle both ActivityConfig objects and dicts (after serialization)
        options_dict = activity_options.__dict__ if hasattr(activity_options, '__dict__') else activity_options

        await workflow.execute_activity(
            "update_workflow_run_status_activity",
            args=[
                self.workflow_run_id,
                status,
                {
                    "completed_steps": len(self.completed_steps),
                    "failed_steps": len(self.failed_steps),
                    "outputs": self.outputs
                }
            ],
            **options_dict
        )
    
    async def _execute_parallel_group(
        self,
        group: StepGroup,
        context: Dict[str, Any],
        workflow_run_id: str
    ) -> List[StepResult]:
        """
        Execute all steps in a group in parallel using child workflows.
        
        Args:
            group: Step group to execute
            context: Execution context
            workflow_run_id: Parent workflow run ID
            
        Returns:
            List of step results
        """
        workflow.logger.info(f"[Conductor] Executing {len(group.steps)} steps in parallel")
        
        # Configure child workflow options
        child_options = ChildWorkflowConfig(
            parent_close_policy=ParentClosePolicy.TERMINATE,
            retry_policy=RetryPolicy(
                maximum_attempts=1  # Let the child workflow handle its own retries
            )
        )
        
        # Start all child workflows
        child_handles = []
        for step in group.steps:
            step_dict = {
                "id": step.id,
                "name": step.name,
                "type": step.type,
                "uses": step.uses,
                "inputs": step.inputs,
                "rules": step.rules,
                "timeout_minutes": step.timeout_minutes,
                "retry_attempts": step.retry_attempts,
                "critical": step.critical
            }
            
            # Merge step inputs with context
            step_context = {**context, **step.inputs}
            
            # Start child workflow
            handle = await workflow.start_child_workflow(
                StepWorkflow.run,
                args=[step_dict, step_context, workflow_run_id],
                id=f"{workflow_run_id}-step-{step.id}",
                **child_options.__dict__
            )
            child_handles.append(handle)
        
        # Wait for all child workflows to complete
        results = []
        for handle in child_handles:
            try:
                result = await handle
                results.append(result)
            except Exception as e:
                workflow.logger.error(f"[Conductor] Child workflow failed: {str(e)}")
                # Create a failed result
                results.append(StepResult(
                    step_id="unknown",
                    status=StepStatus.FAILED,
                    error=str(e)
                ))
        
        return results
    
    async def _execute_sequential_group(
        self,
        group: StepGroup,
        context: Dict[str, Any],
        workflow_run_id: str
    ) -> List[StepResult]:
        """
        Execute steps in a group sequentially using child workflows.
        
        Args:
            group: Step group to execute
            context: Execution context
            workflow_run_id: Parent workflow run ID
            
        Returns:
            List of step results
        """
        workflow.logger.info(f"[Conductor] Executing {len(group.steps)} steps sequentially")
        
        results = []
        accumulated_context = dict(context)
        
        for step in group.steps:
            if self.is_cancelled:
                workflow.logger.info(f"[Conductor] Skipping step {step.id} due to cancellation")
                results.append(StepResult(
                    step_id=step.id,
                    status=StepStatus.CANCELLED
                ))
                continue
            
            step_dict = {
                "id": step.id,
                "name": step.name,
                "type": step.type,
                "uses": step.uses,
                "inputs": step.inputs,
                "rules": step.rules,
                "timeout_minutes": step.timeout_minutes,
                "retry_attempts": step.retry_attempts,
                "critical": step.critical
            }
            
            # Merge accumulated context with step inputs
            step_context = {**accumulated_context, **step.inputs}
            
            # Configure child workflow options
            child_options = ChildWorkflowConfig(
                parent_close_policy=ParentClosePolicy.TERMINATE,
                retry_policy=RetryPolicy(
                    maximum_attempts=1
                )
            )
            
            try:
                # Execute step via child workflow
                result = await workflow.execute_child_workflow(
                    StepWorkflow.run,
                    args=[step_dict, step_context, workflow_run_id],
                    id=f"{workflow_run_id}-step-{step.id}",
                    **child_options.__dict__
                )
                
                results.append(result)
                
                # Add step outputs to accumulated context for next steps
                if result.status == StepStatus.COMPLETED:
                    accumulated_context.update(result.outputs)
                
                # Stop if critical step failed
                if result.status == StepStatus.FAILED and step.critical:
                    workflow.logger.error(
                        f"[Conductor] Critical step {step.id} failed, stopping group execution"
                    )
                    break
                    
            except Exception as e:
                workflow.logger.error(f"[Conductor] Step {step.id} execution failed: {str(e)}")
                result = StepResult(
                    step_id=step.id,
                    status=StepStatus.FAILED,
                    error=str(e)
                )
                results.append(result)
                
                if step.critical:
                    break
        
        return results
    
    def _process_group_results(
        self,
        group: StepGroup,
        results: List[StepResult]
    ) -> bool:
        """
        Process results from group execution.
        
        Args:
            group: The executed group
            results: Step execution results
            
        Returns:
            True if group failed, False otherwise
        """
        group_failed = False
        
        for result in results:
            if result.status == StepStatus.COMPLETED:
                self.completed_steps.append(result.step_id)
                self.outputs[result.step_id] = result.outputs
            elif result.status == StepStatus.FAILED:
                self.failed_steps.append(f"{result.step_id}: {result.error}")
                group_failed = True
        
        workflow.logger.info(
            f"[Conductor] Group {group.id} completed: "
            f"{len([r for r in results if r.status == StepStatus.COMPLETED])}/{len(results)} steps succeeded"
        )
        
        return group_failed
    
    def _determine_final_status(self, workflow_def: WorkflowDefinition) -> str:
        """Determine final workflow status."""
        if self.is_cancelled:
            return "cancelled"
        elif len(self.completed_groups) < len(workflow_def.groups):
            return "failed"
        elif self.failed_steps:
            return "completed_with_errors"
        else:
            return "completed"
    
    @workflow.signal
    async def cancel(self):
        """Signal to cancel the workflow."""
        workflow.logger.info("[Conductor] Workflow cancellation requested")
        self.is_cancelled = True
    
    @workflow.signal
    async def approval_decision(self, decision_data: Dict[str, Any]):
        """
        Handle approval decision signal from external systems.
        
        Args:
            decision_data: Dict containing:
                - step_id: ID of the step being approved/rejected
                - decision: "approved" or "rejected"
                - user_id: ID of the user making the decision
                - comment: Optional comment/reason
                - timestamp: When the decision was made
        """
        workflow.logger.info(
            f"[Conductor] Received approval decision signal: {decision_data}"
        )
        
        # Store the decision for processing by the approval step
        step_id = decision_data.get("step_id")
        if step_id:
            if not hasattr(self, "approval_decisions"):
                self.approval_decisions = {}
            self.approval_decisions[step_id] = decision_data
            
            # Update workflow outputs with approval decision
            self.outputs[f"approval_{step_id}"] = {
                "decision": decision_data.get("decision"),
                "user_id": decision_data.get("user_id"),
                "comment": decision_data.get("comment"),
                "timestamp": decision_data.get("timestamp")
            }
    
    @workflow.signal
    async def pause(self, pause_data: Dict[str, Any]):
        """
        Handle pause signal to temporarily halt workflow execution.
        
        Args:
            pause_data: Dict containing:
                - user_id: ID of the user pausing the workflow
                - reason: Optional reason for pausing
                - timestamp: When the pause was initiated
        """
        workflow.logger.info(
            f"[Conductor] Received pause signal: {pause_data}"
        )
        
        self.is_paused = True
        self.pause_data = pause_data
        
        # Update workflow outputs with pause information
        self.outputs["workflow_paused"] = {
            "paused": True,
            "user_id": pause_data.get("user_id"),
            "reason": pause_data.get("reason"),
            "timestamp": pause_data.get("timestamp")
        }
    
    @workflow.signal
    async def resume(self, resume_data: Dict[str, Any]):
        """
        Handle resume signal to continue workflow execution after pause.
        
        Args:
            resume_data: Dict containing:
                - user_id: ID of the user resuming the workflow
                - reason: Optional reason for resuming
                - timestamp: When the resume was initiated
        """
        workflow.logger.info(
            f"[Conductor] Received resume signal: {resume_data}"
        )
        
        self.is_paused = False
        
        # Update workflow outputs with resume information
        self.outputs["workflow_resumed"] = {
            "resumed": True,
            "user_id": resume_data.get("user_id"),
            "reason": resume_data.get("reason"),
            "timestamp": resume_data.get("timestamp"),
            "pause_duration": None  # Could calculate duration if needed
        }
    
    @workflow.query
    def get_progress(self) -> Dict[str, Any]:
        """Query current workflow progress."""
        return {
            "workflow_run_id": self.workflow_run_id,
            "current_group_index": self.current_group_index,
            "completed_groups": self.completed_groups,
            "completed_steps": self.completed_steps,
            "failed_steps": self.failed_steps,
            "is_cancelled": self.is_cancelled,
            "is_paused": self.is_paused,
            "pause_data": self.pause_data,
            "outputs": self.outputs
        }
    
    @workflow.query
    def get_status(self) -> str:
        """Query current workflow status."""
        if self.is_cancelled:
            return "cancelled"
        elif self.is_paused:
            return "paused"
        elif self.failed_steps:
            return "running_with_errors"
        else:
            return "running"


# Legacy aliases for backward compatibility
WorkflowInput = ConductorInput
WorkflowResult = ConductorResult