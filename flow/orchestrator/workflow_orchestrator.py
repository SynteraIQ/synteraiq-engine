"""
Temporal-based workflow orchestrator for agent-native approval engine.

This module implements the core workflow execution logic using Temporal,
managing step execution, state transitions, and approval flows.
"""
from typing import Dict, Any, List, Optional
from datetime import timedelta
from dataclasses import dataclass
from enum import Enum
import logging
import asyncio

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ApplicationError

# Import our workflow entities and services
# These will be used via activities to maintain Temporal's deterministic requirements
with workflow.unsafe.imports_passed_through():
    from core_platform.entities.core.workflow import WorkflowRunStatus, StepRunStatus
    from flow.framework.agent import AgentContext, AgentResult
    from flow.framework.registry import get_registry

logger = logging.getLogger(__name__)


class StepExecutionStatus(str, Enum):
    """Status of a step execution in the workflow."""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"
    WAITING_APPROVAL = "waiting_approval"


@dataclass
class StepExecutionResult:
    """Result of a step execution."""
    step_id: str
    status: StepExecutionStatus
    output: Dict[str, Any]
    error: Optional[str] = None
    approvals: List[str] = None
    next_step: Optional[str] = None


@dataclass
class WorkflowState:
    """Internal state of the workflow execution."""
    workflow_run_id: str
    current_step: Optional[str] = None
    completed_steps: List[str] = None
    failed_steps: List[str] = None
    context: Dict[str, Any] = None
    status: str = "running"
    
    def __post_init__(self):
        if self.completed_steps is None:
            self.completed_steps = []
        if self.failed_steps is None:
            self.failed_steps = []
        if self.context is None:
            self.context = {}


