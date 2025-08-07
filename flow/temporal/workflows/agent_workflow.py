"""
Agent-based Temporal workflow implementation.
"""
from typing import Dict, Any, Optional, List
from datetime import datetime
import asyncio
import uuid

from temporalio import workflow
from temporalio.workflow import Info

from flow.temporal.workflows.base import BaseWorkflow
from flow.core.models import WorkflowRun, StepRun, WorkflowDefinition
from flow.core.executor import execute_workflow
from flow.core.registry import agent_registry


@workflow.defn
class AgentWorkflow:
    """
    Temporal workflow that executes agent-based workflows.
    
    This workflow integrates the agent system with Temporal for
    distributed, reliable workflow execution.
    """
    
    def __init__(self):
        """Initialize the workflow."""
        self.workflow_run = None
        self.workflow_context = {}
        self.is_cancelled = False
        
    @workflow.run
    async def run(self, workflow_input: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute the agent workflow.
        
        Args:
            workflow_input: Dictionary containing:
                - workflow_definition: WorkflowDefinition dict
                - initial_context: Initial workflow context
                - account_id: Account ID
                - user_id: User ID
                
        Returns:
            Dictionary with workflow results
        """
        info = workflow.info()
        workflow.logger.info(
            f"Starting agent workflow: {info.workflow_id}",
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
            
            # Execute workflow with activities for persistence
            workflow.logger.info("Executing workflow definition")
            
            # Create workflow run activity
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
            
            # Execute the workflow
            workflow_run, final_context = await execute_workflow(
                workflow_def,
                self.workflow_context,
                agent_registry
            )
            
            # Store the workflow run
            self.workflow_run = workflow_run
            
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
                )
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