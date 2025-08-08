"""
Enhanced StepWorkflow for production-safe step execution.

This child workflow executes individual steps with:
- Agent registry integration
- Rule engine for conditional execution
- Comprehensive error handling and retries
- Timeout management
- Status tracking
"""
from dataclasses import dataclass, field
from typing import Dict, Any, Optional, List
from datetime import timedelta
from enum import Enum
import logging
import traceback

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.workflow import ActivityOptions
from temporalio.exceptions import ActivityError, ApplicationError

logger = logging.getLogger(__name__)


class StepStatus(Enum):
    """Step execution status."""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"
    TIMEOUT = "timeout"


@dataclass
class StepInput:
    """Input for step execution."""
    step_id: str
    step_name: str
    step_type: str  # task, approval, notification, etc.
    agent_type: Optional[str] = None  # Agent to use from registry
    inputs: Dict[str, Any] = field(default_factory=dict)
    context: Dict[str, Any] = field(default_factory=dict)
    rules: Optional[List[Dict[str, Any]]] = None
    timeout_minutes: int = 60
    retry_attempts: int = 3
    retry_backoff_seconds: int = 2
    critical: bool = True
    workflow_run_id: Optional[str] = None
    skip_on_rule_failure: bool = False


@dataclass
class StepResult:
    """Result from step execution."""
    step_id: str
    step_name: str
    status: StepStatus
    outputs: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None
    error_type: Optional[str] = None
    skipped_reason: Optional[str] = None
    duration_seconds: float = 0.0
    retry_count: int = 0


