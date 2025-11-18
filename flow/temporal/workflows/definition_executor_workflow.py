"""
Definition Executor Workflow - Database-Driven Temporal Workflow

Executes workflow definitions stored in the database through dynamic agent resolution.
Supports multi-domain workflows (Finance, HR, Procurement, etc.) with conditional logic,
parallel/sequential execution, and comprehensive state management.

Features:
- Database-driven execution (reads WorkflowDefinition from DB)
- Dynamic agent resolution (core, domain, custom agents)
- Type-safe execution with full observability
- Signal-based approvals and workflow control
- State management and fault tolerance
- Supports 12+ step types (approval, validation, notification, computation, etc.)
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
# Import workflow helpers (extracted logic modules)
from flow.temporal.workflows.helpers import (
    evaluate_step_conditions,
    evaluate_condition,
    get_context_value,
    track_workflow_event,
    update_step_status,
    wait_for_approval_decision,
    execute_step_with_agent,
    execute_regular_step
)
from flow.temporal.config import ACTIVITY_TASK_QUEUE
# Activities should not be imported at module level in workflows
# to avoid loading SQLAlchemy models in the workflow sandbox.
# We'll use string references when calling activities.

logger = logging.getLogger(__name__)


@workflow.defn
class DefinitionExecutorWorkflow:
    """
    Database-driven workflow executor.

    Executes workflow definitions from the database through dynamic agent resolution.
    Supports multi-domain workflows with conditional logic, parallel execution, and
    comprehensive state management.

    Architecture:
    - Reads WorkflowDefinition from database (created via React Flow UI)
    - Dynamically resolves agents (core, domain, custom) per step
    - Executes step groups sequentially or in parallel
    - Tracks state, events, and outputs throughout execution

    State Management:
    - All state stored in workflow instance variables
    - Survives restarts and failures (Temporal durability)
    - Queryable via workflow queries

    Signals (External Control):
    - approve_step: Approve/reject approval steps
    - pause: Pause workflow execution
    - resume: Resume paused workflow
    - cancel: Cancel workflow execution

    Queries (Status Access):
    - get_status: Current workflow status
    - get_state: Full workflow state
    - get_outputs: Workflow outputs
    - get_pending_approvals: Pending approval steps
    """

    # ═══════════════════════════════════════════════════════════════════════════
    # INITIALIZATION & STATE MANAGEMENT
    # ═══════════════════════════════════════════════════════════════════════════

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

        logger.info("DefinitionExecutorWorkflow initialized")

    # ═══════════════════════════════════════════════════════════════════════════
    # MAIN ORCHESTRATION: Workflow Entry Point & Step Group Execution
    # ═══════════════════════════════════════════════════════════════════════════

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
        self.state.start_time = start_time  # Store for duration calculation

        workflow.logger.info(
            f"\n{'='*80}\n"
            f"🎬 TEMPORAL WORKFLOW EXECUTION STARTED\n"
            f"{'='*80}\n"
            f"⚙️  Workflow Run ID: {self.workflow_run_id}\n"
            f"📊 Workflow Name: {self.workflow_name}\n"
            f"🎯 Entity Type: {input.entity_type}\n"
            f"🆔 Entity ID: {input.entity_id}\n"
            f"📋 Workflow Items: {len(input.workflow_definition.items)}\n"
            f"🏢 Account: {input.account_id}\n"
            f"🏢 Workspace: {input.workspace_id}\n"
            f"👤 Started By: {input.started_by}\n"
            f"⏰ Start Time: {start_time.isoformat() if start_time else 'N/A'}\n"
            f"{'='*80}"
        )

        # Log workflow items detail
        for i, item in enumerate(input.workflow_definition.items, 1):
            if isinstance(item, Step):
                workflow.logger.info(f"📝 Item {i}: Step '{item.name}' (type={item.type.value})")
            elif isinstance(item, StepGroup):
                steps_count = len(item.steps) if item.steps else 0
                workflow.logger.info(
                    f"📦 Item {i}: StepGroup "
                    f"(type={item.execution_type if hasattr(item, 'execution_type') else 'sequential'}, "
                    f"steps={steps_count})"
                )

        try:
            # Record workflow start in database
            workflow.logger.info("💾 Recording workflow start in database...")
            await workflow.execute_activity(
                "record_workflow_started",
                args=[{
                    "workflow_run_id": str(self.workflow_run_id),
                    "started_at": start_time.isoformat() if start_time else None
                }],
                task_queue=ACTIVITY_TASK_QUEUE,
                start_to_close_timeout=timedelta(seconds=10)
            )
            workflow.logger.info("✅ Workflow start recorded in database")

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
            # Get flat list of all steps (from items: Steps or StepGroups)
            workflow.logger.info(
                f"📋 Workflow definition has {len(input.workflow_definition.items)} items",
                extra={
                    "items": [
                        {
                            "type": "Step" if isinstance(item, Step) else "StepGroup",
                            "id": item.id,
                            "name": item.name,
                            "group_type": getattr(item, 'type', None) if isinstance(item, StepGroup) else None,
                            "strategy": getattr(item, 'strategy', None) if isinstance(item, StepGroup) else None,
                            "has_expansion_config": hasattr(item, 'expansion_config') if isinstance(item, StepGroup) else None
                        }
                        for item in input.workflow_definition.items
                    ]
                }
            )
            all_steps = input.workflow_definition.get_all_steps()

            await workflow.execute_activity(
                "initialize_step_runs_activity",
                args=[{
                    "workflow_run_id": str(self.workflow_run_id),
                    "steps": [
                        {
                            "id": step.id,
                            "name": step.name,
                            "type": step.type.value,
                            "sequence": idx,
                            "inputs": step.inputs
                        }
                        for idx, step in enumerate(all_steps)
                    ],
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

            # Execute workflow items in order (each item can be a Step or StepGroup)
            for index, item in enumerate(input.workflow_definition.items):
                workflow.logger.info(
                    f"🔍 Processing item {index + 1}/{len(input.workflow_definition.items)}",
                    extra={
                        "item_type": "Step" if isinstance(item, Step) else "StepGroup",
                        "item_id": item.id,
                        "item_name": item.name,
                        "is_step_group": isinstance(item, StepGroup)
                    }
                )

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

                # Execute based on item type
                if isinstance(item, Step):
                    workflow.logger.info(f"  ➡️  Executing as Step: {item.name}")
                    await self._execute_step(item, input, step_group=None)
                elif isinstance(item, StepGroup):
                    workflow.logger.info(
                        f"  ➡️  Executing as StepGroup: {item.name}",
                        extra={
                            "group_type": getattr(item, 'type', None),
                            "strategy": getattr(item, 'strategy', None),
                            "step_count": len(item.steps) if hasattr(item, 'steps') else 0
                        }
                    )
                    self.state.current_step_group_index = index
                    await self._execute_step_group(item, input)

            # Mark as completed (if not cancelled)
            if not self._is_cancelled:
                # Determine final workflow status based on step outcomes
                workflow_status, entity_status = await self._compute_final_status()

                workflow.logger.info(f"🔍 [WORKFLOW-COMPLETION] Computed statuses: workflow={workflow_status}, entity={entity_status}")

                self.state.status = WorkflowStatus.COMPLETED if workflow_status == "completed" else WorkflowStatus.FAILED

                await self._track_event(
                    event_type="workflow_completed" if workflow_status == "completed" else "workflow_failed",
                    metadata={
                        "completed_steps": len(self.state.completed_steps),
                        "failed_steps": len(self.state.failed_steps),
                        "duration_seconds": (workflow.now() - start_time).total_seconds(),
                        "final_status": workflow_status
                    }
                )

                # Update workflow_run status in database
                workflow.logger.info(
                    f"🔍 [WORKFLOW-COMPLETION] ═════════════════════════════════════════════════════════════\n"
                    f"🔍 [WORKFLOW-COMPLETION] CALLING ACTIVITY: record_workflow_completed\n"
                    f"🔍 [WORKFLOW-COMPLETION]   - workflow_run_id: {self.workflow_run_id}\n"
                    f"🔍 [WORKFLOW-COMPLETION]   - status: '{workflow_status}'\n"
                    f"🔍 [WORKFLOW-COMPLETION]   - entity_id: {input.entity_id}\n"
                    f"🔍 [WORKFLOW-COMPLETION]   - task_queue: {ACTIVITY_TASK_QUEUE}\n"
                    f"🔍 [WORKFLOW-COMPLETION] ═════════════════════════════════════════════════════════════"
                )

                await workflow.execute_activity(
                    "record_workflow_completed",
                    args=[{
                        "workflow_run_id": str(self.workflow_run_id),
                        "status": workflow_status,
                        "outputs": self.state.outputs,
                        "final_comments": f"Workflow finished with status: {workflow_status}"
                    }],
                    task_queue=ACTIVITY_TASK_QUEUE,
                    start_to_close_timeout=timedelta(seconds=30),
                    retry_policy=RetryPolicy(
                        maximum_attempts=3,
                        initial_interval=timedelta(seconds=1)
                    )
                )

                workflow.logger.info(
                    f"🔍 [WORKFLOW-COMPLETION] ✅ Activity 'record_workflow_completed' returned successfully"
                )

                # Note: Entity status updates are handled by record_workflow_completed activity
                # via CapExWorkflowLifecycleHandler.on_workflow_completed()
                # This ensures status is only updated after ALL approvals are complete
                workflow.logger.info(f"🔍 [WORKFLOW-COMPLETION] Entity {input.entity_id} status should now be updated by lifecycle handler")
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
            f"🔧 Executing step group: {step_group.name}",
            extra={
                "group_name": step_group.name,
                "execution_type": step_group.execution_type.value,
                "step_count": len(step_group.steps),
                "has_type_attr": hasattr(step_group, 'type'),
                "group_type": getattr(step_group, 'type', None),
                "has_strategy": hasattr(step_group, 'strategy'),
                "strategy": getattr(step_group, 'strategy', None),
                "has_expansion_config": hasattr(step_group, 'expansion_config')
            }
        )

        # Check if this is an approval_chain (dynamic step group)
        workflow.logger.info(
            f"🔍 Checking if approval_chain: hasattr(type)={hasattr(step_group, 'type')}, "
            f"type={getattr(step_group, 'type', 'NO_TYPE')}"
        )

        if hasattr(step_group, 'type') and step_group.type == "approval_chain":
            workflow.logger.info(
                f"🔗 Detected approval_chain group: {step_group.name}",
                extra={
                    "strategy": step_group.strategy if hasattr(step_group, 'strategy') else None,
                    "group_id": step_group.id
                }
            )

            # Create a temporary Step object for approval_chain expansion
            from flow.core.models import Step as FlowStep, StepType
            approval_chain_step = FlowStep(
                id=step_group.id,
                name=step_group.name,
                type=StepType.APPROVAL_CHAIN,
                agent_type="approval_chain_executor",
                inputs={},
                metadata={
                    "strategy": step_group.strategy if hasattr(step_group, 'strategy') else None,
                    "expansion_config": step_group.expansion_config if hasattr(step_group, 'expansion_config') else {}
                }
            )

            # Execute approval chain expansion (creates step_runs in DB)
            expansion_result = await execute_step_with_agent(
                step=approval_chain_step,
                workflow_run_id=self.workflow_run_id,
                workflow_input=workflow_input,
                workflow_state=self.state,
                approval_decisions=self._approval_decisions,
                wait_for_approval_func=self._wait_for_approval
            )

            # Get expanded step IDs from result
            expanded_step_ids = expansion_result.outputs.get("expanded_step_ids", [])

            workflow.logger.info(
                f"Approval chain expanded - executing {len(expanded_step_ids)} step_runs sequentially",
                extra={
                    "approval_chain_id": step_group.id,
                    "expanded_step_ids": expanded_step_ids
                }
            )

            # Execute each expanded step_run sequentially
            for step_id in expanded_step_ids:
                # Load step_run from database
                from flow.core.models import Step as FlowStep, StepType

                step_run_data = await workflow.execute_activity(
                    "load_step_for_execution",
                    args=[{
                        "workflow_run_id": str(self.workflow_run_id),
                        "step_id": step_id
                    }],
                    task_queue=ACTIVITY_TASK_QUEUE,
                    start_to_close_timeout=timedelta(seconds=10)
                )

                # Convert to Step object
                expanded_step = FlowStep(
                    id=step_run_data["step_id"],
                    name=step_run_data["step_name"],
                    type=StepType.APPROVAL,
                    agent_type=step_run_data.get("agent_type", "approval_agent"),
                    inputs=step_run_data.get("inputs", {}),
                    metadata=step_run_data.get("metadata", {})
                )

                # Execute expanded step (will wait for approval)
                workflow.logger.info(
                    f"Executing expanded approval step: {expanded_step.name}",
                    extra={"step_id": step_id}
                )

                await self._execute_step(expanded_step, workflow_input, step_group=None)

                # Check if rejected - stop chain
                if step_id in self.state.failed_steps:
                    workflow.logger.warning(
                        f"Approval chain stopped - step rejected",
                        extra={"rejected_step_id": step_id}
                    )
                    break

            return  # Done with approval_chain - exit early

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

    # ═══════════════════════════════════════════════════════════════════════════
    # STEP EXECUTION: Individual Step Processing (Regular, Approval, Conditional)
    # ═══════════════════════════════════════════════════════════════════════════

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
            approval_decision = None
            if step.type.value == "approval":
                workflow.logger.info(f"🔍 [APPROVAL-FLOW] Step {step.id} is approval type - waiting for decision")

                # Approval steps need to wait for signals
                approval_decision = await self._wait_for_approval(step, None)

                workflow.logger.info(f"🔍 [APPROVAL-FLOW] Received decision='{approval_decision}' for step {step.id}")

                # Handle rejection - stop workflow with rejected status
                if approval_decision == "rejected":
                    workflow.logger.info(f"❌ [REJECTION-FLOW] Step {step.id} was REJECTED - stopping workflow immediately")

                    # Mark as rejected (not failed or completed)
                    self.state.failed_steps.append(step.id)

                    # Calculate rejection time and duration
                    step_end_time = workflow.now()
                    duration_seconds = (step_end_time - self.state.start_time).total_seconds()

                    workflow.logger.info(f"❌ [REJECTION-FLOW] Calling record_workflow_completed with status='rejected'")

                    # Update workflow run status to rejected
                    await workflow.execute_activity(
                        "record_workflow_completed",
                        args=[{
                            "workflow_run_id": str(self.workflow_run_id),
                            "status": "rejected",
                            "outputs": self.state.outputs,
                            "final_comments": "Workflow rejected during approval"
                        }],
                        task_queue=ACTIVITY_TASK_QUEUE,
                        start_to_close_timeout=timedelta(seconds=30)
                    )

                    workflow.logger.info(f"❌ [REJECTION-FLOW] Returning WorkflowOutput with status=FAILED, error='Workflow rejected during approval'")

                    # Return rejected workflow output
                    return WorkflowOutput(
                        workflow_run_id=self.workflow_run_id,
                        status=WorkflowStatus.FAILED,  # Use FAILED as enum doesn't have REJECTED
                        completed_steps=self.state.completed_steps,
                        failed_steps=self.state.failed_steps,
                        outputs=self.state.outputs,
                        error="Workflow rejected during approval",
                        duration_seconds=duration_seconds
                    )

                elif approval_decision == "approved":
                    workflow.logger.info(f"✅ [APPROVAL-FLOW] Step {step.id} was APPROVED - continuing to mark step as completed")
                else:
                    workflow.logger.warning(f"⚠️ [APPROVAL-FLOW] Unexpected decision value: '{approval_decision}' for step {step.id}")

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

            # Update step status based on step type
            # Approval steps should be marked as "approved", others as "completed"
            step_status = "approved" if step.type.value == "approval" and approval_decision == "approved" else "completed"
            await self._update_step_status(
                step_id=step.id,
                status=step_status,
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
        """Execute a regular (non-approval) step via activity (wrapper)"""
        return await execute_regular_step(
            step,
            self.workflow_run_id,
            workflow_input,
            self.state
        )

    async def _wait_for_approval(self, step: Step, agent: Any):
        """Wait for approval decision signal (wrapper)"""
        return await wait_for_approval_decision(
            step,
            self.workflow_run_id,
            self._approval_decisions,
            self.state,
            self._track_event,
            self._update_step_status
        )

    # ═══════════════════════════════════════════════════════════════════════════
    # CONDITION EVALUATION: Step Execution Rules & Branching Logic
    # ═══════════════════════════════════════════════════════════════════════════

    async def _evaluate_step_conditions(self, step: Step) -> bool:
        """Evaluate whether a step should execute based on conditions (wrapper)"""
        return await evaluate_step_conditions(step, self.state)

    async def _compute_final_status(self) -> tuple[str, str]:
        """
        Compute final workflow and entity status based on step statuses.

        Returns:
            tuple: (workflow_status, entity_status)

        Logic:
            - Check actual step statuses in database, not just in-memory state
            - If any step is "rejected" -> workflow="rejected", entity="rejected"
            - If any step is "waiting" -> workflow="incomplete", entity="pending"
            - If any step is "failed" -> workflow="failed", entity="failed"
            - If all steps "completed"/"approved" -> workflow="completed", entity="approved"
        """
        workflow.logger.info(f"🔍 [COMPUTE-STATUS] Checking step statuses for workflow {self.workflow_run_id}")

        # Query actual step statuses from database
        step_statuses = await workflow.execute_activity(
            "get_workflow_step_statuses",
            args=[{"workflow_run_id": str(self.workflow_run_id)}],
            task_queue=ACTIVITY_TASK_QUEUE,
            start_to_close_timeout=timedelta(seconds=10)
        )

        workflow.logger.info(f"🔍 [COMPUTE-STATUS] Step statuses: {step_statuses}")

        # Check for rejected steps
        if any(s["status"] == "rejected" for s in step_statuses.get("steps", [])):
            workflow.logger.info(f"🔍 [COMPUTE-STATUS] Found rejected step -> workflow=rejected, entity=rejected")
            return ("rejected", "rejected")

        # Check for waiting or pending steps
        if any(s["status"] in ("waiting", "pending") for s in step_statuses.get("steps", [])):
            workflow.logger.warning(f"⚠️ [COMPUTE-STATUS] Found waiting/pending step -> workflow=incomplete, entity=pending")
            return ("incomplete", "pending")

        # Check for failed steps
        if any(s["status"] == "failed" for s in step_statuses.get("steps", [])):
            workflow.logger.info(f"🔍 [COMPUTE-STATUS] Found failed step -> workflow=failed, entity=failed")
            return ("failed", "failed")

        # All steps completed/approved
        workflow.logger.info(f"🔍 [COMPUTE-STATUS] All steps completed -> workflow=completed, entity=approved")
        return ("completed", "approved")

    # ═══════════════════════════════════════════════════════════════════════════
    # EVENT TRACKING & STATE MANAGEMENT
    # ═══════════════════════════════════════════════════════════════════════════

    async def _track_event(
        self,
        event_type: str,
        step_id: Optional[str] = None,
        step_name: Optional[str] = None,
        actor_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> None:
        """Track workflow events (wrapper)"""
        await track_workflow_event(
            self.workflow_run_id,
            event_type,
            step_id,
            step_name,
            actor_id,
            metadata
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
        """Update step status (wrapper)"""
        await update_step_status(
            self.workflow_run_id,
            step_id,
            status,
            started_at,
            completed_at,
            result,
            error_message
        )

    async def _update_state(self) -> None:
        """Update workflow state in database"""
        # State is tracked in workflow instance variables and persisted by Temporal
        # Database updates are handled by specific step tracking activities
        # This method is a no-op for now
        workflow.logger.debug("Workflow state updated in-memory (no DB activity needed)")

    # ═══════════════════════════════════════════════════════════════════════════
    # SIGNALS: External Control (Approval, Pause, Resume, Cancel)
    # ═══════════════════════════════════════════════════════════════════════════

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
            decided_at=decision.get("timestamp", current_time),
            project_selections=decision.get("project_selections")  # Required for donor budget reservation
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
            decided_at=decision.get("timestamp", current_time),
            project_selections=decision.get("selected_sources", [])  # Pass selected projects for donor budget reservation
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

    # ═══════════════════════════════════════════════════════════════════════════
    # QUERIES: State Inspection & Status Access
    # ═══════════════════════════════════════════════════════════════════════════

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

