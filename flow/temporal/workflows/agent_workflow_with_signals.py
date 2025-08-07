"""
Agent workflow with signals and queries support.
"""
from typing import Dict, Any, Optional, List
from datetime import datetime
import asyncio
import uuid

from temporalio import workflow
from temporalio.workflow import Info

from flow.temporal.workflows.agent_workflow import AgentWorkflow
from flow.core.models import WorkflowRun, StepRun, WorkflowDefinition
from flow.core.executor import execute_workflow
from flow.core.registry import agent_registry


@workflow.defn
class AgentWorkflowWithSignals:
    """
    Enhanced agent workflow with signals and queries.
    
    Supports:
    - Cancellation signal
    - Pause/Resume signals  
    - Status query
    - Step progress query
    """
    
    def __init__(self):
        """Initialize the workflow."""
        self.workflow_run = None
        self.workflow_context = {}
        self.is_cancelled = False
        self.is_paused = False
        self.cancel_reason = None
        self.current_step = None
        self.step_progress = []
        
    @workflow.run
    async def run(self, workflow_input: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute the agent workflow with signal handling.
        
        Args:
            workflow_input: Dictionary containing workflow configuration
                
        Returns:
            Dictionary with workflow results
        """
        info = workflow.info()
        workflow.logger.info(
            f"Starting agent workflow with signals: {info.workflow_id}",
            extra={"input": workflow_input}
        )
        
        try:
            # Parse workflow definition
            workflow_def_dict = workflow_input.get("workflow_definition", {})
            initial_context = workflow_input.get("initial_context", {})
            account_id = workflow_input.get("account_id")
            user_id = workflow_input.get("user_id")
            
            # Create WorkflowDefinition from dict
            workflow_def = WorkflowDefinition.from_dict(workflow_def_dict)
            
            # Initialize workflow context
            self.workflow_context = {
                **initial_context,
                "workflow_run_id": info.workflow_id,
                "account_id": account_id,
                "user_id": user_id,
                "temporal_run_id": info.run_id,
                "temporal_task_queue": info.task_queue
            }
            
            # Create workflow run
            await workflow.execute_activity(
                "create_workflow_run",
                {
                    "workflow_id": info.workflow_id,
                    "workflow_name": workflow_def.name,
                    "account_id": account_id,
                    "user_id": user_id,
                    "context": self.workflow_context
                },
                start_to_close_timeout=30
            )
            
            # Execute workflow with signal checks
            workflow_run, final_context = await self._execute_with_signals(
                workflow_def,
                self.workflow_context
            )
            
            # Store the workflow run
            self.workflow_run = workflow_run
            
            # Check if cancelled
            if self.is_cancelled:
                workflow_run.status = "cancelled"
                final_context["cancelled_reason"] = self.cancel_reason
            
            # Update workflow run status
            await workflow.execute_activity(
                "update_workflow_run",
                {
                    "workflow_id": info.workflow_id,
                    "status": workflow_run.status,
                    "outputs": final_context,
                    "completed_at": workflow_run.completed_at.isoformat() if workflow_run.completed_at else None
                },
                start_to_close_timeout=30
            )
            
            # Persist step runs
            for step_run in workflow_run.step_runs:
                await workflow.execute_activity(
                    "create_step_run",
                    {
                        "workflow_run_id": info.workflow_id,
                        "step": step_run.to_dict()
                    },
                    start_to_close_timeout=30
                )
            
            workflow.logger.info(
                f"Workflow completed with status: {workflow_run.status}",
                extra={"final_context": final_context}
            )
            
            return {
                "status": workflow_run.status,
                "workflow_run_id": workflow_run.id,
                "started_at": workflow_run.started_at.isoformat(),
                "completed_at": workflow_run.completed_at.isoformat() if workflow_run.completed_at else None,
                "outputs": final_context,
                "step_count": len(workflow_run.step_runs),
                "duration_seconds": (
                    (workflow_run.completed_at - workflow_run.started_at).total_seconds()
                    if workflow_run.completed_at else None
                ),
                "cancelled": self.is_cancelled,
                "cancel_reason": self.cancel_reason
            }
            
        except Exception as e:
            workflow.logger.error(
                f"Workflow failed with error: {str(e)}",
                exc_info=True
            )
            
            # Update workflow run as failed
            await workflow.execute_activity(
                "update_workflow_run",
                {
                    "workflow_id": info.workflow_id,
                    "status": "error",
                    "error": str(e),
                    "completed_at": datetime.utcnow().isoformat()
                },
                start_to_close_timeout=30
            )
            
            raise
    
    async def _execute_with_signals(
        self,
        workflow_def: WorkflowDefinition,
        context: Dict[str, Any]
    ) -> tuple[WorkflowRun, Dict[str, Any]]:
        """
        Execute workflow with signal handling.
        
        This is a custom implementation that checks for signals
        between step executions.
        """
        # Create workflow run
        workflow_run = WorkflowRun(
            id=context["workflow_run_id"],
            workflow_name=workflow_def.name,
            started_at=datetime.utcnow(),
            status="running",
            context=context,
            step_runs=[]
        )
        
        current_context = context.copy()
        
        # Execute steps with signal checks
        for group in workflow_def.step_groups:
            if self.is_cancelled:
                break
                
            # Wait if paused
            while self.is_paused:
                await workflow.wait_condition(lambda: not self.is_paused or self.is_cancelled)
                if self.is_cancelled:
                    break
            
            if self.is_cancelled:
                break
            
            # Execute group steps
            if group.execution_type == "parallel":
                # Execute steps in parallel
                tasks = []
                for step in group.steps:
                    if not self.is_cancelled:
                        self.current_step = step.id
                        # Here we would need to integrate with the actual executor
                        # For now, simulate step execution
                        step_run = StepRun(
                            id=str(uuid.uuid4()),
                            step_id=step.id,
                            step_name=step.name,
                            started_at=datetime.utcnow(),
                            status="success",
                            inputs={},
                            outputs={"simulated": True}
                        )
                        step_run.completed_at = datetime.utcnow()
                        workflow_run.step_runs.append(step_run)
                        self.step_progress.append(step.id)
            else:
                # Sequential execution
                for step in group.steps:
                    if self.is_cancelled:
                        break
                    
                    # Wait if paused
                    while self.is_paused:
                        await workflow.wait_condition(lambda: not self.is_paused or self.is_cancelled)
                        if self.is_cancelled:
                            break
                    
                    if self.is_cancelled:
                        break
                    
                    self.current_step = step.id
                    # Simulate step execution
                    step_run = StepRun(
                        id=str(uuid.uuid4()),
                        step_id=step.id,
                        step_name=step.name,
                        started_at=datetime.utcnow(),
                        status="success",
                        inputs={},
                        outputs={"simulated": True}
                    )
                    step_run.completed_at = datetime.utcnow()
                    workflow_run.step_runs.append(step_run)
                    self.step_progress.append(step.id)
        
        # Complete workflow run
        workflow_run.completed_at = datetime.utcnow()
        if self.is_cancelled:
            workflow_run.status = "cancelled"
        elif any(s.status == "error" for s in workflow_run.step_runs):
            workflow_run.status = "error"
        else:
            workflow_run.status = "success"
        
        return workflow_run, current_context
    
    @workflow.signal
    async def cancel(self, reason: str = "User requested cancellation"):
        """
        Cancel the workflow execution.
        
        Args:
            reason: Cancellation reason
        """
        workflow.logger.info(f"Cancellation requested: {reason}")
        self.is_cancelled = True
        self.cancel_reason = reason
    
    @workflow.signal
    async def pause(self):
        """Pause workflow execution."""
        workflow.logger.info("Workflow paused")
        self.is_paused = True
    
    @workflow.signal
    async def resume(self):
        """Resume workflow execution."""
        workflow.logger.info("Workflow resumed")
        self.is_paused = False
    
    @workflow.query
    def status(self) -> Dict[str, Any]:
        """
        Query workflow status.
        
        Returns:
            Current workflow status
        """
        return {
            "is_running": self.workflow_run is not None and self.workflow_run.status == "running",
            "is_cancelled": self.is_cancelled,
            "is_paused": self.is_paused,
            "current_step": self.current_step,
            "steps_completed": len(self.step_progress),
            "cancel_reason": self.cancel_reason
        }
    
    @workflow.query
    def get_step_progress(self) -> List[str]:
        """
        Get list of completed step IDs.
        
        Returns:
            List of completed step IDs
        """
        return self.step_progress.copy()