@workflow.defn
class StepWorkflow:
    """
    Enhanced child workflow for executing individual steps.
    
    This workflow provides production-safe step execution with:
    1. Rule evaluation for conditional execution
    2. Agent registry integration
    3. Retry handling with exponential backoff
    4. Timeout management
    5. Comprehensive error capture
    6. Status tracking via activities
    """
    
    @workflow.run
    async def run(self, input_data: StepInput) -> StepResult:
        """
        Execute a single step with full error handling and retry logic.
        
        Args:
            input_data: Step execution configuration
            
        Returns:
            StepResult with execution outcome
        """
        start_time = workflow.now()
        retry_count = 0
        
        workflow.logger.info(
            f"[StepWorkflow] Starting step '{input_data.step_name}' (ID: {input_data.step_id})"
        )
        
        # Configure activity options with retries
        activity_options = self._configure_activity_options(input_data)
        
        try:
            # Step 1: Evaluate rules if present
            if input_data.rules:
                should_execute = await self._evaluate_rules(
                    input_data.rules,
                    input_data.context,
                    activity_options
                )
                
                if not should_execute:
                    workflow.logger.info(
                        f"[StepWorkflow] Step '{input_data.step_name}' skipped due to rule evaluation"
                    )
                    
                    if input_data.skip_on_rule_failure:
                        return StepResult(
                            step_id=input_data.step_id,
                            step_name=input_data.step_name,
                            status=StepStatus.SKIPPED,
                            skipped_reason="Rules not satisfied",
                            duration_seconds=(workflow.now() - start_time).total_seconds()
                        )
            
            # Step 2: Update status to RUNNING
            await self._update_status(
                input_data.workflow_run_id,
                input_data.step_id,
                StepStatus.RUNNING,
                {},
                activity_options
            )
            
            # Step 3: Execute step via agent
            execution_result = await self._execute_with_retries(
                input_data,
                activity_options,
                retry_count
            )
            
            # Step 4: Process result
            if execution_result.get("status") == "success":
                # Update status to COMPLETED
                await self._update_status(
                    input_data.workflow_run_id,
                    input_data.step_id,
                    StepStatus.COMPLETED,
                    execution_result.get("outputs", {}),
                    activity_options
                )
                
                duration = (workflow.now() - start_time).total_seconds()
                
                return StepResult(
                    step_id=input_data.step_id,
                    step_name=input_data.step_name,
                    status=StepStatus.COMPLETED,
                    outputs=execution_result.get("outputs", {}),
                    duration_seconds=duration,
                    retry_count=retry_count
                )
            else:
                # Handle execution failure
                error_msg = execution_result.get("error", "Unknown error")
                
                await self._update_status(
                    input_data.workflow_run_id,
                    input_data.step_id,
                    StepStatus.FAILED,
                    {"error": error_msg},
                    activity_options
                )
                
                duration = (workflow.now() - start_time).total_seconds()
                
                return StepResult(
                    step_id=input_data.step_id,
                    step_name=input_data.step_name,
                    status=StepStatus.FAILED,
                    error=error_msg,
                    error_type="ExecutionError",
                    duration_seconds=duration,
                    retry_count=retry_count
                )
                
        except ActivityError as e:
            # Handle activity-specific errors
            error_msg = f"Activity error: {str(e)}"
            workflow.logger.error(f"[StepWorkflow] {error_msg}")
            
            # Check if it's a timeout
            if "timeout" in str(e).lower():
                status = StepStatus.TIMEOUT
                error_type = "TimeoutError"
            else:
                status = StepStatus.FAILED
                error_type = "ActivityError"
            
            await self._update_status(
                input_data.workflow_run_id,
                input_data.step_id,
                status,
                {"error": error_msg},
                activity_options
            )
            
            duration = (workflow.now() - start_time).total_seconds()
            
            return StepResult(
                step_id=input_data.step_id,
                step_name=input_data.step_name,
                status=status,
                error=error_msg,
                error_type=error_type,
                duration_seconds=duration,
                retry_count=retry_count
            )
            
        except Exception as e:
            # Handle unexpected errors
            error_msg = f"Unexpected error: {str(e)}"
            error_details = traceback.format_exc()
            
            workflow.logger.error(
                f"[StepWorkflow] Step '{input_data.step_name}' failed unexpectedly: {error_details}"
            )
            
            await self._update_status(
                input_data.workflow_run_id,
                input_data.step_id,
                StepStatus.FAILED,
                {"error": error_msg, "traceback": error_details},
                activity_options
            )
            
            duration = (workflow.now() - start_time).total_seconds()
            
            return StepResult(
                step_id=input_data.step_id,
                step_name=input_data.step_name,
                status=StepStatus.FAILED,
                error=error_msg,
                error_type=type(e).__name__,
                duration_seconds=duration,
                retry_count=retry_count
            )
    
    def _configure_activity_options(self, input_data: StepInput) -> ActivityOptions:
        """
        Configure activity options with appropriate timeouts and retry policy.
        
        Args:
            input_data: Step input configuration
            
        Returns:
            Configured ActivityOptions
        """
        # Calculate timeouts
        timeout = timedelta(minutes=input_data.timeout_minutes)
        schedule_timeout = timedelta(minutes=input_data.timeout_minutes * 2)
        
        # Configure retry policy
        retry_policy = RetryPolicy(
            initial_interval=timedelta(seconds=input_data.retry_backoff_seconds),
            maximum_interval=timedelta(minutes=5),
            maximum_attempts=input_data.retry_attempts,
            backoff_coefficient=2.0,
            non_retryable_error_types=[
                "ValueError",
                "ValidationError",
                "AuthorizationError",
                "NotFoundError"
            ]
        )
        
        return ActivityOptions(
            start_to_close_timeout=timeout,
            schedule_to_close_timeout=schedule_timeout,
            retry_policy=retry_policy,
            heartbeat_timeout=timedelta(seconds=30) if input_data.timeout_minutes > 5 else None
        )
    
    async def _evaluate_rules(
        self,
        rules: List[Dict[str, Any]],
        context: Dict[str, Any],
        activity_options: ActivityOptions
    ) -> bool:
        """
        Evaluate rules to determine if step should execute.
        
        Args:
            rules: List of rule definitions
            context: Execution context
            activity_options: Activity options
            
        Returns:
            True if step should execute, False otherwise
        """
        try:
            result = await workflow.execute_activity(
                "evaluate_step_rules_activity",
                args=[rules, context],
                **activity_options.__dict__
            )
            
            should_execute = result.get("should_execute", True)
            reason = result.get("reason", "")
            
            if not should_execute:
                workflow.logger.info(
                    f"[StepWorkflow] Rules evaluation result: skip step. Reason: {reason}"
                )
            
            return should_execute
            
        except Exception as e:
            # If rule evaluation fails, default to executing the step
            workflow.logger.warning(
                f"[StepWorkflow] Rule evaluation failed: {str(e)}. Defaulting to execute."
            )
            return True
    
    async def _execute_with_retries(
        self,
        input_data: StepInput,
        activity_options: ActivityOptions,
        retry_count: int
    ) -> Dict[str, Any]:
        """
        Execute step with manual retry handling for specific errors.
        
        Args:
            input_data: Step input
            activity_options: Activity options
            retry_count: Current retry count
            
        Returns:
            Execution result
        """
        max_manual_retries = 2  # Additional retries on top of activity retries
        
        for attempt in range(max_manual_retries):
            try:
                # Prepare step configuration for activity
                step_config = {
                    "id": input_data.step_id,
                    "name": input_data.step_name,
                    "type": input_data.step_type,
                    "uses": input_data.agent_type or input_data.step_type,
                    "inputs": input_data.inputs
                }
                
                # Merge context and inputs
                full_context = {**input_data.context, **input_data.inputs}
                
                # Execute step via activity
                result = await workflow.execute_activity(
                    "execute_step_activity",
                    args=[step_config, full_context, {}],
                    **activity_options.__dict__
                )
                
                return result
                
            except ApplicationError as e:
                # Check if it's a retryable error
                if "temporary" in str(e).lower() or "transient" in str(e).lower():
                    retry_count += 1
                    if attempt < max_manual_retries - 1:
                        wait_time = timedelta(seconds=10 * (attempt + 1))
                        workflow.logger.warning(
                            f"[StepWorkflow] Temporary error, retrying in {wait_time.seconds}s..."
                        )
                        await workflow.sleep(wait_time)
                        continue
                
                # Non-retryable error, propagate
                raise
        
        # All retries exhausted
        return {
            "status": "error",
            "error": f"Failed after {retry_count} retries"
        }
    
    async def _update_status(
        self,
        workflow_run_id: Optional[str],
        step_id: str,
        status: StepStatus,
        data: Dict[str, Any],
        activity_options: ActivityOptions
    ) -> None:
        """
        Update step status in database.
        
        Args:
            workflow_run_id: Parent workflow run ID
            step_id: Step ID
            status: New status
            data: Additional data
            activity_options: Activity options
        """
        if not workflow_run_id:
            # Skip status update if no workflow run ID
            return
        
        try:
            await workflow.execute_activity(
                "update_step_status_activity",
                args=[workflow_run_id, step_id, status.value, data],
                **activity_options.__dict__
            )
        except Exception as e:
            # Log but don't fail the workflow
            workflow.logger.warning(
                f"[StepWorkflow] Failed to update step status: {str(e)}"
            )


