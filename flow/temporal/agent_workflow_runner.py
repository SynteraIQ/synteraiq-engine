"""
Temporal workflow wrapper for the agent-native workflow engine.

This module provides a Temporal workflow class that executes WorkflowDefinitions
using our workflow engine, enabling scalable production deployment with full
observability and durability.
"""
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone, timedelta
from uuid import uuid4
import json
import logging

from temporalio import workflow

from flow.framework.executor import execute_workflow, create_workflow, WorkflowDefinition
from flow.framework.runtime import WorkflowRun, StepRun
from flow.temporal.workflow_activities import (
    create_workflow_run,
    update_workflow_run,
    create_step_run,
    update_step_run,
    bulk_create_step_runs
)


@workflow.defn
class AgentWorkflowRunner:
    """
    Temporal workflow that executes agent-based workflows.
    
    This workflow class wraps our workflow engine to provide:
    - Distributed execution via Temporal
    - Automatic retry and failure handling
    - Workflow versioning and updates
    - Full observability and monitoring
    - Durable execution state
    """
    
    @workflow.run
    async def run(
        self,
        workflow_data: Dict[str, Any],
        context_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Execute a workflow definition using the agent workflow engine.
        
        Args:
            workflow_data: Dictionary containing workflow definition
                - name: Workflow name
                - steps: List of step definitions
                - groups: List of group definitions
                - flow: Execution flow order
            context_data: Initial context and metadata
                - account_id: Account identifier (optional)
                - user_id: User identifier (optional)
                - template_id: Template used (optional)
                - inputs: Initial input data
                
        Returns:
            Dictionary containing execution results:
                - status: Final workflow status
                - outputs: Workflow outputs
                - started_at: Start timestamp
                - completed_at: Completion timestamp
                - steps: List of step execution summaries
                - workflow_run_id: Unique run identifier
                - errors: Any errors encountered
        """
        # Generate workflow run ID
        workflow_run_id = str(uuid4())
        
        # Log workflow start
        workflow.logger.info(
            f"Starting AgentWorkflowRunner",
            extra={
                "workflow_run_id": workflow_run_id,
                "workflow_name": workflow_data.get("name", "Unknown"),
                "account_id": context_data.get("account_id"),
                "user_id": context_data.get("user_id"),
                "template_id": context_data.get("template_id")
            }
        )
        
        try:
            # Parse workflow_data into WorkflowDefinition
            workflow.logger.info(f"Parsing workflow definition with {len(workflow_data.get('steps', []))} steps")
            workflow_def = create_workflow(workflow_data)
            
            # Enrich context with metadata
            enriched_context = self._enrich_context(context_data, workflow_run_id)
            
            # Log execution plan
            execution_plan = workflow_def.get_execution_plan()
            workflow.logger.info(
                f"Execution plan created with {len(execution_plan)} groups",
                extra={
                    "groups": [{"id": g.id, "type": g.type, "steps": len(g.steps)} for g in execution_plan]
                }
            )
            
            # Execute workflow using our engine
            workflow.logger.info("Executing workflow with agent engine")
            workflow_run, final_context = await execute_workflow(workflow_def, enriched_context)
            
            # Log completion
            workflow.logger.info(
                f"Workflow execution completed",
                extra={
                    "workflow_run_id": workflow_run.id,
                    "status": workflow_run.status,
                    "duration_ms": workflow_run.total_duration_ms,
                    "successful_steps": sum(1 for s in workflow_run.steps if s.status == "success"),
                    "failed_steps": sum(1 for s in workflow_run.steps if s.status == "error")
                }
            )
            
            # Build response
            response = self._build_response(workflow_run, final_context)
            
            # Log any errors for debugging
            if workflow_run.has_errors():
                errors = [
                    {"step_id": s.step_id, "error": s.error}
                    for s in workflow_run.steps if s.error
                ]
                workflow.logger.warning(
                    f"Workflow completed with errors",
                    extra={"errors": errors}
                )
            
            return response
            
        except Exception as e:
            # Log the error
            workflow.logger.error(
                f"Workflow execution failed with exception",
                extra={
                    "workflow_run_id": workflow_run_id,
                    "error": str(e),
                    "error_type": type(e).__name__
                }
            )
            
            # Return error response
            return {
                "status": "error",
                "workflow_run_id": workflow_run_id,
                "started_at": datetime.now(timezone.utc).isoformat(),
                "completed_at": datetime.now(timezone.utc).isoformat(),
                "error": str(e),
                "error_type": type(e).__name__,
                "outputs": {},
                "steps": []
            }
    
    def _enrich_context(self, context_data: Dict[str, Any], workflow_run_id: str) -> Dict[str, Any]:
        """
        Enrich the context with additional metadata.
        
        Args:
            context_data: Original context data
            workflow_run_id: Generated workflow run ID
            
        Returns:
            Enriched context dictionary
        """
        enriched = context_data.copy()
        
        # Add workflow metadata
        enriched["_workflow_metadata"] = {
            "workflow_run_id": workflow_run_id,
            "temporal_workflow_id": workflow.info().workflow_id,
            "temporal_run_id": workflow.info().run_id,
            "temporal_task_queue": workflow.info().task_queue,
            "started_at": datetime.now(timezone.utc).isoformat()
        }
        
        # Ensure required fields exist
        enriched.setdefault("account_id", context_data.get("account_id"))
        enriched.setdefault("user_id", context_data.get("user_id"))
        enriched.setdefault("template_id", context_data.get("template_id"))
        
        # Extract inputs if provided
        if "inputs" in context_data:
            # Merge inputs into top-level context for easy access
            enriched.update(context_data["inputs"])
        
        return enriched
    
    def _build_response(self, workflow_run: WorkflowRun, final_context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Build the response dictionary from WorkflowRun.
        
        Args:
            workflow_run: The completed workflow run
            final_context: Final execution context
            
        Returns:
            Response dictionary with execution results
        """
        # Extract step summaries
        steps = [
            {
                "step_id": step.step_id,
                "name": step.name,
                "status": step.status,
                "started_at": step.started_at.isoformat() if step.started_at else None,
                "completed_at": step.completed_at.isoformat() if step.completed_at else None,
                "duration_ms": step.duration_ms,
                "error": step.error,
                "has_outputs": bool(step.outputs)
            }
            for step in workflow_run.steps
        ]
        
        # Extract outputs from context
        # Look for specific output patterns in the context
        outputs = {}
        
        # Collect step outputs
        for key, value in final_context.items():
            if key.startswith("step_") and not key.startswith("step_run"):
                outputs[key] = value
        
        # Add any explicit outputs
        if "outputs" in final_context:
            outputs.update(final_context["outputs"])
        
        # Build response
        response = {
            "status": workflow_run.status,
            "workflow_run_id": workflow_run.id,
            "workflow_name": workflow_run.workflow_name,
            "started_at": workflow_run.started_at.isoformat() if workflow_run.started_at else None,
            "completed_at": workflow_run.completed_at.isoformat() if workflow_run.completed_at else None,
            "total_duration_ms": workflow_run.total_duration_ms,
            "outputs": outputs,
            "steps": steps,
            "summary": workflow_run.get_summary(),
            "has_errors": workflow_run.has_errors(),
            "metadata": {
                "account_id": final_context.get("account_id"),
                "user_id": final_context.get("user_id"),
                "template_id": final_context.get("template_id"),
                "temporal_workflow_id": workflow.info().workflow_id,
                "temporal_run_id": workflow.info().run_id
            }
        }
        
        # Add errors if any
        if workflow_run.has_errors():
            response["errors"] = [
                {
                    "step_id": step.step_id,
                    "error": step.error
                }
                for step in workflow_run.steps if step.error
            ]
        
        return response


@workflow.defn
class AgentWorkflowRunnerWithRetry:
    """
    Enhanced version with configurable retry policies per step group.
    
    This variant allows for more sophisticated retry strategies based on
    step types and business requirements.
    """
    
    @workflow.run
    async def run(
        self,
        workflow_data: Dict[str, Any],
        context_data: Dict[str, Any],
        retry_config: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Execute workflow with enhanced retry capabilities.
        
        Args:
            workflow_data: Workflow definition
            context_data: Initial context
            retry_config: Optional retry configuration per group/step
            
        Returns:
            Execution results dictionary
        """
        # For MVP, delegate to base runner
        # In production, this would implement sophisticated retry logic
        base_runner = AgentWorkflowRunner()
        return await base_runner.run(workflow_data, context_data)


def create_sample_workflow_data() -> Dict[str, Any]:
    """
    Create a sample workflow definition for testing.
    
    Returns:
        Sample workflow data dictionary
    """
    return {
        "name": "CapEx Approval Flow",
        "steps": [
            {
                "id": "validate-budget",
                "uses": "validation",
                "name": "Validate Budget",
                "inputs": {
                    "required_fields": ["budget", "project_type"],
                    "rules": {
                        "budget": {"min": 100000, "max": 10000000}
                    }
                }
            },
            {
                "id": "extract-details",
                "uses": "llm_extract",
                "name": "Extract Project Details",
                "inputs": {
                    "source_field": "description",
                    "extract_fields": ["objectives", "risks", "timeline"],
                    "model": "gpt-4"
                }
            },
            {
                "id": "manager-approval",
                "uses": "approval",
                "name": "Manager Approval",
                "inputs": {
                    "approver": "manager@company.com",
                    "threshold": 5000000,
                    "auto_approve": True
                }
            },
            {
                "id": "finance-approval",
                "uses": "approval",
                "name": "Finance Approval",
                "inputs": {
                    "approver": "finance@company.com",
                    "threshold": 5000000,
                    "auto_approve": False
                }
            },
            {
                "id": "notify-stakeholders",
                "uses": "notification",
                "name": "Notify Stakeholders",
                "inputs": {
                    "template": "capex_approved",
                    "recipients": ["pm@company.com", "finance@company.com"],
                    "channel": "email"
                }
            }
        ],
        "groups": [
            {
                "id": "validation",
                "name": "Initial Validation",
                "type": "sequential",
                "steps": ["validate-budget", "extract-details"],
                "stop_on_failure": True
            },
            {
                "id": "approvals",
                "name": "Approval Chain",
                "type": "parallel",
                "steps": ["manager-approval", "finance-approval"],
                "stop_on_failure": False
            },
            {
                "id": "completion",
                "name": "Completion",
                "type": "sequential",
                "steps": ["notify-stakeholders"],
                "stop_on_failure": False
            }
        ],
        "flow": ["validation", "approvals", "completion"]
    }


def create_sample_context_data() -> Dict[str, Any]:
    """
    Create sample context data for testing.
    
    Returns:
        Sample context data dictionary
    """
    return {
        "account_id": "acc-123456",
        "user_id": "usr-789012",
        "template_id": "tpl-capex-001",
        "inputs": {
            "budget": 9500000,
            "project_type": "carryforward",
            "description": "Upgrade data center infrastructure for Q4 expansion",
            "department": "IT Infrastructure",
            "fiscal_year": 2024
        }
    }