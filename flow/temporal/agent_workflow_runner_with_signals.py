"""
Temporal workflow with signals and queries for control and observability.

This module extends the AgentWorkflowRunner with:
- Cancel signal for stopping workflows
- Status query for live monitoring
- Step-level status tracking
"""
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone, timedelta
from uuid import uuid4
import json
import logging
import asyncio

from temporalio import workflow

from flow.framework.executor import execute_workflow, create_workflow, WorkflowDefinition
from flow.framework.runtime import WorkflowRun as RuntimeWorkflowRun, StepRun as RuntimeStepRun
from flow.temporal.workflow_activities import (
    create_workflow_run,
    update_workflow_run,
    create_step_run,
    update_step_run,
    bulk_create_step_runs,
    get_workflow_run_status
)


@workflow.defn
class AgentWorkflowRunnerWithSignals:
    """
    Temporal workflow with signals for control and queries for observability.
    
    Features:
    - Cancel signal: Stop workflow execution
    - Status query: Get live workflow status
    - Step status query: Get detailed step information
    - Pause/Resume signals: Control execution flow
    """
    
    def __init__(self):
        """Initialize workflow state."""
        # Cancellation state
        self._cancelled = False
        self._cancel_reason = ""
        
        # Pause state
        self._paused = False
        self._pause_reason = ""
        
        # Execution tracking
        self._workflow_run_id = None
        self._workflow_name = None
        self._status = "pending"
        self._started_at = None
        self._completed_at = None
        self._error = None
        self._current_step = None
        self._total_steps = 0
        self._completed_steps = 0
        self._step_statuses = {}
        self._outputs = {}
        
        # Database tracking
        self._db_step_run_ids = {}
    
    @workflow.signal
    async def cancel(self, reason: str = "User requested cancel"):
        """
        Signal to cancel the workflow execution.
        
        Args:
            reason: Reason for cancellation
        """
        workflow.logger.info(f"Cancel signal received: {reason}")
        self._cancelled = True
        self._cancel_reason = reason
        self._status = "cancelled"
    
    @workflow.signal
    async def pause(self, reason: str = "User requested pause"):
        """
        Signal to pause workflow execution.
        
        Args:
            reason: Reason for pausing
        """
        workflow.logger.info(f"Pause signal received: {reason}")
        self._paused = True
        self._pause_reason = reason
        self._status = "paused"
    
    @workflow.signal
    async def resume(self):
        """Signal to resume workflow execution after pause."""
        workflow.logger.info("Resume signal received")
        self._paused = False
        self._pause_reason = ""
        self._status = "running"
    
    @workflow.query
    def status(self) -> Dict[str, Any]:
        """
        Query current workflow status.
        
        Returns:
            Dictionary with workflow status information
        """
        return {
            "workflow_run_id": self._workflow_run_id,
            "workflow_name": self._workflow_name,
            "status": self._status,
            "started_at": self._started_at.isoformat() if self._started_at else None,
            "completed_at": self._completed_at.isoformat() if self._completed_at else None,
            "error": self._error,
            "cancelled": self._cancelled,
            "cancel_reason": self._cancel_reason if self._cancelled else None,
            "paused": self._paused,
            "pause_reason": self._pause_reason if self._paused else None,
            "current_step": self._current_step,
            "progress": {
                "total_steps": self._total_steps,
                "completed_steps": self._completed_steps,
                "percentage": (self._completed_steps / self._total_steps * 100) if self._total_steps > 0 else 0
            }
        }
    
    @workflow.query
    def step_status(self) -> Dict[str, Any]:
        """
        Query detailed step execution status.
        
        Returns:
            Dictionary with step-by-step status information
        """
        return {
            "workflow_run_id": self._workflow_run_id,
            "current_step": self._current_step,
            "steps": self._step_statuses,
            "completed_steps": self._completed_steps,
            "total_steps": self._total_steps
        }
    
    @workflow.query
    def outputs(self) -> Dict[str, Any]:
        """
        Query current workflow outputs.
        
        Returns:
            Dictionary with accumulated outputs
        """
        return {
            "workflow_run_id": self._workflow_run_id,
            "outputs": self._outputs,
            "status": self._status
        }
    
    @workflow.run
    async def run(
        self,
        workflow_data: Dict[str, Any],
        context_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Execute workflow with signal and query support.
        
        Args:
            workflow_data: Workflow definition
            context_data: Initial context
            
        Returns:
            Execution results
        """
        # Initialize workflow state
        self._workflow_run_id = str(uuid4())
        self._workflow_name = workflow_data.get("name", "Unknown")
        self._status = "running"
        self._started_at = datetime.now(timezone.utc)
        
        workflow.logger.info(
            f"Starting workflow with signals support",
            extra={
                "workflow_run_id": self._workflow_run_id,
                "workflow_name": self._workflow_name
            }
        )
        
        try:
            # Create WorkflowRun in database
            workflow_run_data = {
                "id": self._workflow_run_id,
                "workflow_id": workflow_data.get("workflow_id"),
                "template_id": context_data.get("template_id"),
                "target_entity_type": context_data.get("target_entity_type", "Generic"),
                "target_entity_id": context_data.get("target_entity_id", str(uuid4())),
                "status": "running",
                "started_at": self._started_at.isoformat(),
                "context": context_data,
                "account_id": context_data.get("account_id"),
                "created_by": context_data.get("user_id")
            }
            
            await workflow.execute_activity(
                create_workflow_run,
                workflow_run_data,
                start_to_close_timeout=timedelta(seconds=10)
            )
            
            # Parse workflow definition
            workflow_def = create_workflow(workflow_data)
            self._total_steps = len(workflow_def.steps)
            
            # Initialize step statuses
            for step in workflow_def.steps:
                self._step_statuses[step.id] = {
                    "name": step.name,
                    "status": "pending",
                    "started_at": None,
                    "completed_at": None,
                    "duration_ms": None,
                    "error": None
                }
            
            # Pre-create StepRuns in database
            step_runs_to_create = []
            for step in workflow_def.steps:
                step_run_id = str(uuid4())
                self._db_step_run_ids[step.id] = step_run_id
                
                step_runs_to_create.append({
                    "id": step_run_id,
                    "workflow_run_id": self._workflow_run_id,
                    "step_id": step.id,
                    "status": "pending",
                    "started_at": datetime.now(timezone.utc).isoformat(),
                    "inputs": step.inputs
                })
            
            if step_runs_to_create:
                await workflow.execute_activity(
                    bulk_create_step_runs,
                    step_runs_to_create,
                    start_to_close_timeout=timedelta(seconds=10)
                )
            
            # Execute workflow with cancellation checks
            enriched_context = self._enrich_context(context_data)
            runtime_workflow_run = await self._execute_with_signals(
                workflow_def,
                enriched_context
            )
            
            # Handle cancellation
            if self._cancelled:
                self._status = "cancelled"
                self._completed_at = datetime.now(timezone.utc)
                
                # Update database
                await workflow.execute_activity(
                    update_workflow_run,
                    self._workflow_run_id,
                    "cancelled",
                    self._completed_at.isoformat(),
                    self._cancel_reason,
                    self._outputs,
                    start_to_close_timeout=timedelta(seconds=10)
                )
                
                return {
                    "status": "cancelled",
                    "workflow_run_id": self._workflow_run_id,
                    "cancel_reason": self._cancel_reason,
                    "completed_steps": self._completed_steps,
                    "total_steps": self._total_steps,
                    "outputs": self._outputs
                }
            
            # Normal completion
            self._status = "success" if runtime_workflow_run.status == "success" else "error"
            self._completed_at = datetime.now(timezone.utc)
            
            # Update database
            await workflow.execute_activity(
                update_workflow_run,
                self._workflow_run_id,
                self._status,
                self._completed_at.isoformat(),
                None if self._status == "success" else "Workflow completed with errors",
                self._outputs,
                start_to_close_timeout=timedelta(seconds=10)
            )
            
            return self._build_response(runtime_workflow_run)
            
        except Exception as e:
            self._status = "error"
            self._error = str(e)
            self._completed_at = datetime.now(timezone.utc)
            
            workflow.logger.error(f"Workflow failed: {str(e)}")
            
            # Update database with error
            try:
                await workflow.execute_activity(
                    update_workflow_run,
                    self._workflow_run_id,
                    "error",
                    self._completed_at.isoformat(),
                    str(e),
                    None,
                    start_to_close_timeout=timedelta(seconds=10)
                )
            except:
                pass
            
            return {
                "status": "error",
                "workflow_run_id": self._workflow_run_id,
                "error": str(e)
            }
    
    async def _execute_with_signals(
        self,
        workflow_def: WorkflowDefinition,
        context: Dict[str, Any]
    ) -> RuntimeWorkflowRun:
        """
        Execute workflow with signal checking.
        
        Args:
            workflow_def: Workflow definition
            context: Execution context
            
        Returns:
            RuntimeWorkflowRun with results
        """
        # Create a mock runtime workflow run
        runtime_run = RuntimeWorkflowRun(
            id=self._workflow_run_id,
            workflow_name=self._workflow_name,
            started_at=self._started_at,
            completed_at=None,
            status="running"
        )
        
        # Get execution plan
        execution_plan = workflow_def.get_execution_plan()
        
        for group in execution_plan:
            # Check for cancellation
            if self._cancelled:
                workflow.logger.info(f"Workflow cancelled at group: {group.name}")
                break
            
            # Check for pause
            while self._paused:
                workflow.logger.info("Workflow paused, waiting for resume signal...")
                await workflow.wait_condition(lambda: not self._paused or self._cancelled)
                if self._cancelled:
                    break
            
            # Execute group steps
            for step in group.steps:
                # Check cancellation before each step
                if self._cancelled:
                    break
                
                # Update current step
                self._current_step = step.id
                self._step_statuses[step.id]["status"] = "running"
                self._step_statuses[step.id]["started_at"] = datetime.now(timezone.utc).isoformat()
                
                workflow.logger.info(f"Executing step: {step.id}")
                
                # Simulate step execution (in real implementation, call actual executor)
                await asyncio.sleep(0.1)  # Simulate work
                
                # Mock step completion
                self._step_statuses[step.id]["status"] = "success"
                self._step_statuses[step.id]["completed_at"] = datetime.now(timezone.utc).isoformat()
                self._step_statuses[step.id]["duration_ms"] = 100
                
                # Update outputs
                self._outputs[f"step_{step.id}"] = {"result": f"Output from {step.id}"}
                
                # Update completed count
                self._completed_steps += 1
                
                # Update database
                if step.id in self._db_step_run_ids:
                    await workflow.execute_activity(
                        update_step_run,
                        self._db_step_run_ids[step.id],
                        "success",
                        self._outputs.get(f"step_{step.id}"),
                        datetime.now(timezone.utc).isoformat(),
                        None,
                        start_to_close_timeout=timedelta(seconds=10)
                    )
        
        # Mark completion
        runtime_run.completed_at = datetime.now(timezone.utc)
        runtime_run.status = "cancelled" if self._cancelled else "success"
        
        return runtime_run
    
    def _enrich_context(self, context_data: Dict[str, Any]) -> Dict[str, Any]:
        """Enrich context with metadata."""
        enriched = context_data.copy()
        
        enriched["_workflow_metadata"] = {
            "workflow_run_id": self._workflow_run_id,
            "temporal_workflow_id": workflow.info().workflow_id,
            "temporal_run_id": workflow.info().run_id
        }
        
        if "inputs" in context_data:
            enriched.update(context_data["inputs"])
        
        return enriched
    
    def _build_response(self, runtime_run: RuntimeWorkflowRun) -> Dict[str, Any]:
        """Build final response."""
        return {
            "status": self._status,
            "workflow_run_id": self._workflow_run_id,
            "workflow_name": self._workflow_name,
            "started_at": self._started_at.isoformat() if self._started_at else None,
            "completed_at": self._completed_at.isoformat() if self._completed_at else None,
            "cancelled": self._cancelled,
            "cancel_reason": self._cancel_reason if self._cancelled else None,
            "outputs": self._outputs,
            "steps": self._step_statuses,
            "progress": {
                "completed_steps": self._completed_steps,
                "total_steps": self._total_steps
            }
        }


@workflow.defn
class LongRunningApprovalWorkflow:
    """
    Example workflow demonstrating long-running approval with signals.
    
    This workflow waits for approval signals and can be cancelled/queried.
    """
    
    def __init__(self):
        """Initialize approval state."""
        self._approved = None
        self._approver = None
        self._approval_time = None
        self._cancelled = False
        self._status = "waiting_for_approval"
    
    @workflow.signal
    async def approve(self, approver: str, comments: str = ""):
        """Signal to approve the workflow."""
        self._approved = True
        self._approver = approver
        self._approval_time = datetime.now(timezone.utc)
        self._status = "approved"
        workflow.logger.info(f"Approved by {approver}: {comments}")
    
    @workflow.signal
    async def reject(self, approver: str, reason: str = ""):
        """Signal to reject the workflow."""
        self._approved = False
        self._approver = approver
        self._approval_time = datetime.now(timezone.utc)
        self._status = "rejected"
        workflow.logger.info(f"Rejected by {approver}: {reason}")
    
    @workflow.signal
    async def cancel(self):
        """Signal to cancel the workflow."""
        self._cancelled = True
        self._status = "cancelled"
    
    @workflow.query
    def status(self) -> Dict[str, Any]:
        """Query approval status."""
        return {
            "status": self._status,
            "approved": self._approved,
            "approver": self._approver,
            "approval_time": self._approval_time.isoformat() if self._approval_time else None,
            "cancelled": self._cancelled
        }
    
    @workflow.run
    async def run(self, request_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Run approval workflow that waits for signals.
        
        Args:
            request_data: Approval request details
            
        Returns:
            Approval result
        """
        workflow.logger.info(f"Starting approval workflow for: {request_data.get('title')}")
        
        # Wait for approval/rejection signal (with timeout)
        timeout_hours = request_data.get("timeout_hours", 72)
        
        try:
            # Wait for approval decision or cancellation
            await workflow.wait_condition(
                lambda: self._approved is not None or self._cancelled,
                timeout=timedelta(hours=timeout_hours)
            )
        except asyncio.TimeoutError:
            self._status = "timeout"
            return {
                "status": "timeout",
                "message": f"Approval request timed out after {timeout_hours} hours"
            }
        
        # Check if cancelled
        if self._cancelled:
            return {
                "status": "cancelled",
                "message": "Approval request was cancelled"
            }
        
        # Return approval decision
        return {
            "status": self._status,
            "approved": self._approved,
            "approver": self._approver,
            "approval_time": self._approval_time.isoformat() if self._approval_time else None,
            "request_data": request_data
        }