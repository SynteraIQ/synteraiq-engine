"""
Universal Workflow - Type-Safe Temporal Workflow

Domain-agnostic workflow that executes ANY workflow definition through
dynamic agent resolution.

Features:
- Type-safe execution
- Signal-based approvals
- State management
- Comprehensive tracking
- Fault tolerance
"""

from typing import Dict, Any, List, Optional
from datetime import timedelta, datetime
from uuid import UUID
import asyncio
import logging

from temporalio import workflow
from temporalio.common import RetryPolicy

from flow.temporal.models import (
    WorkflowInput,
    WorkflowOutput,
    StepExecutionInput,
    StepExecutionResult,
    TrackingEvent,
    ApprovalDecision,
    WorkflowState
)
from flow.core.models import (
    WorkflowDefinition,
    StepGroup,
    Step,
    ExecutionType,
    StepType,
    WorkflowStatus
)
# Activities should not be imported at module level in workflows
# to avoid loading SQLAlchemy models in the workflow sandbox.
# We'll use string references when calling activities.

logger = logging.getLogger(__name__)

# Task queue for activities
ACTIVITY_TASK_QUEUE = "workflow-execution-queue"


@workflow.defn
class UniversalWorkflow:
    """
    Universal, type-safe workflow executor.

    Executes ANY workflow definition through dynamic agent resolution.
    Supports approvals, parallel execution, conditional branching, and more.

    State Management:
    - All state stored in workflow instance variables
    - Survives restarts and failures
    - Queryable via workflow queries

    Signals:
    - approve_step: Approve/reject approval steps
    - pause: Pause workflow execution
    - resume: Resume paused workflow
    - cancel: Cancel workflow execution
    """

    def __init__(self):
        """Initialize workflow state"""
        # Core identifiers
        self.workflow_run_id: Optional[UUID] = None
        self.workflow_name: str = ""

        # Execution state
        self.state = WorkflowState(
            status=WorkflowStatus.PENDING,
            current_step_id=None,
            current_step_group_index=0,
            completed_steps=[],
            failed_steps=[],
            pending_approvals={},
            context={},
            outputs={},
            error=None
        )

        # Control flags
        self._is_paused = False
        self._is_cancelled = False

        # Approval decisions (step_id -> decision)
        self._approval_decisions: Dict[str, ApprovalDecision] = {}

        logger.info("UniversalWorkflow initialized")

    @workflow.run
    async def run(self, input: WorkflowInput) -> WorkflowOutput:
        """
        Execute workflow with full type safety and observability.

        Args:
            input: Type-safe workflow input

        Returns:
            Type-safe workflow output
        """
        # Initialize
        self.workflow_run_id = input.workflow_run_id
        self.workflow_name = input.workflow_definition.name
        self.state.status = WorkflowStatus.RUNNING
        self.state.context = {
            "entity": input.entity_data,
            "entity_type": input.entity_type,
            "entity_id": str(input.entity_id),
            "workspace_id": str(input.workspace_id),
            "account_id": str(input.account_id),
            "workflow_run_id": str(self.workflow_run_id),  # Added for agent access
            "variables": {},
            "outputs": {}
        }

        start_time = workflow.now()

        workflow.logger.info(
            f"Starting universal workflow execution",
            extra={
                "workflow_run_id": str(self.workflow_run_id),
                "workflow_name": self.workflow_name,
                "entity_type": input.entity_type,
                "entity_id": str(input.entity_id),
                "step_groups": len(input.workflow_definition.step_groups)
            }
        )

        try:
            # Record workflow start in database
            await workflow.execute_activity(
                "record_workflow_started",
                args=[{
                    "workflow_run_id": str(self.workflow_run_id),
                    "started_at": start_time.isoformat() if start_time else None
                }],
                task_queue=ACTIVITY_TASK_QUEUE,
                start_to_close_timeout=timedelta(seconds=10)
            )

            # Track workflow start event
            await self._track_event(
                event_type="workflow_started",
                metadata={
                    "workflow_name": self.workflow_name,
                    "entity_type": input.entity_type,
                    "entity_id": str(input.entity_id)
                }
            )

            # Initialize step runs in database
            # Use retry policy with backoff to handle transaction isolation issues
            await workflow.execute_activity(
                "initialize_step_runs_activity",
                args=[{
                    "workflow_run_id": str(self.workflow_run_id),
                    "definition": {
                        "step_groups": [
                            {
                                "steps": [
                                    {
                                        "id": step.id,
                                        "name": step.name,
                                        "type": step.type.value,
                                        "sequence": idx,
                                        "inputs": step.inputs
                                    }
                                    for idx, step in enumerate(sg.steps)
                                ]
                            }
                            for sg in input.workflow_definition.step_groups
                        ]
                    },
                    "account_id": str(input.account_id) if input.account_id else None,
                    "workspace_id": str(input.workspace_id) if input.workspace_id else None
                }],
                task_queue=ACTIVITY_TASK_QUEUE,
                start_to_close_timeout=timedelta(seconds=30),
                retry_policy=RetryPolicy(
                    initial_interval=timedelta(seconds=2),
                    maximum_interval=timedelta(seconds=10),
                    backoff_coefficient=2.0,
                    maximum_attempts=5
                )
            )

            # Execute step groups sequentially
            for index, step_group in enumerate(input.workflow_definition.step_groups):
                self.state.current_step_group_index = index

                # Check if cancelled
                if self._is_cancelled:
                    workflow.logger.info("Workflow cancelled by user")
                    self.state.status = WorkflowStatus.CANCELLED
                    break

                # Check if paused
                while self._is_paused:
                    workflow.logger.info("Workflow paused, waiting for resume signal")
                    await workflow.wait_condition(lambda: not self._is_paused)
                    workflow.logger.info("Workflow resumed")

                # Execute step group
                await self._execute_step_group(step_group, input)

            # Mark as completed (if not cancelled)
            if not self._is_cancelled:
                self.state.status = WorkflowStatus.COMPLETED

                await self._track_event(
                    event_type="workflow_completed",
                    metadata={
                        "completed_steps": len(self.state.completed_steps),
                        "failed_steps": len(self.state.failed_steps),
                        "duration_seconds": (workflow.now() - start_time).total_seconds()
                    }
                )

                # Update workflow_run status to completed in database
                await workflow.execute_activity(
                    "record_workflow_completed",
                    args=[{
                        "workflow_run_id": str(self.workflow_run_id),
                        "status": "completed",
                        "outputs": self.state.outputs,
                        "final_comments": "Workflow completed successfully - all steps finished"
                    }],
                    task_queue=ACTIVITY_TASK_QUEUE,
                    start_to_close_timeout=timedelta(seconds=30),
                    retry_policy=RetryPolicy(
                        maximum_attempts=3,
                        initial_interval=timedelta(seconds=1)
                    )
                )

                # Update the associated entity (e.g., proposal) status
                # Get entity info from top-level input fields
                entity_type = input.entity_type
                entity_id = input.entity_id
                final_status = "approved"
                decided_by = None
                comment = None

                if entity_type and entity_id:
                    await workflow.execute_activity(
                        "update_entity_status_activity",
                        args=[{
                            "entity_type": entity_type,
                            "entity_id": str(entity_id),
                            "final_status": final_status,
                            "decided_by": str(decided_by) if decided_by else None,
                            "comment": comment
                        }],
                        task_queue=ACTIVITY_TASK_QUEUE,
                        start_to_close_timeout=timedelta(seconds=30),
                        retry_policy=RetryPolicy(
                            maximum_attempts=3,
                            initial_interval=timedelta(seconds=1)
                        )
                    )
            else:
                await self._track_event(
                    event_type="workflow_cancelled",
                    metadata={
                        "completed_steps": len(self.state.completed_steps),
                        "cancelled_at_group": self.state.current_step_group_index
                    }
                )

                # Update workflow_run status to cancelled in database
                await workflow.execute_activity(
                    "record_workflow_completed",
                    args=[{
                        "workflow_run_id": str(self.workflow_run_id),
                        "status": "cancelled",
                        "outputs": self.state.outputs,
                        "final_comments": f"Workflow cancelled at step group {self.state.current_step_group_index}"
                    }],
                    task_queue=ACTIVITY_TASK_QUEUE,
                    start_to_close_timeout=timedelta(seconds=30),
                    retry_policy=RetryPolicy(
                        maximum_attempts=3,
                        initial_interval=timedelta(seconds=1)
                    )
                )

            # Update final state in database
            await self._update_state()

            duration_seconds = (workflow.now() - start_time).total_seconds()

            workflow.logger.info(
                f"Workflow execution completed",
                extra={
                    "workflow_run_id": str(self.workflow_run_id),
                    "status": self.state.status.value,
                    "duration_seconds": duration_seconds,
                    "completed_steps": len(self.state.completed_steps),
                    "failed_steps": len(self.state.failed_steps)
                }
            )

            return WorkflowOutput(
                workflow_run_id=self.workflow_run_id,
                status=self.state.status,
                completed_steps=self.state.completed_steps,
                failed_steps=self.state.failed_steps,
                outputs=self.state.outputs,
                error=self.state.error,
                duration_seconds=duration_seconds
            )

        except Exception as e:
            workflow.logger.error(
                f"Workflow execution failed",
                extra={
                    "workflow_run_id": str(self.workflow_run_id),
                    "error": str(e)
                },
                exc_info=True
            )

            self.state.status = WorkflowStatus.FAILED
            self.state.error = str(e)

            await self._track_event(
                event_type="workflow_failed",
                metadata={
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "completed_steps": len(self.state.completed_steps),
                    "failed_at_group": self.state.current_step_group_index
                }
            )

            # Update workflow_run status to failed in database
            await workflow.execute_activity(
                "record_workflow_completed",
                args=[{
                    "workflow_run_id": str(self.workflow_run_id),
                    "status": "failed",
                    "outputs": self.state.outputs,
                    "final_comments": f"Workflow failed: {str(e)}"
                }],
                task_queue=ACTIVITY_TASK_QUEUE,
                start_to_close_timeout=timedelta(seconds=30),
                retry_policy=RetryPolicy(
                    maximum_attempts=3,
                    initial_interval=timedelta(seconds=1)
                )
            )

            await self._update_state()

            return WorkflowOutput(
                workflow_run_id=self.workflow_run_id,
                status=WorkflowStatus.FAILED,
                completed_steps=self.state.completed_steps,
                failed_steps=self.state.failed_steps,
                outputs=self.state.outputs,
                error=str(e),
                duration_seconds=(workflow.now() - start_time).total_seconds()
            )

    async def _execute_step_group(
        self,
        step_group: StepGroup,
        workflow_input: WorkflowInput
    ) -> None:
        """
        Execute a step group based on its execution type.

        Args:
            step_group: Step group to execute
            workflow_input: Original workflow input for context
        """
        workflow.logger.info(
            f"Executing step group",
            extra={
                "group_name": step_group.name,
                "execution_type": step_group.execution_type.value,
                "step_count": len(step_group.steps)
            }
        )

        if step_group.execution_type == ExecutionType.SEQUENTIAL:
            # Execute steps one by one
            for step in step_group.steps:
                await self._execute_step(step, workflow_input, step_group)

                # Stop on failure if configured
                if (step_group.stop_on_failure and
                    step.id in self.state.failed_steps):
                    workflow.logger.warning(
                        f"Stopping group execution due to step failure",
                        extra={"failed_step": step.id}
                    )
                    break

        elif step_group.execution_type == ExecutionType.PARALLEL:
            # Execute steps concurrently
            max_parallel = step_group.max_parallel or len(step_group.steps)

            # Create tasks for all steps
            tasks = []
            for step in step_group.steps:
                task = self._execute_step(step, workflow_input, step_group)
                tasks.append(task)

            # Execute in batches if max_parallel is set
            if max_parallel < len(tasks):
                for i in range(0, len(tasks), max_parallel):
                    batch = tasks[i:i + max_parallel]
                    await asyncio.gather(*batch, return_exceptions=True)
            else:
                await asyncio.gather(*tasks, return_exceptions=True)

        elif step_group.execution_type == ExecutionType.DYNAMIC:
            # Execute steps based on runtime conditions
            for step in step_group.steps:
                # Evaluate step conditions
                should_execute = await self._evaluate_step_conditions(step)

                if should_execute:
                    await self._execute_step(step, workflow_input, step_group)

    async def _execute_step(
        self,
        step: Step,
        workflow_input: WorkflowInput,
        step_group: StepGroup
    ) -> None:
        """
        Execute a single step using the appropriate agent.

        Handles:
        - Agent resolution
        - Activity execution
        - Approval waiting
        - Error handling
        - State tracking

        Args:
            step: Step to execute
            workflow_input: Original workflow input
            step_group: Parent step group
        """
        self.state.current_step_id = step.id

        # Update workflow run's current step in database
        await workflow.execute_activity(
            "update_workflow_current_step",
            args=[{
                "workflow_run_id": str(self.workflow_run_id),
                "current_step": step.id
            }],
            task_queue=ACTIVITY_TASK_QUEUE,
            start_to_close_timeout=timedelta(seconds=10)
        )

        workflow.logger.info(
            f"Executing step",
            extra={
                "step_id": step.id,
                "step_name": step.name,
                "step_type": step.type.value,
                "agent_type": step.agent_type
            }
        )

        step_start_time = workflow.now()

        try:
            # Track step start
            await self._track_event(
                event_type="step_started",
                step_id=step.id,
                step_name=step.name,
                metadata={
                    "step_type": step.type.value,
                    "agent_type": step.agent_type
                }
            )

            # Update step status to running
            # Convert to naive datetime for database (remove timezone)
            await self._update_step_status(
                step_id=step.id,
                status="running",
                started_at=step_start_time.replace(tzinfo=None)
            )

            # Execute step via activity (agent handles logic)
            result = await self._execute_regular_step(step, workflow_input)

            # Check if step requires waiting for approval based on step type
            # Don't import agents in workflow - keep workflow deterministic
            if step.type.value == "approval":
                # Approval steps need to wait for signals
                await self._wait_for_approval(step, None)

            # Store outputs in context
            self.state.outputs[step.id] = result.outputs
            self.state.context["outputs"][step.id] = result.outputs

            # Mark as completed
            self.state.completed_steps.append(step.id)

            # Calculate duration
            step_end_time = workflow.now()
            duration_ms = int((step_end_time - step_start_time).total_seconds() * 1000)

            # Track completion
            await self._track_event(
                event_type="step_completed",
                step_id=step.id,
                step_name=step.name,
                metadata={
                    "duration_ms": duration_ms,
                    "outputs": result.outputs,
                    "status": result.status,
                    "agent_type": step.agent_type
                }
            )

            # Update step status to completed
            await self._update_step_status(
                step_id=step.id,
                status="completed",
                completed_at=step_end_time.replace(tzinfo=None),
                result=result.outputs
            )

            # Update state in database
            await self._update_state()

            workflow.logger.info(
                f"Step completed successfully",
                extra={
                    "step_id": step.id,
                    "duration_ms": result.duration_ms
                }
            )

        except Exception as e:
            workflow.logger.error(
                f"Step execution failed",
                extra={
                    "step_id": step.id,
                    "step_name": step.name,
                    "error": str(e)
                },
                exc_info=True
            )

            # Mark as failed
            self.state.failed_steps.append(step.id)

            # Calculate failure time
            step_end_time = workflow.now()

            # Track failure
            await self._track_event(
                event_type="step_failed",
                step_id=step.id,
                step_name=step.name,
                metadata={
                    "error": str(e),
                    "error_type": type(e).__name__
                }
            )

            # Update step status to failed
            await self._update_step_status(
                step_id=step.id,
                status="failed",
                completed_at=step_end_time.replace(tzinfo=None),
                error_message=str(e)
            )

            # Update state
            await self._update_state()

            # Re-raise if stop_on_failure
            if step_group.stop_on_failure:
                raise

    async def _execute_regular_step(
        self,
        step: Step,
        workflow_input: WorkflowInput
    ) -> StepExecutionResult:
        """
        Execute a regular (non-approval) step via activity.

        Args:
            step: Step to execute
            workflow_input: Original workflow input

        Returns:
            Step execution result
        """
        # Log step details for debugging
        workflow.logger.info(
            f"_execute_regular_step - Step details",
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
            workflow_run_id=self.workflow_run_id or UUID(),
            step=step,
            context=self.state.context,
            entity_type=workflow_input.entity_type,
            entity_id=workflow_input.entity_id,
            workspace_id=workflow_input.workspace_id,
            account_id=workflow_input.account_id
        )

        # Log the full activity input being sent
        workflow.logger.info(
            f"_execute_regular_step - Activity input prepared",
            extra={
                "step_id": step.id,
                "entity_type": workflow_input.entity_type,
                "entity_id": str(workflow_input.entity_id),
                "workspace_id": str(workflow_input.workspace_id),
                "account_id": str(workflow_input.account_id),
                "context_keys": list(self.state.context.keys())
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
                "workflow_run_id": str(self.workflow_run_id),
                "step_id": step.id,
                "started_at": workflow.now().isoformat(),
                "timeout_hours": step.timeout_seconds / 3600 if step.timeout_seconds else None
            }],
            task_queue=ACTIVITY_TASK_QUEUE,
            start_to_close_timeout=timedelta(seconds=10)
        )

        # Execute activity
        workflow.logger.info(f"_execute_regular_step - Calling execute_step_activity for step {step.id}")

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
            f"_execute_regular_step - Activity result received",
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
                "workflow_run_id": str(self.workflow_run_id),
                "step_id": step.id,
                "status": result.get("status", "completed"),
                "outputs": result.get("outputs", {}),
                "completed_at": workflow.now().isoformat()
            }],
            task_queue=ACTIVITY_TASK_QUEUE,
            start_to_close_timeout=timedelta(seconds=10)
        )

        return StepExecutionResult(**result)

    async def _wait_for_approval(self, step: Step, agent: Any):
        """
        Wait for approval decision signal.
        Agent has already sent notifications to approvers.

        Args:
            step: Approval step
            agent: The approval agent instance
        """
        timeout_hours = step.inputs.get("timeout_hours", 72)

        workflow.logger.info(f"Waiting for approval decision on step {step.id}")

        # Track that step is waiting for event
        await self._track_event(
            event_type="step_waiting_for_event",
            step_id=step.id,
            step_name=step.name,
            metadata={"wait_event": "approval_decision", "timeout_hours": timeout_hours}
        )

        # Update step status to waiting
        await self._update_step_status(
            step_id=step.id,
            status="waiting"
        )

        try:
            # Wait for signal without built-in timeout (use workflow timer instead)
            # The timeout will be handled by an external timer/activity if needed
            await workflow.wait_condition(
                lambda: step.id in self._approval_decisions
            )

            # Get decision
            decision = self._approval_decisions[step.id]

            # Store decision in outputs
            if step.id not in self.state.outputs:
                self.state.outputs[step.id] = {}
            self.state.outputs[step.id].update({
                "decision": decision.decision,
                "decided_by": str(decision.actor_id),
                "comment": decision.comment,
                "decided_at": decision.decided_at.isoformat() if hasattr(decision.decided_at, 'isoformat') else str(decision.decided_at)
            })

            workflow.logger.info(f"Approval decision received: {decision.decision}")

            # Execute business logic based on decision
            if decision.decision == "approved":
                workflow.logger.info(f"Executing post-approval business logic for step {step.id}")
                
                # Call activity to handle entity-specific approval logic
                await workflow.execute_activity(
                    "handle_approval_decision_activity",
                    args=[{
                        "entity_type": step.inputs.get("entity_type"),
                        "entity_id": step.inputs.get("entity_id"),
                        "decided_by": str(decision.actor_id),
                        "decision": "approved",
                        "comment": decision.comment,
                        "action": step.inputs.get("action", "approval"),
                        "step_id": step.id,
                        "business_role_code": step.inputs.get("business_role_code")
                    }],
                    task_queue=ACTIVITY_TASK_QUEUE,
                    start_to_close_timeout=timedelta(seconds=60)  # Allow time for business logic
                )
                
                workflow.logger.info(f"✅ Post-approval business logic completed for step {step.id}")
                
            elif decision.decision == "rejected":
                workflow.logger.info(f"Executing rejection business logic for step {step.id}")
                
                # Call activity to handle entity-specific rejection logic
                await workflow.execute_activity(
                    "handle_rejection_decision_activity",
                    args=[{
                        "entity_type": step.inputs.get("entity_type"),
                        "entity_id": step.inputs.get("entity_id"),
                        "decided_by": str(decision.actor_id),
                        "decision": "rejected",
                        "reason": decision.comment or "No reason provided",
                        "step_id": step.id,
                        "business_role_code": step.inputs.get("business_role_code")
                    }],
                    task_queue=ACTIVITY_TASK_QUEUE,
                    start_to_close_timeout=timedelta(seconds=60)
                )
                
                workflow.logger.info(f"✅ Rejection business logic completed for step {step.id}")

            # Let agent handle notification to submitter
            await workflow.execute_activity(
                "send_approval_decision_notification_activity",
                args=[{
                    "agent_type": step.agent_type,
                    "decision": decision.decision,
                    "decided_by": str(decision.actor_id),
                    "comment": decision.comment,
                    "context": self.state.context
                }],
                task_queue=ACTIVITY_TASK_QUEUE,
                start_to_close_timeout=timedelta(seconds=30)
            )

            # If rejected, fail the step
            if decision.decision == "rejected":
                raise Exception(f"Approval rejected: {decision.comment}")

        except asyncio.TimeoutError:
            workflow.logger.warning(f"Approval timed out for step {step.id}")

            # Let agent handle timeout notification
            await workflow.execute_activity(
                "send_approval_timeout_notification_activity",
                args=[{
                    "agent_type": step.agent_type,
                    "context": self.state.context
                }],
                task_queue=ACTIVITY_TASK_QUEUE,
                start_to_close_timeout=timedelta(seconds=30)
            )

            raise

    async def _execute_approval_step_OLD(
        self,
        step: Step,
        workflow_input: WorkflowInput
    ) -> StepExecutionResult:
        """
        OLD METHOD - kept for reference, can be deleted.
        Execute approval step - waits for signal.

        Args:
            step: Approval step
            workflow_input: Original workflow input

        Returns:
            Step execution result
        """
        start_time = workflow.now()

        workflow.logger.info("=" * 80)
        workflow.logger.info(f"🚀 STARTING APPROVAL STEP: {step.name}")
        workflow.logger.info(f"Step ID: {step.id}")
        workflow.logger.info(f"Approvers: {step.inputs.get('approvers', [])}")
        workflow.logger.info(f"Timeout: {step.inputs.get('timeout_hours', 48)} hours")
        workflow.logger.info("=" * 80)

        # Record step start in database
        await workflow.execute_activity(
            "record_step_started",
            args=[{
                "workflow_run_id": str(self.workflow_run_id),
                "step_id": step.id,
                "started_at": start_time.isoformat(),
                "assigned_to": [str(a) for a in step.inputs.get("approvers", [])],
                "timeout_hours": step.inputs.get("timeout_hours", 48)
            }],
            task_queue=ACTIVITY_TASK_QUEUE,
            start_to_close_timeout=timedelta(seconds=10)
        )

        # Track approval requested
        await self._track_event(
            event_type="approval_requested",
            step_id=step.id,
            step_name=step.name,
            metadata={
                "approvers": step.inputs.get("approvers", []),
                "approval_type": step.inputs.get("approval_type", "any")
            }
        )

        # Mark as pending approval
        self.state.pending_approvals[step.id] = {
            "step_name": step.name,
            "approvers": step.inputs.get("approvers", []),
            "requested_at": workflow.now()
        }

        # Create approval requests in database
        approvers = step.inputs.get("approvers", [])
        for approver_id in approvers:
            await workflow.execute_activity(
                "create_approval_request",
                args=[{
                    "workflow_run_id": str(self.workflow_run_id),
                    "step_id": step.id,
                    "title": f"Approval Required: {step.name}",
                    "assigned_to": [str(approver_id)],
                    "account_id": str(workflow_input.account_id),
                    "workspace_id": str(workflow_input.workspace_id),
                    "description": f"Please review and approve: {step.name}",
                    "entity_type": workflow_input.entity_type,
                    "entity_id": str(workflow_input.entity_id),
                    "metadata": {
                        "entity_data": workflow_input.entity_data,
                        "approval_type": step.inputs.get("approval_type", "any")
                    }
                }],
                task_queue=ACTIVITY_TASK_QUEUE,
                start_to_close_timeout=timedelta(seconds=30)
            )

            # Send notification
            await workflow.execute_activity(
                "send_approval_request_activity",
                args=[
                    str(approver_id),  # approver_id
                    str(step.id),      # approval_id
                    f"Approval Required: {step.name}",  # title
                    f"Please review and approve: {step.name}",  # description
                    "System",  # requester_name
                    str(self.workflow_run_id),  # workflow_run_id
                    step.id,  # step_id
                    {  # metadata
                        "entity_type": workflow_input.entity_type,
                        "entity_id": str(workflow_input.entity_id),
                        "entity_data": workflow_input.entity_data
                    }
                ],
                task_queue=ACTIVITY_TASK_QUEUE,
                start_to_close_timeout=timedelta(seconds=30)
            )

        # Wait for approval decision (via signal) with timeout
        timeout_hours = step.inputs.get("timeout_hours", 48)

        workflow.logger.info("=" * 80)
        workflow.logger.info(f"⏳ WAITING for approval decision for step: {step.id}")
        workflow.logger.info(f"Timeout: {timeout_hours} hours")
        workflow.logger.info(f"Current pending approvals: {list(self.state.pending_approvals.keys())}")
        workflow.logger.info(f"Current approval decisions: {list(self._approval_decisions.keys())}")
        workflow.logger.info("=" * 80)

        try:
            # Use Temporal's wait_condition - it will efficiently wait for signal
            # without blocking or polling
            await workflow.wait_condition(
                lambda: step.id in self._approval_decisions
            )

            workflow.logger.info(f"✓ CONDITION MET! Approval decision received for step: {step.id}")

            # Get decision
            decision = self._approval_decisions[step.id]

            workflow.logger.info(
                f"✓ Retrieved decision from state",
                extra={
                    "step_id": step.id,
                    "decision": decision.decision,
                    "actor_id": str(decision.actor_id) if decision.actor_id else None,
                    "comment": decision.comment
                }
            )

            # Remove from pending
            if step.id in self.state.pending_approvals:
                del self.state.pending_approvals[step.id]
                workflow.logger.info(f"✓ Removed step from pending approvals: {step.id}")

            # Track decision
            await self._track_event(
                event_type=f"approval_{decision.decision}",
                step_id=step.id,
                step_name=step.name,
                actor_id=str(decision.actor_id) if decision.actor_id else None,
                metadata={
                    "decision": decision.decision,
                    "comment": decision.comment,
                    "decided_at": decision.decided_at.isoformat() if hasattr(decision.decided_at, 'isoformat') else str(decision.decided_at)
                }
            )

            duration_ms = (workflow.now() - start_time).total_seconds() * 1000

            workflow.logger.info(
                f"✓ Approval step completed: {step.name}",
                extra={
                    "step_id": step.id,
                    "decision": decision.decision,
                    "actor_id": str(decision.actor_id) if decision.actor_id else None,
                    "duration_ms": duration_ms
                }
            )

            # Record step completion in database
            await workflow.execute_activity(
                "record_step_completed",
                args=[{
                    "workflow_run_id": str(self.workflow_run_id),
                    "step_id": step.id,
                    "status": "approved" if decision.decision == "approved" else "rejected",
                    "outputs": {
                        "decision": decision.decision,
                        "decided_by": str(decision.actor_id) if decision.actor_id else None,
                        "comment": decision.comment,
                        "decided_at": decision.decided_at.isoformat() if hasattr(decision.decided_at, 'isoformat') else str(decision.decided_at)
                    },
                    "completed_at": workflow.now().isoformat(),
                    "approvals_received": [str(decision.actor_id)] if decision.actor_id else [],
                    "comments": decision.comment
                }],
                task_queue=ACTIVITY_TASK_QUEUE,
                start_to_close_timeout=timedelta(seconds=10)
            )

            # Update approval requests to completed/approved/rejected
            await workflow.execute_activity(
                "update_approval_request",
                args=[{
                    "workflow_run_id": str(self.workflow_run_id),
                    "step_id": step.id,
                    "decision": decision.decision,  # approved or rejected
                    "decided_by": str(decision.actor_id) if decision.actor_id else None,
                    "decision_comment": decision.comment
                }],
                task_queue=ACTIVITY_TASK_QUEUE,
                start_to_close_timeout=timedelta(seconds=10)
            )

            # If rejected, raise error to fail the step
            if decision.decision == "rejected":
                workflow.logger.warning(f"❌ Approval REJECTED: {decision.comment}")
                raise Exception(f"Approval rejected: {decision.comment}")

            return StepExecutionResult(
                step_id=step.id,
                status="completed",
                outputs={
                    "decision": decision.decision,
                    "decided_by": str(decision.actor_id) if decision.actor_id else None,
                    "comment": decision.comment,
                    "decided_at": decision.decided_at.isoformat() if hasattr(decision.decided_at, 'isoformat') else str(decision.decided_at)
                },
                duration_ms=int(duration_ms),
                error=None
            )

        except asyncio.TimeoutError:
            # Approval timeout
            workflow.logger.warning(
                f"Approval step timed out",
                extra={
                    "step_id": step.id,
                    "timeout_hours": timeout_hours
                }
            )

            # Remove from pending
            if step.id in self.state.pending_approvals:
                del self.state.pending_approvals[step.id]

            await self._track_event(
                event_type="approval_timeout",
                step_id=step.id,
                step_name=step.name,
                metadata={
                    "timeout_hours": timeout_hours
                }
            )

            raise Exception(f"Approval timed out after {timeout_hours} hours")

    async def _evaluate_step_conditions(self, step: Step) -> bool:
        """
        Evaluate whether a step should execute based on conditions.

        Args:
            step: Step with potential conditions

        Returns:
            True if step should execute
        """
        # If no conditions, always execute
        if not hasattr(step, 'rules') or not step.rules:
            return True

        # Evaluate all rule conditions
        for rule in step.rules:
            if not hasattr(rule, 'conditions') or not rule.conditions:
                continue

            # All conditions must be true for rule to match
            all_conditions_met = True
            for condition in rule.conditions:
                # Get value from context
                field_value = self._get_context_value(condition.field)
                expected_value = condition.value
                operator = condition.operator

                # Evaluate condition
                if not self._evaluate_condition(field_value, operator, expected_value):
                    all_conditions_met = False
                    break

            # If all conditions met, check rule action
            if all_conditions_met:
                if hasattr(rule, 'action') and rule.action == "SKIP":
                    return False
                return True

        return True

    def _get_context_value(self, field_path: str) -> Any:
        """Get value from context using dot notation"""
        parts = field_path.split('.')
        value = self.state.context

        for part in parts:
            if isinstance(value, dict) and part in value:
                value = value[part]
            else:
                return None

        return value

    def _evaluate_condition(
        self,
        actual_value: Any,
        operator: str,
        expected_value: Any
    ) -> bool:
        """Evaluate a single condition"""
        if operator == "equals":
            return actual_value == expected_value
        elif operator == "not_equals":
            return actual_value != expected_value
        elif operator == "greater_than":
            return actual_value > expected_value
        elif operator == "less_than":
            return actual_value < expected_value
        elif operator == "greater_than_or_equal":
            return actual_value >= expected_value
        elif operator == "less_than_or_equal":
            return actual_value <= expected_value
        elif operator == "contains":
            return expected_value in actual_value
        elif operator == "not_contains":
            return expected_value not in actual_value
        else:
            workflow.logger.warning(f"Unknown operator: {operator}")
            return False

    async def _track_event(
        self,
        event_type: str,
        step_id: Optional[str] = None,
        step_name: Optional[str] = None,
        actor_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> None:
        """Helper to track workflow events"""
        try:
            await workflow.execute_activity(
                "track_workflow_event_activity",
                args=[{
                    "workflow_run_id": str(self.workflow_run_id),
                    "event_type": event_type,
                    "step_id": step_id,
                    "step_name": step_name,
                    "actor_id": actor_id,
                    "actor_type": "system",
                    "metadata": metadata or {}
                }],
                task_queue=ACTIVITY_TASK_QUEUE,
                start_to_close_timeout=timedelta(seconds=30),
                retry_policy=RetryPolicy(
                    maximum_attempts=3,
                    initial_interval=timedelta(seconds=1)
                )
            )
        except Exception as e:
            workflow.logger.error(
                f"Failed to track event",
                extra={"event_type": event_type, "error": str(e)}
            )

    async def _update_step_status(
        self,
        step_id: str,
        status: str,
        started_at: Optional[datetime] = None,
        completed_at: Optional[datetime] = None,
        result: Optional[Dict[str, Any]] = None,
        error_message: Optional[str] = None
    ) -> None:
        """Helper to update step status"""
        try:
            data: Dict[str, Any] = {
                "workflow_run_id": str(self.workflow_run_id),
                "step_id": step_id,
                "status": status
            }

            if started_at:
                data["started_at"] = started_at.isoformat()
            if completed_at:
                data["completed_at"] = completed_at.isoformat()
            if result:
                data["result"] = result
            if error_message:
                data["error_message"] = error_message

            await workflow.execute_activity(
                "update_step_status_activity",
                args=[data],
                task_queue=ACTIVITY_TASK_QUEUE,
                start_to_close_timeout=timedelta(seconds=30),
                retry_policy=RetryPolicy(
                    maximum_attempts=3,
                    initial_interval=timedelta(seconds=1)
                )
            )
        except Exception as e:
            workflow.logger.error(
                f"Failed to update step status",
                extra={"step_id": step_id, "status": status, "error": str(e)}
            )

    async def _update_state(self) -> None:
        """Update workflow state in database"""
        # State is tracked in workflow instance variables and persisted by Temporal
        # Database updates are handled by specific step tracking activities
        # This method is a no-op for now
        workflow.logger.debug("Workflow state updated in-memory (no DB activity needed)")

    # ==========================================================================
    # Signals (External Control)
    # ==========================================================================

    @workflow.signal(name="approval_decision")
    async def approve_step(self, decision: Dict[str, Any]) -> None:
        """
        Signal to approve/reject a step.

        Args:
            decision: Approval decision data
                - step_id: str
                - decision: "approved" | "rejected"
                - actor_id: UUID
                - comment: str (optional)
        """
        step_id = decision.get("step_id")
        if not step_id:
            workflow.logger.warning("❌ Received approval decision without step_id")
            return

        workflow.logger.info(
            f"✓ Processing approval decision for step: {step_id}",
            extra={
                "step_id": step_id,
                "decision": decision.get("decision"),
                "user_id": decision.get("user_id"),
                "comment": decision.get("comment")
            }
        )

        # Use workflow.now() instead of datetime.now() for Temporal workflows
        current_time = workflow.now()

        approval_decision = ApprovalDecision(
            step_id=step_id,
            decision=decision.get("decision", "approved"),
            actor_id=UUID(decision.get("user_id")) if decision.get("user_id") else None,
            comment=decision.get("comment"),
            decided_at=decision.get("timestamp", current_time)
        )

        workflow.logger.info(f"✓ Created ApprovalDecision object: {approval_decision}")

        self._approval_decisions[step_id] = approval_decision

        workflow.logger.info(
            f"✓ Stored approval decision in workflow state",
            extra={
                "step_id": step_id,
                "total_decisions": len(self._approval_decisions),
                "pending_approvals": list(self.state.pending_approvals.keys())
            }
        )
        workflow.logger.info("=" * 80)

    @workflow.signal(name="edit_sources_decision")
    async def handle_edit_sources(self, decision: Dict[str, Any]) -> None:
        """
        Signal for editing source selections (e.g., HOD selecting projects).

        GENERIC - Works with any business role that can edit sources.
        The business role is determined by workflow configuration, not hardcoded.

        Args:
            decision: Source editing decision data
                - step_id: str
                - decision: "approved" (after editing)
                - user_id: UUID (user who edited)
                - business_role: str (e.g., "HOD", "Manager", etc.) - for logging only
                - selected_sources: List[Dict] with source details
                - comment: str (optional)
        """
        step_id = decision.get("step_id")
        if not step_id:
            workflow.logger.warning("❌ Received edit sources decision without step_id")
            return

        business_role = decision.get("business_role", "User")

        workflow.logger.info(
            f"✓ Processing source edit decision for step: {step_id}",
            extra={
                "step_id": step_id,
                "user_id": decision.get("user_id"),
                "business_role": business_role,
                "selected_sources_count": len(decision.get("selected_sources", []))
            }
        )

        current_time = workflow.now()

        # Create approval decision with metadata containing selected sources
        approval_decision = ApprovalDecision(
            step_id=step_id,
            decision="approved",  # Editing and submitting means approval
            actor_id=UUID(decision.get("user_id")) if decision.get("user_id") else None,
            comment=decision.get("comment"),
            decided_at=decision.get("timestamp", current_time)
        )

        # Store selected sources in outputs for next steps to use
        if step_id not in self.state.outputs:
            self.state.outputs[step_id] = {}

        self.state.outputs[step_id].update({
            "decision": "approved",
            "decided_by": str(decision.get("user_id")) if decision.get("user_id") else None,
            "business_role": business_role,
            "selected_sources": decision.get("selected_sources", []),
            "comment": decision.get("comment"),
            "decided_at": current_time.isoformat() if hasattr(current_time, 'isoformat') else str(current_time)
        })

        # Store in context for downstream steps
        if "source_selection" not in self.state.context:
            self.state.context["source_selection"] = {}
        self.state.context["source_selection"]["selected_sources"] = decision.get("selected_sources", [])
        self.state.context["source_selection"]["selected_by_role"] = business_role

        self._approval_decisions[step_id] = approval_decision

        workflow.logger.info(
            f"✅ Source edit decision stored by {business_role}",
            extra={
                "step_id": step_id,
                "selected_sources": decision.get("selected_sources", [])
            }
        )

    @workflow.signal(name="approval_with_edits_decision")
    async def handle_approval_with_edits(self, decision: Dict[str, Any]) -> None:
        """
        Signal for approval with optional edits (e.g., SPG approving with modifications).

        GENERIC - Works with any business role that can approve and modify.
        Supports: full approval, rejection, or partial approval (editing some items).

        Args:
            decision: Approval decision data
                - step_id: str
                - decision: "approved" | "rejected" | "partial_approved"
                - user_id: UUID (user who decided)
                - business_role: str (e.g., "SPG", "VP", etc.) - for logging only
                - approved_items: List[Dict] (for partial approval - edited subset)
                - rejected_items: List[Dict] (for partial approval - rejected subset)
                - comment: str (optional)
        """
        step_id = decision.get("step_id")
        if not step_id:
            workflow.logger.warning("❌ Received approval decision without step_id")
            return

        decision_type = decision.get("decision", "approved")
        business_role = decision.get("business_role", "Approver")

        workflow.logger.info(
            f"✓ Processing approval decision for step: {step_id}",
            extra={
                "step_id": step_id,
                "decision": decision_type,
                "user_id": decision.get("user_id"),
                "business_role": business_role
            }
        )

        current_time = workflow.now()

        approval_decision = ApprovalDecision(
            step_id=step_id,
            decision=decision_type,
            actor_id=UUID(decision.get("user_id")) if decision.get("user_id") else None,
            comment=decision.get("comment"),
            decided_at=decision.get("timestamp", current_time)
        )

        # Store decision details in outputs
        if step_id not in self.state.outputs:
            self.state.outputs[step_id] = {}

        self.state.outputs[step_id].update({
            "decision": decision_type,
            "decided_by": str(decision.get("user_id")) if decision.get("user_id") else None,
            "business_role": business_role,
            "comment": decision.get("comment"),
            "decided_at": current_time.isoformat() if hasattr(current_time, 'isoformat') else str(current_time)
        })

        # For partial approval, store approved and rejected items
        if decision_type == "partial_approved":
            approved_items = decision.get("approved_items", [])
            rejected_items = decision.get("rejected_items", [])

            self.state.outputs[step_id]["approved_items"] = approved_items
            self.state.outputs[step_id]["rejected_items"] = rejected_items

            # Update context for downstream steps
            if "approval_edits" not in self.state.context:
                self.state.context["approval_edits"] = {}
            self.state.context["approval_edits"]["approved_items"] = approved_items
            self.state.context["approval_edits"]["rejected_items"] = rejected_items

            workflow.logger.info(
                f"✅ {business_role} partial approval - approved {len(approved_items)}, rejected {len(rejected_items)}"
            )

        self._approval_decisions[step_id] = approval_decision

        workflow.logger.info(
            f"✅ Approval decision stored by {business_role}",
            extra={
                "step_id": step_id,
                "decision": decision_type
            }
        )

    @workflow.signal
    async def pause(self) -> None:
        """Pause workflow execution"""
        workflow.logger.info("Pausing workflow")
        self._is_paused = True
        self.state.status = WorkflowStatus.PAUSED

        await self._track_event(
            event_type="workflow_paused"
        )

        await self._update_state()

    @workflow.signal
    async def resume(self) -> None:
        """Resume paused workflow"""
        workflow.logger.info("Resuming workflow")
        self._is_paused = False
        self.state.status = WorkflowStatus.RUNNING

        await self._track_event(
            event_type="workflow_resumed"
        )

        await self._update_state()

    @workflow.signal
    async def cancel(self) -> None:
        """Cancel workflow execution"""
        workflow.logger.info("Cancelling workflow")
        self._is_cancelled = True
        self.state.status = WorkflowStatus.CANCELLED

        await self._track_event(
            event_type="workflow_cancelled"
        )

        await self._update_state()

    # ==========================================================================
    # Queries (State Inspection)
    # ==========================================================================

    @workflow.query
    def get_status(self) -> Dict[str, Any]:
        """Query current workflow status"""
        return {
            "workflow_run_id": str(self.workflow_run_id),
            "workflow_name": self.workflow_name,
            "status": self.state.status.value,
            "current_step_id": self.state.current_step_id,
            "current_step_group_index": self.state.current_step_group_index,
            "completed_steps": len(self.state.completed_steps),
            "failed_steps": len(self.state.failed_steps),
            "pending_approvals": self.state.pending_approvals,
            "is_paused": self._is_paused,
            "is_cancelled": self._is_cancelled
        }

    @workflow.query
    def get_state(self) -> Dict[str, Any]:
        """Query complete workflow state"""
        return self.state.to_dict()

    @workflow.query
    def get_outputs(self) -> Dict[str, Any]:
        """Query workflow outputs"""
        return self.state.outputs

    @workflow.query
    def get_pending_approvals(self) -> Dict[str, Any]:
        """Query pending approvals"""
        return self.state.pending_approvals