@workflow.defn
class SimpleStepWorkflow:
    """
    Simplified version of StepWorkflow for basic use cases.
    
    This is a minimal version that just executes the step without
    rule evaluation or extensive error handling.
    """
    
    @workflow.run
    async def run(
        self,
        step: Dict[str, Any],
        context: Dict[str, Any],
        workflow_run_id: str
    ) -> StepResult:
        """
        Execute a step with minimal overhead.
        
        Args:
            step: Step configuration
            context: Execution context
            workflow_run_id: Parent workflow ID
            
        Returns:
            StepResult
        """
        step_id = step.get("id", "unknown")
        step_name = step.get("name", step_id)
        
        # Simple activity options
        activity_options = ActivityOptions(
            start_to_close_timeout=timedelta(minutes=30),
            retry_policy=RetryPolicy(
                maximum_attempts=3,
                initial_interval=timedelta(seconds=1),
                backoff_coefficient=2.0
            )
        )
        
        try:
            # Execute step
            result = await workflow.execute_activity(
                "execute_step_activity",
                args=[step, context, {}],
                **activity_options.__dict__
            )
            
            return StepResult(
                step_id=step_id,
                step_name=step_name,
                status=StepStatus.COMPLETED,
                outputs=result.get("outputs", {})
            )
            
        except Exception as e:
            return StepResult(
                step_id=step_id,
                step_name=step_name,
                status=StepStatus.FAILED,
                error=str(e),
                error_type=type(e).__name__
            )