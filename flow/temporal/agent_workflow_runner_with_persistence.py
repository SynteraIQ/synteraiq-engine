"""
Enhanced Temporal workflow with database persistence.

This module extends AgentWorkflowRunner to persist workflow and step runs
to the database, providing full audit trail and resubmission capabilities.
"""
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone, timedelta
from uuid import uuid4
import json
import logging

from temporalio import workflow

from flow.framework.executor import execute_workflow, create_workflow, WorkflowDefinition
from flow.framework.runtime import WorkflowRun as RuntimeWorkflowRun, StepRun as RuntimeStepRun
from flow.temporal.workflow_activities import (
    create_workflow_run,
    update_workflow_run,
    create_step_run,
    update_step_run,
    bulk_create_step_runs
)


@workflow.defn
class AgentWorkflowRunnerWithPersistence:
    """
    Temporal workflow with database persistence for workflow runs.
    
    This enhanced version persists all workflow and step execution data
    to the database for audit, resubmission, and status tracking.
    """
    
    @workflow.run
    async def run(
        self,
        workflow_data: Dict[str, Any],
        context_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Execute workflow with full database persistence.
        
        Args:
            workflow_data: Workflow definition including workflow_id
            context_data: Initial context with account_id, user_id, etc.
            
        Returns:
            Execution results with persisted workflow_run_id
        """
        # Generate workflow run ID
        workflow_run_id = str(uuid4())
        started_at = datetime.now(timezone.utc)
        
        # Log workflow start
        workflow.logger.info(
            f"Starting AgentWorkflowRunner with persistence",
            extra={
                "workflow_run_id": workflow_run_id,
                "workflow_name": workflow_data.get("name", "Unknown"),
                "account_id": context_data.get("account_id"),
                "user_id": context_data.get("user_id")
            }
        )
        
        # Track database step run IDs
        db_step_run_ids = {}
        
        try:
            # 1. Create WorkflowRun in database
            workflow_run_data = {
                "id": workflow_run_id,
                "workflow_id": workflow_data.get("workflow_id"),  # Reference to Workflow entity
                "template_id": context_data.get("template_id"),
                "target_entity_type": context_data.get("target_entity_type", "Generic"),
                "target_entity_id": context_data.get("target_entity_id", str(uuid4())),
                "status": "running",
                "started_at": started_at.isoformat(),
                "context": context_data,
                "account_id": context_data.get("account_id"),
                "created_by": context_data.get("user_id")
            }
            
            # Persist to database
            await workflow.execute_activity(
                create_workflow_run,
                workflow_run_data,
                start_to_close_timeout=timedelta(seconds=10)
            )
            
            workflow.logger.info(f"Created WorkflowRun in database: {workflow_run_id}")
            
            # 2. Parse workflow definition
            workflow_def = create_workflow(workflow_data)
            
            # 3. Pre-create StepRuns for all steps (for better tracking)
            step_runs_to_create = []
            for step in workflow_def.steps:
                step_run_id = str(uuid4())
                db_step_run_ids[step.id] = step_run_id
                
                step_runs_to_create.append({
                    "id": step_run_id,
                    "workflow_run_id": workflow_run_id,
                    "step_id": step.id,
                    "status": "pending",
                    "started_at": datetime.now(timezone.utc).isoformat(),
                    "inputs": step.inputs
                })
            
            # Bulk create step runs
            if step_runs_to_create:
                await workflow.execute_activity(
                    bulk_create_step_runs,
                    step_runs_to_create,
                    start_to_close_timeout=timedelta(seconds=10)
                )
                workflow.logger.info(f"Created {len(step_runs_to_create)} StepRuns in database")
            
            # 4. Execute workflow with our engine
            enriched_context = self._enrich_context(context_data, workflow_run_id)
            
            # Add hook to update step runs during execution
            enriched_context["_db_step_run_ids"] = db_step_run_ids
            enriched_context["_update_step_callback"] = self._create_step_update_callback()
            
            runtime_workflow_run, final_context = await execute_workflow(workflow_def, enriched_context)
            
            # 5. Update StepRuns with results
            for step_run in runtime_workflow_run.steps:
                if step_run.step_id in db_step_run_ids:
                    await workflow.execute_activity(
                        update_step_run,
                        db_step_run_ids[step_run.step_id],
                        step_run.status,
                        step_run.outputs,
                        step_run.completed_at.isoformat() if step_run.completed_at else None,
                        step_run.error,
                        start_to_close_timeout=timedelta(seconds=10)
                    )
            
            # 6. Update WorkflowRun with final status
            final_status = "success" if runtime_workflow_run.status == "success" else "error"
            await workflow.execute_activity(
                update_workflow_run,
                workflow_run_id,
                final_status,
                runtime_workflow_run.completed_at.isoformat() if runtime_workflow_run.completed_at else None,
                None if final_status == "success" else "Workflow completed with errors",
                self._extract_outputs(final_context),
                start_to_close_timeout=timedelta(seconds=10)
            )
            
            workflow.logger.info(
                f"Workflow execution completed and persisted",
                extra={
                    "workflow_run_id": workflow_run_id,
                    "status": final_status,
                    "duration_ms": runtime_workflow_run.total_duration_ms
                }
            )
            
            # Build response
            return self._build_response(runtime_workflow_run, final_context, workflow_run_id)
            
        except Exception as e:
            # Log and persist error
            workflow.logger.error(
                f"Workflow execution failed",
                extra={
                    "workflow_run_id": workflow_run_id,
                    "error": str(e)
                }
            )
            
            # Update workflow run with error
            try:
                await workflow.execute_activity(
                    update_workflow_run,
                    workflow_run_id,
                    "error",
                    datetime.now(timezone.utc).isoformat(),
                    str(e),
                    None,
                    start_to_close_timeout=timedelta(seconds=10)
                )
            except:
                pass  # Best effort
            
            # Return error response
            return {
                "status": "error",
                "workflow_run_id": workflow_run_id,
                "error": str(e),
                "error_type": type(e).__name__
            }
    
    def _enrich_context(self, context_data: Dict[str, Any], workflow_run_id: str) -> Dict[str, Any]:
        """Enrich context with metadata."""
        enriched = context_data.copy()
        
        enriched["_workflow_metadata"] = {
            "workflow_run_id": workflow_run_id,
            "temporal_workflow_id": workflow.info().workflow_id,
            "temporal_run_id": workflow.info().run_id,
            "started_at": datetime.now(timezone.utc).isoformat()
        }
        
        # Merge inputs if provided
        if "inputs" in context_data:
            enriched.update(context_data["inputs"])
        
        return enriched
    
    def _extract_outputs(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """Extract outputs from final context."""
        outputs = {}
        
        # Collect step outputs
        for key, value in context.items():
            if key.startswith("step_") and not key.startswith("step_run"):
                outputs[key] = value
        
        # Add explicit outputs
        if "outputs" in context:
            outputs.update(context["outputs"])
        
        return outputs
    
    def _create_step_update_callback(self):
        """Create callback for real-time step updates."""
        async def update_callback(step_id: str, status: str, outputs: Dict = None):
            # This would be called during execution to update step status in real-time
            # For MVP, we update after completion
            pass
        return update_callback
    
    def _build_response(
        self,
        runtime_workflow_run: RuntimeWorkflowRun,
        final_context: Dict[str, Any],
        workflow_run_id: str
    ) -> Dict[str, Any]:
        """Build response with persistence info."""
        # Extract step summaries
        steps = [
            {
                "step_id": step.step_id,
                "name": step.name,
                "status": step.status,
                "duration_ms": step.duration_ms,
                "has_outputs": bool(step.outputs),
                "error": step.error
            }
            for step in runtime_workflow_run.steps
        ]
        
        return {
            "status": runtime_workflow_run.status,
            "workflow_run_id": workflow_run_id,  # Persisted ID
            "workflow_name": runtime_workflow_run.workflow_name,
            "started_at": runtime_workflow_run.started_at.isoformat() if runtime_workflow_run.started_at else None,
            "completed_at": runtime_workflow_run.completed_at.isoformat() if runtime_workflow_run.completed_at else None,
            "total_duration_ms": runtime_workflow_run.total_duration_ms,
            "outputs": self._extract_outputs(final_context),
            "steps": steps,
            "summary": runtime_workflow_run.get_summary(),
            "persisted": True,  # Indicates data is in database
            "metadata": {
                "account_id": final_context.get("account_id"),
                "user_id": final_context.get("user_id"),
                "temporal_workflow_id": workflow.info().workflow_id,
                "temporal_run_id": workflow.info().run_id
            }
        }