@workflow.defn(name="WorkflowAgent")
class WorkflowAgent:
    """
    Temporal workflow for orchestrating agent-based approval processes.
    
    This workflow manages the execution of multi-step approval processes,
    coordinating between different agents, handling approvals, and managing
    state transitions.
    """
    
    def __init__(self):
        self.state: Optional[WorkflowState] = None
        self.workflow_definition: Optional[Dict[str, Any]] = None
        self.retry_policy = RetryPolicy(
            initial_interval=timedelta(seconds=1),
            maximum_interval=timedelta(minutes=1),
            maximum_attempts=3,
            backoff_coefficient=2.0
        )
    
    @workflow.run
    async def run(self, workflow_run_id: str) -> Dict[str, Any]:
        """
        Main workflow execution method.
        
        Args:
            workflow_run_id: The ID of the workflow run to execute
            
        Returns:
            Dict containing the workflow execution result
        """
        workflow.logger.info(f"Starting workflow execution for run: {workflow_run_id}")
        
        # Initialize workflow state
        self.state = WorkflowState(workflow_run_id=workflow_run_id)
        
        try:
            # Load the WorkflowRun and related Workflow definition
            workflow_data = await self.load_workflow_run(workflow_run_id)
            
            # Extract workflow definition and context
            self.workflow_definition = workflow_data["workflow"]
            self.state.context = workflow_data["context"]
            
            # Update workflow status to running
            await workflow.execute_activity(
                "update_workflow_status",
                args=[workflow_run_id, WorkflowRunStatus.RUNNING.value],
                start_to_close_timeout=timedelta(seconds=10),
                retry_policy=self.retry_policy
            )
            
            # Iterate through workflow.flow, which is a list of group IDs
            flow = self.workflow_definition.get("flow", [])
            groups = self.workflow_definition.get("groups", [])
            workflow_result = {}
            
            for group_id in flow:
                # Lookup the group in workflow.groups
                group = next((g for g in groups if g["id"] == group_id), None)
                if not group:
                    workflow.logger.warning(f"Group {group_id} not found in workflow definition")
                    continue
                
                workflow.logger.info(f"Processing group: {group.get('name', group_id)}")
                
                # Pass it to run_step_group
                group_result = await self.run_step_group(group, self.state.context)
                
                # Store group result
                workflow_result[group_id] = group_result
                
                # Check if we should stop the workflow
                if group_result.get("stop_workflow", False):
                    workflow.logger.info(f"Workflow stopped by group {group_id}: {group_result.get('reason')}")
                    break
            
            # Finalize workflow
            await self._finalize_workflow(workflow_result)
            
            workflow.logger.info(f"Workflow {workflow_run_id} completed successfully")
            return {
                "status": "completed",
                "workflow_run_id": workflow_run_id,
                "completed_steps": self.state.completed_steps,
                "result": workflow_result
            }
            
        except Exception as e:
            workflow.logger.error(f"Workflow {workflow_run_id} failed: {str(e)}")
            await self._handle_workflow_failure(str(e))
            raise ApplicationError(f"Workflow execution failed: {str(e)}")
    
    async def load_workflow_run(self, workflow_run_id: str) -> Dict[str, Any]:
        """
        Mock function to load the WorkflowRun and related Workflow definition.
        
        In production, this would load from database using the Workflow entity.
        
        Args:
            workflow_run_id: The ID of the workflow run
            
        Returns:
            Dict containing workflow definition and context
        """
        workflow.logger.info(f"[MOCK] Loading workflow run: {workflow_run_id}")
        
        # In production, this would be:
        # workflow_run = await workflow_run_repository.get_by_id(workflow_run_id)
        # workflow_entity = await workflow_repository.get_by_id(workflow_run.workflow_id)
        # return {
        #     "workflow": workflow_entity,
        #     "context": workflow_run.context
        # }
        
        # Mock workflow entity data (simulating what would come from database)
        mock_workflow = {
            "workflow": {
                "id": "capex-approval-workflow",
                "name": "CapEx Approval Workflow",
                "flow": ["validation-group", "approval-group", "notification-group"],
                "groups": [
                    {
                        "id": "validation-group",
                        "name": "Validation Steps",
                        "type": "sequential",
                        "steps": ["validate-data", "check-budget"],
                        "stop_on_failure": True
                    },
                    {
                        "id": "approval-group", 
                        "name": "Approval Steps",
                        "type": "parallel",
                        "steps": ["manager-approval", "finance-approval"],
                        "stop_on_failure": False
                    },
                    {
                        "id": "notification-group",
                        "name": "Notification Steps",
                        "type": "sequential",
                        "steps": ["send-notifications"],
                        "stop_on_failure": False
                    }
                ],
                "steps": [
                    {
                        "id": "validate-data",
                        "name": "Validate Proposal Data",
                        "type": "validation",
                        "inputs": {"required_fields": ["amount", "description", "department"]}
                    },
                    {
                        "id": "check-budget",
                        "name": "Check Budget Availability",
                        "type": "validation",
                        "inputs": {"threshold": 1000000}
                    },
                    {
                        "id": "manager-approval",
                        "name": "Manager Approval",
                        "type": "approval",
                        "approvers": ["manager@example.com"],
                        "timeout_minutes": 1440
                    },
                    {
                        "id": "finance-approval",
                        "name": "Finance Team Approval",
                        "type": "approval",
                        "approvers": ["finance@example.com"],
                        "timeout_minutes": 2880
                    },
                    {
                        "id": "send-notifications",
                        "name": "Send Completion Notifications",
                        "type": "notification",
                        "inputs": {"template": "approval-complete"}
                    }
                ]
            },
            "context": {
                "target_entity_type": "CapExProposal",
                "target_entity_id": "proposal-123",
                "user_id": "user-456",
                "account_id": "account-789",
                "tenant_id": "tenant-001",
                "proposal_amount": 500000,
                "department": "Engineering"
            }
        }
        
        workflow.logger.info(f"[MOCK] Loaded workflow with {len(mock_workflow['workflow']['steps'])} steps")
        return mock_workflow
    
    
    async def run_step_group(self, group: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute all steps in a group based on execution type.
        
        Args:
            group: The group definition containing step IDs and execution config
            context: The workflow context passed through execution
            
        Returns:
            Group execution result with status and step outcomes
        """
        group_id = group["id"]
        step_ids = group.get("steps", [])
        group_type = group.get("type", "sequential")
        
        workflow.logger.info(f"Executing group {group_id} with {len(step_ids)} steps ({group_type})")
        
        # Get all steps from workflow definition
        all_steps = self.workflow_definition.get("steps", [])
        
        group_result = {
            "group_id": group_id,
            "steps_executed": [],
            "steps_failed": [],
            "results": []
        }
        
        results = []
        
        if group_type == "parallel":
            # Use asyncio.gather(...) to execute all steps concurrently
            workflow.logger.info(f"Executing {len(step_ids)} steps in parallel")
            
            # Create list of step execution coroutines
            step_tasks = []
            for step_id in step_ids:
                step = next((s for s in all_steps if s["id"] == step_id), None)
                if step:
                    step_tasks.append(self._execute_step(step))
                else:
                    workflow.logger.warning(f"Step {step_id} not found in workflow definition")
            
            # Execute all steps concurrently
            if step_tasks:
                results = await asyncio.gather(*step_tasks, return_exceptions=True)
                
                # Handle any exceptions that occurred
                for i, result in enumerate(results):
                    if isinstance(result, Exception):
                        workflow.logger.error(f"Step failed with exception: {result}")
                        results[i] = StepExecutionResult(
                            step_id=step_ids[i],
                            status=StepExecutionStatus.FAILED,
                            output={},
                            error=str(result)
                        )
        
        elif group_type == "sequential":
            # Loop through steps and await each one
            workflow.logger.info(f"Executing {len(step_ids)} steps sequentially")
            
            for step_id in step_ids:
                step = next((s for s in all_steps if s["id"] == step_id), None)
                if not step:
                    workflow.logger.warning(f"Step {step_id} not found in workflow definition")
                    continue
                
                # Execute step and await result
                result = await self._execute_step(step)
                results.append(result)
                
                # Stop on failure if configured
                if result.status == StepExecutionStatus.FAILED and group.get("stop_on_failure", True):
                    workflow.logger.info(f"Stopping group execution due to failed step: {step_id}")
                    break
                
                # Handle dynamic routing if next_step is specified
                if result.next_step:
                    workflow.logger.info(f"Dynamic routing to next step: {result.next_step}")
                    # Add the next step to the execution queue if not already present
                    if result.next_step not in step_ids:
                        step_ids.append(result.next_step)
        
        else:
            workflow.logger.warning(f"Unknown group type: {group_type}, defaulting to sequential")
            # Default to sequential execution
            for step_id in step_ids:
                step = next((s for s in all_steps if s["id"] == step_id), None)
                if step:
                    result = await self._execute_step(step)
                    results.append(result)
        
        # Process results
        for result in results:
            group_result["results"].append({
                "step_id": result.step_id,
                "status": result.status.value if hasattr(result.status, 'value') else str(result.status),
                "output": result.output,
                "error": result.error
            })
            
            if result.status == StepExecutionStatus.COMPLETED:
                group_result["steps_executed"].append(result.step_id)
                self.state.completed_steps.append(result.step_id)
            elif result.status == StepExecutionStatus.FAILED:
                group_result["steps_failed"].append(result.step_id)
                self.state.failed_steps.append(result.step_id)
        
        # Determine if workflow should stop
        if group_result["steps_failed"] and group.get("stop_on_failure", True):
            group_result["stop_workflow"] = True
            group_result["reason"] = f"Failed steps: {', '.join(group_result['steps_failed'])}"
        
        return group_result
    
    
    async def _execute_step(self, step: Dict[str, Any]) -> StepExecutionResult:
        """
        Execute a single workflow step using the agent registry.
        
        Process:
        1. Get the matching Step from workflow.steps
        2. Load the matching agent using registry.get(step.type)
        3. Create an AgentContext object with metadata
        4. Call await agent.run(context) and collect outputs
        5. Update step status in database
        
        Args:
            step: The step definition from workflow.steps
            
        Returns:
            StepExecutionResult with the execution outcome
        """
        step_id = step["id"]
        step_type = step.get("type", "approval")  # Default to approval type
        step_name = step.get("name", step_id)
        
        workflow.logger.info(f"Executing step: {step_name} (id: {step_id}, type: {step_type})")
        
        try:
            # Create initial step run status
            from datetime import datetime, timezone
            started_at = datetime.now(timezone.utc)
            
            await self.save_step_run_status({
                "workflow_run_id": self.state.workflow_run_id,
                "step_id": step_id,
                "status": StepRunStatus.PENDING.value,
                "started_at": started_at.isoformat()
            })
            
            # Load the matching agent using registry.get(step.type)
            registry = get_registry()
            agent = registry.get(step_type, name=step_name)
            
            if not agent:
                workflow.logger.warning(f"No agent found for type: {step_type}, using default approval agent")
                # Try to use a default agent or fail
                agent = registry.get("approval", name=step_name)  # Fallback to approval agent
                if not agent:
                    raise ValueError(f"No agent available for step type: {step_type}")
            
            # Create an AgentContext object with ALL required metadata
            agent_context = AgentContext(
                workflow_run_id=self.state.workflow_run_id,
                step_id=step_id,
                inputs=step.get("inputs", {}),
                context=self.state.context.copy(),  # Pass a copy to avoid mutations
                target_entity_type=self.state.context.get("target_entity_type", "CapExProposal"),
                target_entity_id=self.state.context.get("target_entity_id"),
                user_id=self.state.context.get("user_id"),
                account_id=self.state.context.get("account_id"),
                tenant_id=self.state.context.get("tenant_id")
            )
            
            # Add step-specific configuration to context
            agent_context.context.update({
                "step_name": step_name,
                "step_type": step_type,
                "step_config": step.get("config", {}),
                "approvers": step.get("approvers", []),
                "timeout_minutes": step.get("timeout_minutes", 1440),
                "required_approvals": step.get("required_approvals", 1),
                "workflow_name": self.workflow_definition.get("name"),
                "workflow_id": self.workflow_definition.get("id")
            })
            
            # Log context being passed to agent
            workflow.logger.info(f"Executing agent {agent.__class__.__name__} for step {step_id}")
            workflow.logger.debug(f"Agent context - workflow_run_id: {agent_context.workflow_run_id}, "
                                f"step_id: {agent_context.step_id}, "
                                f"inputs: {agent_context.inputs}")
            
            # Call await agent.run(context) and collect outputs
            agent_result = await agent.run(agent_context)
            
            # Update step status in database based on result
            completed_at = datetime.now(timezone.utc)
            final_status = StepRunStatus.APPROVED if agent_result.success else StepRunStatus.REJECTED
            
            await self.save_step_run_status({
                "workflow_run_id": self.state.workflow_run_id,
                "step_id": step_id,
                "status": final_status.value,
                "output": agent_result.data,
                "error": agent_result.error,
                "started_at": started_at.isoformat(),
                "completed_at": completed_at.isoformat()
            })
            
            # Update workflow context with agent outputs
            if agent_result.data:
                self.state.context.update(agent_result.data)
            
            # Create and return execution result
            return StepExecutionResult(
                step_id=step_id,
                status=StepExecutionStatus.COMPLETED if agent_result.success else StepExecutionStatus.FAILED,
                output=agent_result.data or {},
                error=agent_result.error,
                next_step=agent_result.next_step
            )
            
        except Exception as e:
            workflow.logger.error(f"Step {step_id} failed with exception: {str(e)}")
            
            # Update step status to error
            completed_at = datetime.now(timezone.utc)
            await self.save_step_run_status({
                "workflow_run_id": self.state.workflow_run_id,
                "step_id": step_id,
                "status": StepRunStatus.ERROR.value,
                "error": str(e),
                "started_at": started_at.isoformat() if 'started_at' in locals() else None,
                "completed_at": completed_at.isoformat()
            })
            
            return StepExecutionResult(
                step_id=step_id,
                status=StepExecutionStatus.FAILED,
                output={},
                error=str(e)
            )
    
    async def save_step_run_status(self, step_run: Dict[str, Any]):
        """
        Mock function to save step run status to database.
        
        In production, this would be a Temporal activity that updates the database.
        
        Args:
            step_run: StepRun object containing:
                - workflow_run_id: The workflow run ID
                - step_id: The step ID  
                - status: The step status
                - output: Optional output data
                - error: Optional error message
                - started_at: When the step started
                - completed_at: When the step completed
        """
        step_id = step_run.get("step_id")
        status = step_run.get("status")
        
        workflow.logger.info(f"[MOCK] Saving step run status: {step_id} -> {status}")
        
        if step_run.get("error"):
            workflow.logger.error(f"[MOCK] Step {step_id} error: {step_run.get('error')}")
        
        if step_run.get("output"):
            workflow.logger.debug(f"[MOCK] Step {step_id} output: {step_run.get('output')}")
        
        # Mock successful save
        workflow.logger.info(f"[MOCK] Step run status saved successfully for {step_id}")
        
        # In production, this would persist to database via activity
        return True
    
    # The following methods are kept for backward compatibility or special cases
    # In most cases, the _execute_step method with agent registry should be used
    
    async def _execute_agent_step(self, step: Dict[str, Any]) -> StepExecutionResult:
        """Execute an agent-based step."""
        step_id = step["id"]
        agent_name = step.get("agent", step_id)
        
        workflow.logger.info(f"Executing agent step: {agent_name}")
        
        # Prepare agent context
        context = {
            "workflow_run_id": self.state.workflow_run_id,
            "step_id": step_id,
            "inputs": step.get("inputs", {}),
            "context": self.state.context,
            "target_entity_type": self.state.context.get("target_entity_type"),
            "target_entity_id": self.state.context.get("target_entity_id")
        }
        
        # Execute agent via activity
        result = await workflow.execute_activity(
            "execute_agent",
            args=[agent_name, context],
            start_to_close_timeout=timedelta(minutes=5),
            retry_policy=self.retry_policy
        )
        
        # Update workflow context with agent output
        if result.get("data"):
            self.state.context.update(result["data"])
        
        return StepExecutionResult(
            step_id=step_id,
            status=StepExecutionStatus.COMPLETED if result.get("success") else StepExecutionStatus.FAILED,
            output=result.get("data", {}),
            error=result.get("error"),
            next_step=result.get("next_step")
        )
    
    async def _execute_approval_step(self, step: Dict[str, Any]) -> StepExecutionResult:
        """Execute an approval step."""
        step_id = step["id"]
        approvers = step.get("approvers", [])
        approval_count = step.get("approval_count", 1)
        timeout_minutes = step.get("timeout_minutes", 1440)  # Default 24 hours
        
        workflow.logger.info(f"Waiting for approval step: {step_id} from {approvers}")
        
        # Create approval request
        await workflow.execute_activity(
            "create_approval_request",
            args=[self.state.workflow_run_id, step_id, approvers],
            start_to_close_timeout=timedelta(seconds=30),
            retry_policy=self.retry_policy
        )
        
        # Wait for approval with timeout
        try:
            approval_result = await workflow.wait_condition(
                lambda: self._check_approval_received(step_id, approval_count),
                timeout=timedelta(minutes=timeout_minutes)
            )
            
            if approval_result:
                return StepExecutionResult(
                    step_id=step_id,
                    status=StepExecutionStatus.COMPLETED,
                    output={"approved": True, "approvers": approval_result},
                    approvals=approval_result
                )
            else:
                return StepExecutionResult(
                    step_id=step_id,
                    status=StepExecutionStatus.FAILED,
                    output={"approved": False},
                    error="Approval rejected or timed out"
                )
                
        except workflow.TimeoutError:
            workflow.logger.warning(f"Approval step {step_id} timed out")
            return StepExecutionResult(
                step_id=step_id,
                status=StepExecutionStatus.FAILED,
                output={"approved": False},
                error="Approval timed out"
            )
    
    async def _execute_decision_step(self, step: Dict[str, Any]) -> StepExecutionResult:
        """Execute a decision step that routes to different paths."""
        step_id = step["id"]
        conditions = step.get("conditions", {})
        
        workflow.logger.info(f"Executing decision step: {step_id}")
        
        # Evaluate conditions via activity
        decision_result = await workflow.execute_activity(
            "evaluate_decision",
            args=[conditions, self.state.context],
            start_to_close_timeout=timedelta(seconds=30),
            retry_policy=self.retry_policy
        )
        
        next_step = decision_result.get("next_step")
        
        return StepExecutionResult(
            step_id=step_id,
            status=StepExecutionStatus.COMPLETED,
            output={"decision": decision_result.get("decision"), "next_step": next_step},
            next_step=next_step
        )
    
    async def _execute_notification_step(self, step: Dict[str, Any]) -> StepExecutionResult:
        """Execute a notification step."""
        step_id = step["id"]
        recipients = step.get("recipients", [])
        template = step.get("template", "default")
        
        workflow.logger.info(f"Executing notification step: {step_id}")
        
        # Send notification via activity
        notification_result = await workflow.execute_activity(
            "send_notification",
            args=[recipients, template, self.state.context],
            start_to_close_timeout=timedelta(seconds=30),
            retry_policy=self.retry_policy
        )
        
        return StepExecutionResult(
            step_id=step_id,
            status=StepExecutionStatus.COMPLETED if notification_result.get("sent") else StepExecutionStatus.FAILED,
            output=notification_result,
            error=notification_result.get("error")
        )
    
    async def _check_approval_received(self, step_id: str, required_count: int) -> Optional[List[str]]:
        """
        Check if required approvals have been received.
        
        Args:
            step_id: The step ID to check
            required_count: Number of approvals required
            
        Returns:
            List of approver IDs if approved, None otherwise
        """
        # Query approval status via activity
        approval_status = await workflow.execute_activity(
            "check_approval_status",
            args=[self.state.workflow_run_id, step_id],
            start_to_close_timeout=timedelta(seconds=10),
            retry_policy=self.retry_policy
        )
        
        if approval_status.get("rejected"):
            return None
        
        approvals = approval_status.get("approvals", [])
        if len(approvals) >= required_count:
            return approvals
        
        return None
    
    async def _finalize_workflow(self, result: Dict[str, Any]):
        """Finalize the workflow execution."""
        workflow.logger.info("Finalizing workflow")
        
        # Determine final status
        if self.state.failed_steps:
            final_status = WorkflowRunStatus.REJECTED.value
        elif result.get("stopped_at_group"):
            final_status = WorkflowRunStatus.ON_HOLD.value
        else:
            final_status = WorkflowRunStatus.APPROVED.value
        
        # Update workflow status
        await workflow.execute_activity(
            "finalize_workflow",
            args=[self.state.workflow_run_id, final_status, result],
            start_to_close_timeout=timedelta(seconds=30),
            retry_policy=self.retry_policy
        )
    
    async def _handle_workflow_failure(self, error: str):
        """Handle workflow failure."""
        workflow.logger.error(f"Handling workflow failure: {error}")
        
        # Update workflow status to failed
        await workflow.execute_activity(
            "update_workflow_status",
            args=[self.state.workflow_run_id, WorkflowRunStatus.REJECTED.value, error],
            start_to_close_timeout=timedelta(seconds=10),
            retry_policy=self.retry_policy
        )


    # Signal handlers for external events
    @workflow.signal
    async def approve_step(self, step_id: str, approver_id: str):
        """Handle approval signal from external system."""
        workflow.logger.info(f"Received approval for step {step_id} from {approver_id}")
        # This signal can be used to trigger approval checks
    
    @workflow.signal
    async def reject_step(self, step_id: str, rejector_id: str, reason: str):
        """Handle rejection signal from external system."""
        workflow.logger.info(f"Received rejection for step {step_id} from {rejector_id}: {reason}")
        # This signal can be used to trigger rejection handling
    
    @workflow.signal
    async def pause_workflow(self):
        """Pause the workflow execution."""
        workflow.logger.info("Pausing workflow")
        self.state.status = "paused"
    
    @workflow.signal
    async def resume_workflow(self):
        """Resume the workflow execution."""
        workflow.logger.info("Resuming workflow")
        self.state.status = "running"