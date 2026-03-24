"""
Definition Executor Workflow - Database-Driven Temporal Workflow

Executes workflow definitions stored in the database through dynamic agent resolution.
Supports multi-domain workflows (Finance, HR, Procurement, etc.) with conditional logic,
parallel/sequential execution, and comprehensive state management.

Features:
- Database-driven execution (executes persisted step runs)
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
from flow.core.models import Step, WorkflowStatus
# Import workflow helpers (extracted logic modules)
from flow.temporal.workflows.helpers import (
    track_workflow_event,
    update_step_status,
    wait_for_approval_decision,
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
    - Executes pre-expanded step runs stored in the database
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
    # MAIN ORCHESTRATION: Workflow Entry Point & Step Run Execution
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
        # Workflow name for logging - use entity type and run ID
        self.workflow_name = f"{input.entity_type} Workflow Run {self.workflow_run_id}"
        self.state.status = WorkflowStatus.RUNNING
        # Merge additional context without letting a stray empty `entity` wipe the snapshot
        merged_extra = dict(input.context or {})
        incoming_entity = merged_extra.pop("entity", None)
        entity_snapshot = {**(incoming_entity or {}), **(input.entity_data or {})}
        self.state.context = {
            "entity": entity_snapshot,
            "entity_type": input.entity_type,
            "entity_id": str(input.entity_id),
            "workspace_id": str(input.workspace_id),
            "account_id": str(input.account_id),
            "workflow_run_id": str(self.workflow_run_id),  # Added for agent access
            "started_by": str(input.started_by),
            "variables": {},
            "outputs": {},
            # cross_util_request_id, cross_util_type, run_number, etc.
            **merged_extra,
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
            f"🏢 Account: {input.account_id}\n"
            f"🏢 Workspace: {input.workspace_id}\n"
            f"👤 Started By: {input.started_by}\n"
            f"⏰ Start Time: {start_time.isoformat() if start_time else 'N/A'}\n"
            f"{'='*80}"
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

            # Query step_runs from database (already created at submission time, ordered by sequence)
            # This is the source of truth for execution - approval chains are already expanded
            workflow.logger.info("📋 Loading step_runs from database...")
            step_runs_result = await workflow.execute_activity(
                "get_step_runs_for_workflow_run",
                args=[{
                    "workflow_run_id": str(self.workflow_run_id)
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

            all_step_runs = step_runs_result.get("step_runs", [])

            # Filter out child steps (those with parent_group_id) - they are executed in nested mode
            step_runs = [
                sr for sr in all_step_runs
                if not sr.get("parent_group_id")  # Only top-level steps (no parent)
            ]

            workflow.logger.info(
                f"✅ Loaded {len(all_step_runs)} total step_runs from database, "
                f"{len(step_runs)} top-level steps (filtered out {len(all_step_runs) - len(step_runs)} child steps)",
                extra={
                    "workflow_run_id": str(self.workflow_run_id),
                    "total_step_count": len(all_step_runs),
                    "top_level_step_count": len(step_runs),
                    "child_step_count": len(all_step_runs) - len(step_runs)
                }
            )

            if not step_runs:
                # Transaction may not have propagated yet -- wait and retry
                _max_retries = 3
                for _attempt in range(1, _max_retries + 1):
                    workflow.logger.warning(
                        f"⏳ No step_runs found (attempt {_attempt}/{_max_retries}), "
                        f"waiting for transaction commit...",
                        extra={"workflow_run_id": str(self.workflow_run_id)}
                    )
                    await asyncio.sleep(2)
                    step_runs_result = await workflow.execute_activity(
                        "get_step_runs_for_workflow_run",
                        args=[{"workflow_run_id": str(self.workflow_run_id)}],
                        task_queue=ACTIVITY_TASK_QUEUE,
                        start_to_close_timeout=timedelta(seconds=30),
                    )
                    all_step_runs = step_runs_result.get("step_runs", [])
                    step_runs = [
                        sr for sr in all_step_runs
                        if not sr.get("parent_group_id")
                    ]
                    if step_runs:
                        workflow.logger.info(
                            f"✅ Found {len(step_runs)} step_runs on retry attempt {_attempt}"
                        )
                        break
                else:
                    raise ValueError(
                        f"No top-level step_runs found for workflow_run_id {self.workflow_run_id} "
                        f"after {_max_retries} retries. "
                        f"Step_runs should have been created at submission time."
                    )

            # Execute step_runs in sequence (already ordered by sequence from database)
            # Only top-level steps are processed here - children are executed in nested mode
            index = 0
            while index < len(step_runs):
                step_run_data = step_runs[index]
                step_definition_id = step_run_data.get("step_definition_id")
                step_name = step_run_data.get("step_name")
                step_type = step_run_data.get("step_type")
                step_status = step_run_data.get("status")
                self.state.current_step_group_index = index

                workflow.logger.info(
                    f"🔍 Processing step_run {index + 1}/{len(step_runs)}: {step_name}",
                    extra={
                        "step_definition_id": step_definition_id,
                        "step_name": step_name,
                        "step_type": step_type,
                        "step_status": step_status,
                        "sequence": step_run_data.get("sequence")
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

                # Skip if already completed or failed
                if step_status in ["completed", "failed", "skipped"]:
                    workflow.logger.info(
                        f"  ⏭️  Skipping step (status: {step_status}): {step_name}",
                        extra={"step_definition_id": step_definition_id}
                    )
                    if step_status == "completed":
                        self.state.completed_steps.append(step_definition_id)
                    elif step_status == "failed":
                        self.state.failed_steps.append(step_definition_id)
                    index += 1
                    continue

                # Execute step_run - load full step_run from database and convert to Step object
                workflow.logger.info(f"  ➡️  Executing step: {step_name}")
                await self._execute_step_run(step_run_data, input)

                # After execution, move to next step
                # NOTE: approval_chain handling is now done in _execute_step()
                # Children are executed in nested mode, not inserted into main queue
                index += 1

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
                        "cancelled_at_step_index": self.state.current_step_group_index
                    }
                )

                # Update workflow_run status to cancelled in database
                await workflow.execute_activity(
                    "record_workflow_completed",
                    args=[{
                        "workflow_run_id": str(self.workflow_run_id),
                        "status": "cancelled",
                        "outputs": self.state.outputs,
                        "final_comments": f"Workflow cancelled at step index {self.state.current_step_group_index}"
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
                    "failed_at_step_index": self.state.current_step_group_index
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

    async def _execute_step_run(
        self,
        step_run_data: Dict[str, Any],
        workflow_input: WorkflowInput
    ) -> None:
        """
        Execute a persisted step_run by loading its latest context from the database
        and delegating to the standard step executor.
        """
        step_run_id = step_run_data.get("id")
        step_definition_id = step_run_data.get("step_definition_id")

        if not step_run_id or not step_definition_id:
            raise ValueError(
                f"Invalid step_run payload: id={step_run_id}, step_definition_id={step_definition_id}"
            )

        workflow.logger.info(
            "Loading step_run for execution",
            extra={
                "step_run_id": step_run_id,
                "step_definition_id": step_definition_id
            }
        )

        step_run_payload = await workflow.execute_activity(
            "load_step_for_execution",
            args=[{
                "workflow_run_id": str(self.workflow_run_id),
                "step_id": step_run_id
            }],
            task_queue=ACTIVITY_TASK_QUEUE,
            start_to_close_timeout=timedelta(seconds=10)
        )

        step_config = {
            "id": step_run_payload["step_id"],
            "name": step_run_payload["step_name"],
            "type": step_run_payload["step_type"],
            "agent_type": step_run_payload.get("agent_type", "entity_agent"),
            "inputs": step_run_payload.get("inputs", {}),
            "metadata": step_run_payload.get("metadata", {})
        }

        step = Step.from_dict(step_config)
        await self._execute_step(step, workflow_input)

    async def _execute_approval_chain_children(
        self,
        parent_step: Step,
        workflow_input: WorkflowInput
    ) -> None:
        """
        Execute all child steps within an approval_chain container.

        Children are executed in nested mode - not added to main queue.
        Parent completes only after all children finish.

        Args:
            parent_step: The approval_chain step (parent container)
            workflow_input: Original workflow input
        """
        workflow.logger.info(
            f"🔗 Entering nested execution for approval_chain: {parent_step.name}",
            extra={
                "parent_step_id": parent_step.id,
                "parent_step_name": parent_step.name
            }
        )

        # Load child StepRuns from database
        step_runs_result = await workflow.execute_activity(
            "get_step_runs_for_workflow_run",
            args=[{
                "workflow_run_id": str(self.workflow_run_id)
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

        all_step_runs = step_runs_result.get("step_runs", [])

        # Find children by parent_group_id (match parent step.id)
        child_step_runs = [
            sr for sr in all_step_runs
            if sr.get("parent_group_id") == parent_step.id
        ]

        if not child_step_runs:
            workflow.logger.warning(
                f"⚠️ No child steps found for approval_chain {parent_step.id}",
                extra={"parent_step_id": parent_step.id}
            )
            return

        # Sort by sequence
        child_step_runs.sort(key=lambda x: x.get("sequence", 0))

        workflow.logger.info(
            f"✅ Found {len(child_step_runs)} child step(s) to execute within container",
            extra={
                "parent_step_id": parent_step.id,
                "child_count": len(child_step_runs),
                "child_step_ids": [sr.get("step_definition_id") for sr in child_step_runs]
            }
        )

        # Execute each child step sequentially
        for child_step_run in child_step_runs:
            child_step_id = child_step_run.get("step_definition_id")
            child_status = child_step_run.get("status")
            child_name = child_step_run.get("step_name", "Unknown")

            # Skip if already completed/failed
            if child_status in ["completed", "failed", "skipped", "approved", "rejected"]:
                workflow.logger.info(
                    f"  ⏭️ Skipping child step (status: {child_status}): {child_name}",
                    extra={
                        "child_step_id": child_step_id,
                        "child_status": child_status
                    }
                )
                continue

            # Execute child step
            workflow.logger.info(
                f"  ➡️ Executing child step: {child_name}",
                extra={
                    "parent_step_id": parent_step.id,
                    "child_step_id": child_step_id,
                    "child_name": child_name
                }
            )

            try:
                await self._execute_step_run(child_step_run, workflow_input)

                # Reload to get updated status
                updated_result = await workflow.execute_activity(
                    "get_step_runs_for_workflow_run",
                    args=[{"workflow_run_id": str(self.workflow_run_id)}],
                    task_queue=ACTIVITY_TASK_QUEUE,
                    start_to_close_timeout=timedelta(seconds=10)
                )

                updated_runs = updated_result.get("step_runs", [])
                updated_child = next(
                    (sr for sr in updated_runs if sr.get("step_definition_id") == child_step_id),
                    None
                )

                if updated_child:
                    final_status = updated_child.get("status")
                    if final_status == "failed":
                        workflow.logger.error(
                            f"❌ Child step failed: {child_name}",
                            extra={
                                "child_step_id": child_step_id,
                                "parent_step_id": parent_step.id
                            }
                        )
                        # Continue to next child (can be made configurable to fail entire chain)
                    elif final_status in ["completed", "approved"]:
                        workflow.logger.info(
                            f"✅ Child step completed: {child_name}",
                            extra={
                                "child_step_id": child_step_id,
                                "child_status": final_status
                            }
                        )
            except Exception as e:
                workflow.logger.error(
                    f"❌ Error executing child step {child_name}: {e}",
                    exc_info=True,
                    extra={
                        "child_step_id": child_step_id,
                        "parent_step_id": parent_step.id,
                        "error": str(e)
                    }
                )
                # Continue to next child (can be made configurable)

        workflow.logger.info(
            f"✅ All children of approval_chain {parent_step.id} processed",
            extra={
                "parent_step_id": parent_step.id,
                "parent_step_name": parent_step.name,
                "total_children": len(child_step_runs)
            }
        )

    # ═══════════════════════════════════════════════════════════════════════════
    # STEP EXECUTION: Individual Step Processing (Regular, Approval, Conditional)
    # ═══════════════════════════════════════════════════════════════════════════

    async def _execute_step(
        self,
        step: Step,
        workflow_input: WorkflowInput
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

        # CRITICAL: Check if this is an approval_chain step BEFORE executing
        # Approval_chain steps should be expanded, not executed directly
        if step.type.value == "approval_chain":
            workflow.logger.info(
                f"🔗 Approval chain step detected - expanding instead of executing: {step.name}",
                extra={
                    "step_id": step.id,
                    "step_type": step.type.value
                }
            )

            # Expand approval_chain via activity (same as execute_approval_chain_expansion does)
            expansion_result: Dict[str, Any] = await workflow.execute_activity(
                "expand_approval_chain",
                args=[{
                    "workflow_run_id": str(self.workflow_run_id),
                    "step_id": step.id,
                    "workflow_context": self.state.context,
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
                f"  ✅ Approval chain expanded into {len(expanded_step_ids)} steps",
                extra={
                    "step_id": step.id,
                    "expanded_count": len(expanded_step_ids),
                    "expanded_step_ids": expanded_step_ids
                }
            )

            # Mark approval_chain step as running (waiting for children to complete)
            await self._update_step_status(
                step_id=step.id,
                status="running",
                started_at=workflow.now().replace(tzinfo=None)
            )

            # Track expansion event
            await self._track_event(
                event_type="step_started",
                step_id=step.id,
                step_name=step.name,
                metadata={
                    "step_type": step.type.value,
                    "expanded_count": len(expanded_step_ids),
                    "expanded_step_ids": expanded_step_ids,
                    "note": "Approval chain expanded - entering nested execution"
                }
            )

            # Enter nested execution mode - execute children within container
            await self._execute_approval_chain_children(
                parent_step=step,
                workflow_input=workflow_input
            )

            # Mark parent as completed (all children done)
            await self._update_step_status(
                step_id=step.id,
                status="completed",
                completed_at=workflow.now().replace(tzinfo=None)
            )
            self.state.completed_steps.append(step.id)

            # Track completion event
            await self._track_event(
                event_type="step_completed",
                step_id=step.id,
                step_name=step.name,
                metadata={
                    "step_type": step.type.value,
                    "expanded_count": len(expanded_step_ids),
                    "note": "Approval chain completed - all children finished"
                }
            )

            # Return early - don't execute as regular step
            return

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
            # For approval steps, skip completion recording - it will be recorded after approval decision
            is_approval_step = step.type.value == "approval"
            result = await self._execute_regular_step(step, workflow_input, skip_completion_recording=is_approval_step)

            # Check if step requires waiting for approval based on step type
            # Don't import agents in workflow - keep workflow deterministic
            approval_decision = None
            if is_approval_step:
                # NEW: Check if approval step is conditional and should be skipped
                if step.metadata.get("conditional") and step.metadata.get("when"):
                    condition = step.metadata["when"]
                    from flow.temporal.workflows.helpers.step_executor import _evaluate_condition

                    should_execute = _evaluate_condition(
                        condition,
                        self.state.context,
                        entity_type=workflow_input.entity_type
                    )

                    if not should_execute:
                        # When shortfall_exists is false: auto-approve SPG step (audit trail as approved, not skipped)
                        if condition == "shortfall_exists":
                            workflow.logger.info(
                                f"✅ Auto-approving approval step '{step.name}' | "
                                f"condition='{condition}' evaluated to False (no shortfall) | "
                                f"resolver={step.metadata.get('resolver')} | step_id={step.id}"
                            )
                            current_time = workflow.now().replace(tzinfo=None)
                            decision = ApprovalDecision(
                                step_id=step.id,
                                decision="approved",
                                actor_id=None,
                                comment="Auto-approved: No shortfall after intradepartmental selection",
                                decided_at=current_time,
                            )
                            self._approval_decisions[step.id] = decision
                            await self._update_step_status(
                                step_id=step.id,
                                status="approved",
                                completed_at=current_time,
                            )
                            self.state.completed_steps.append(step.id)
                            await self._track_event(
                                event_type="step_auto_approved",
                                step_id=step.id,
                                step_name=step.name,
                                metadata={
                                    "reason": "No shortfall after intradepartmental selection",
                                    "resolver": step.metadata.get("resolver"),
                                    "condition": condition,
                                },
                            )
                            return
                        # Other conditions: mark step as skipped
                        workflow.logger.info(
                            f"⏭️  Skipping approval step '{step.name}' | "
                            f"condition='{condition}' evaluated to False | "
                            f"resolver={step.metadata.get('resolver')} | "
                            f"step_id={step.id}"
                        )
                        await self._update_step_status(
                            step_id=step.id,
                            status="skipped",
                            completed_at=workflow.now().replace(tzinfo=None)
                        )
                        self.state.completed_steps.append(step.id)
                        await self._track_event(
                            event_type="step_skipped",
                            step_id=step.id,
                            step_name=step.name,
                            metadata={
                                "reason": f"Condition not met: {condition}",
                                "resolver": step.metadata.get('resolver'),
                                "condition": condition
                            }
                        )
                        return

                    workflow.logger.info(
                        f"✅ Condition met for approval step '{step.name}' | "
                        f"condition='{condition}' | "
                        f"resolver={step.metadata.get('resolver')} | "
                        f"step_id={step.id}"
                    )

                # Persist approval_requests before step becomes ``waiting`` (approver email reads this row).
                # Skip when wait_for_approval_decision auto-approves same HOD (cross-util) without a wait.
                _md = getattr(step, "metadata", None) or {}
                _rh = _md.get("requesting_hod_user_id")
                _dh = _md.get("donor_hod_user_id")
                _skip_approval_row = bool(_rh and _dh and str(_rh) == str(_dh))

                if result.status != "completed":
                    workflow.logger.error(
                        f"❌ Approval step agent execution failed | step_id={step.id} | error={result.error}"
                    )
                    raise RuntimeError(
                        result.error or f"Approval step {step.id} failed during agent execution"
                    )

                if not _skip_approval_row:
                    _approvers = (result.outputs or {}).get("approvers") or []
                    if not _approvers:
                        raise RuntimeError(
                            f"Approval step {step.id}: no approvers in agent outputs; cannot create approval_requests row"
                        )
                    _sinputs = step.inputs or {}
                    _create_result = await workflow.execute_activity(
                        "create_approval_request_activity",
                        args=[{
                            "workflow_run_id": str(self.workflow_run_id),
                            "step_id": step.id,
                            "assigned_to": list(_approvers),
                            "account_id": str(workflow_input.account_id),
                            "workspace_id": (
                                str(workflow_input.workspace_id)
                                if workflow_input.workspace_id
                                else None
                            ),
                            "title": f"Approval Required: {workflow_input.entity_type}",
                            "description": _sinputs.get("message") or "",
                            "timeout_hours": _sinputs.get("timeout_hours", 72),
                            "priority": _sinputs.get("priority", "normal"),
                            "entity_type": workflow_input.entity_type,
                            "entity_id": str(workflow_input.entity_id),
                            "submitter_id": str(workflow_input.started_by),
                        }],
                        task_queue=ACTIVITY_TASK_QUEUE,
                        start_to_close_timeout=timedelta(seconds=60),
                    )
                    if not _create_result.get("success"):
                        raise RuntimeError(
                            _create_result.get("error") or "create_approval_request_activity failed"
                        )
                    _merged_outputs = dict(result.outputs or {})
                    _merged_outputs["approval_request_id"] = _create_result.get("approval_request_id")
                    result = result.model_copy(update={"outputs": _merged_outputs})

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

                    # Track rejection event and persist step status
                    decision_obj = self._approval_decisions.get(step.id)
                    actor_id = (
                        str(decision_obj.actor_id) if decision_obj and decision_obj.actor_id else None
                    )
                    await self._track_event(
                        event_type="step_rejected",
                        step_id=step.id,
                        step_name=step.name,
                        metadata={
                            "decision": "rejected",
                            "actor_id": actor_id
                        }
                    )
                    # Set started_at to decided_at for rejected steps - this is when execution actually began
                    decided_at = None
                    if decision_obj and hasattr(decision_obj, 'decided_at') and decision_obj.decided_at:
                        decided_at = decision_obj.decided_at
                        # Convert to naive datetime if needed
                        if hasattr(decided_at, 'replace'):
                            decided_at = decided_at.replace(tzinfo=None) if decided_at.tzinfo else decided_at
                        else:
                            # If it's a string, parse it
                            from datetime import datetime
                            if isinstance(decided_at, str):
                                decided_at = datetime.fromisoformat(decided_at.replace('Z', '+00:00')).replace(tzinfo=None)

                    rejection_reason = (decision_obj.comment or "") if decision_obj else ""
                    # decided_by required for submitter notification (step_run_notifications._submitter_decision_from_result)
                    await self._update_step_status(
                        step_id=step.id,
                        status="rejected",
                        started_at=decided_at if decided_at else step_end_time.replace(tzinfo=None),
                        completed_at=step_end_time.replace(tzinfo=None),
                        result={
                            "decision": "rejected",
                            "actor_id": actor_id,
                            "decided_by": actor_id,
                            "rejection_reason": rejection_reason,
                            "comment": rejection_reason,
                        },
                    )
                    await self._update_state()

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
            merged_result = dict(result.outputs) if result.outputs else {}
            if step.type.value == "approval" and approval_decision == "approved":
                decision_obj = self._approval_decisions.get(step.id)
                if decision_obj:
                    merged_result["approval_notes"] = decision_obj.comment or ""
                    merged_result["decision"] = "approved"
                    aid = str(decision_obj.actor_id) if decision_obj.actor_id else None
                    merged_result["actor_id"] = aid
                    # Preserve decided_by from earlier handler update, or set from approver
                    merged_result["decided_by"] = merged_result.get("decided_by") or aid
            await self._update_step_status(
                step_id=step.id,
                status=step_status,
                completed_at=step_end_time.replace(tzinfo=None),
                result=merged_result
            )

            # Note: Parent chain completion check is done in main loop after step execution
            # to have access to step_run_data with parent_group_id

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

            # Propagate failure to halt workflow execution
            raise

    async def _execute_regular_step(
        self,
        step: Step,
        workflow_input: WorkflowInput,
        skip_completion_recording: bool = False
    ) -> StepExecutionResult:
        """Execute a regular (non-approval) step via activity (wrapper)"""
        return await execute_regular_step(
            step,
            self.workflow_run_id,
            workflow_input,
            self.state,
            skip_completion_recording=skip_completion_recording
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
        error_message: Optional[str] = None,
    ) -> None:
        """Update step status (wrapper)"""
        await update_step_status(
            self.workflow_run_id,
            step_id,
            status,
            started_at,
            completed_at,
            result,
            error_message,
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

        # Parse timestamp if provided as string, otherwise use current_time
        timestamp = decision.get("timestamp")
        if timestamp:
            if isinstance(timestamp, str):
                # Parse ISO format string to datetime
                # Handle 'Z' suffix (UTC) by replacing with +00:00
                iso_str = timestamp.replace('Z', '+00:00') if timestamp.endswith('Z') else timestamp
                try:
                    decided_at = datetime.fromisoformat(iso_str)
                except ValueError:
                    # Fallback to current_time if parsing fails
                    workflow.logger.warning(f"Failed to parse timestamp '{timestamp}', using current_time")
                    decided_at = current_time
            elif isinstance(timestamp, datetime):
                decided_at = timestamp
            else:
                decided_at = current_time
        else:
            decided_at = current_time

        approval_decision = ApprovalDecision(
            step_id=step_id,
            decision=decision.get("decision", "approved"),
            actor_id=UUID(decision.get("user_id")) if decision.get("user_id") else None,
            comment=decision.get("comment"),
            decided_at=decided_at,
            project_selections=decision.get("project_selections"),  # Required for donor budget reservation
            approved_amount=decision.get("approved_amount")  # Final approver only - if differs, triggers linked workflow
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

        # Parse timestamp if provided as string, otherwise use current_time
        timestamp = decision.get("timestamp")
        if timestamp:
            if isinstance(timestamp, str):
                # Parse ISO format string to datetime
                # Handle 'Z' suffix (UTC) by replacing with +00:00
                iso_str = timestamp.replace('Z', '+00:00') if timestamp.endswith('Z') else timestamp
                try:
                    decided_at = datetime.fromisoformat(iso_str)
                except ValueError:
                    # Fallback to current_time if parsing fails
                    workflow.logger.warning(f"Failed to parse timestamp '{timestamp}', using current_time")
                    decided_at = current_time
            elif isinstance(timestamp, datetime):
                decided_at = timestamp
            else:
                decided_at = current_time
        else:
            decided_at = current_time

        # Create approval decision with metadata containing selected sources
        approval_decision = ApprovalDecision(
            step_id=step_id,
            decision="approved",  # Editing and submitting means approval
            actor_id=UUID(decision.get("user_id")) if decision.get("user_id") else None,
            comment=decision.get("comment"),
            decided_at=decided_at,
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

        # Parse timestamp if provided as string, otherwise use current_time
        timestamp = decision.get("timestamp")
        if timestamp:
            if isinstance(timestamp, str):
                # Parse ISO format string to datetime
                # Handle 'Z' suffix (UTC) by replacing with +00:00
                iso_str = timestamp.replace('Z', '+00:00') if timestamp.endswith('Z') else timestamp
                try:
                    decided_at = datetime.fromisoformat(iso_str)
                except ValueError:
                    # Fallback to current_time if parsing fails
                    workflow.logger.warning(f"Failed to parse timestamp '{timestamp}', using current_time")
                    decided_at = current_time
            elif isinstance(timestamp, datetime):
                decided_at = timestamp
            else:
                decided_at = current_time
        else:
            decided_at = current_time

        approval_decision = ApprovalDecision(
            step_id=step_id,
            decision=decision_type,
            actor_id=UUID(decision.get("user_id")) if decision.get("user_id") else None,
            comment=decision.get("comment"),
            decided_at=decided_at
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

