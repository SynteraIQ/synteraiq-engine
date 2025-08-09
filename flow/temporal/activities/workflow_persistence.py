"""
Temporal activities for workflow persistence.

Provides idempotent activities for recording workflow and step execution state
using the immutable definition snapshot with SLA tracking.
"""

from typing import Optional, Dict, Any, List
from uuid import UUID
from datetime import datetime, timedelta, timezone
from enum import Enum
import logging

from temporalio import activity
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert

from core_platform.db.async_session import get_async_session
from core_platform.entities.core.workflow_types import (
    WorkflowRun,
    StepRun,
    WorkflowRunStatus,
    StepRunStatus
)

logger = logging.getLogger(__name__)


class ExtendedStepStatus(str, Enum):
    """Extended step status for approval workflows."""
    # Core statuses
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"
    CANCELLED = "cancelled"
    
    # Approval specific statuses
    APPROVED = "approved"
    REJECTED = "rejected"
    MEETING_REQUESTED = "meeting_requested"
    COMMENTS_ADDED = "comments_added"
    ON_HOLD = "on_hold"
    ESCALATED = "escalated"
    DELEGATED = "delegated"
    AUTO_APPROVED = "auto_approved"
    AUTO_REJECTED = "auto_rejected"
    TIMED_OUT = "timed_out"


class ExtendedWorkflowStatus(str, Enum):
    """Extended workflow status for approval workflows."""
    # Core statuses
    PENDING = "pending"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    TIMED_OUT = "timed_out"
    
    # Approval specific statuses
    APPROVED = "approved"
    REJECTED = "rejected"
    RESUBMITTED = "resubmitted"
    ON_HOLD = "on_hold"
    AWAITING_MEETING = "awaiting_meeting"
    PARTIALLY_APPROVED = "partially_approved"


# Activity definitions

@activity.defn(name="record_workflow_started")
async def record_workflow_started(params: Dict[str, Any]) -> Dict[str, Any]:
    """
    Record workflow start time and update status.
    
    Args:
        params: {
            workflow_run_id: UUID,
            started_at: datetime (optional, defaults to UTC now)
        }
    
    Returns:
        Dict with success status and updated workflow_run_id
    """
    workflow_run_id = UUID(params["workflow_run_id"])
    started_at = params.get("started_at") or datetime.now(timezone.utc)
    
    async with get_async_session() as session:
        try:
            # Update workflow run status
            stmt = (
                update(WorkflowRun)
                .where(WorkflowRun.id == workflow_run_id)
                .values(
                    status=WorkflowRunStatus.RUNNING,
                    started_at=started_at,
                    updated_at=datetime.now(timezone.utc)
                )
                .returning(WorkflowRun.id)
            )
            
            result = await session.execute(stmt)
            updated_id = result.scalar_one_or_none()
            
            if not updated_id:
                logger.error(f"Workflow run {workflow_run_id} not found")
                return {
                    "success": False,
                    "error": f"Workflow run {workflow_run_id} not found"
                }
            
            await session.commit()
            
            logger.info(f"Workflow {workflow_run_id} started at {started_at}")
            
            return {
                "success": True,
                "workflow_run_id": str(workflow_run_id),
                "started_at": started_at.isoformat()
            }
            
        except Exception as e:
            await session.rollback()
            logger.error(f"Error recording workflow start: {e}")
            return {
                "success": False,
                "error": str(e)
            }


@activity.defn(name="record_step_started")
async def record_step_started(params: Dict[str, Any]) -> Dict[str, Any]:
    """
    Record step start time and update status with SLA tracking.
    
    Args:
        params: {
            workflow_run_id: UUID,
            step_id: str,
            started_at: datetime (optional),
            assigned_to: List[str] (optional),
            timeout_hours: float (optional)
        }
    
    Returns:
        Dict with success status and step details
    """
    workflow_run_id = UUID(params["workflow_run_id"])
    step_id = params["step_id"]
    started_at = params.get("started_at") or datetime.now(timezone.utc)
    assigned_to = params.get("assigned_to", [])
    timeout_hours = params.get("timeout_hours")
    
    # Calculate SLA due time if timeout specified
    due_at = None
    if timeout_hours:
        due_at = started_at + timedelta(hours=timeout_hours)
    
    async with get_async_session() as session:
        try:
            # Get workflow run to access snapshot
            stmt = select(WorkflowRun).where(WorkflowRun.id == workflow_run_id)
            result = await session.execute(stmt)
            workflow_run = result.scalar_one_or_none()
            
            if not workflow_run:
                return {
                    "success": False,
                    "error": f"Workflow run {workflow_run_id} not found"
                }
            
            # Extract step timeout from snapshot if not provided
            if not timeout_hours and workflow_run.definition_snapshot:
                step_config = _find_step_in_snapshot(
                    workflow_run.definition_snapshot,
                    step_id
                )
                if step_config and "timeout_seconds" in step_config:
                    timeout_hours = step_config["timeout_seconds"] / 3600
                    due_at = started_at + timedelta(hours=timeout_hours)
            
            # Upsert step run (idempotent)
            stmt = insert(StepRun).values(
                workflow_run_id=workflow_run_id,
                step_id=step_id,
                status=StepRunStatus.IN_PROGRESS,
                started_at=started_at,
                assigned_to=assigned_to,
                due_at=due_at,
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc)
            ).on_conflict_do_update(
                index_elements=['workflow_run_id', 'step_id'],
                set_=dict(
                    status=StepRunStatus.IN_PROGRESS,
                    started_at=started_at,
                    assigned_to=assigned_to,
                    due_at=due_at,
                    updated_at=datetime.now(timezone.utc)
                )
            )
            
            await session.execute(stmt)
            await session.commit()
            
            logger.info(f"Step {step_id} started for workflow {workflow_run_id}")
            
            return {
                "success": True,
                "workflow_run_id": str(workflow_run_id),
                "step_id": step_id,
                "started_at": started_at.isoformat(),
                "due_at": due_at.isoformat() if due_at else None
            }
            
        except Exception as e:
            await session.rollback()
            logger.error(f"Error recording step start: {e}")
            return {
                "success": False,
                "error": str(e)
            }


@activity.defn(name="record_step_completed")
async def record_step_completed(params: Dict[str, Any]) -> Dict[str, Any]:
    """
    Record step completion with status and outputs.
    
    Args:
        params: {
            workflow_run_id: UUID,
            step_id: str,
            status: str (approved/rejected/completed/failed/etc),
            outputs: Dict (optional),
            error: str (optional),
            completed_at: datetime (optional),
            approvals_received: List[str] (optional),
            comments: str (optional),
            meeting_notes: str (optional)
        }
    
    Returns:
        Dict with success status and step details
    """
    workflow_run_id = UUID(params["workflow_run_id"])
    step_id = params["step_id"]
    status = params["status"]
    outputs = params.get("outputs", {})
    error = params.get("error")
    completed_at = params.get("completed_at") or datetime.now(timezone.utc)
    approvals_received = params.get("approvals_received", [])
    comments = params.get("comments")
    meeting_notes = params.get("meeting_notes")
    
    # Map extended status to core status for database
    core_status = _map_to_core_step_status(status)
    
    async with get_async_session() as session:
        try:
            # Build metadata with extended status and details
            metadata = {
                "extended_status": status,
                "outputs": outputs,
                "completed_at": completed_at.isoformat()
            }
            
            if error:
                metadata["error"] = error
            if comments:
                metadata["comments"] = comments
            if meeting_notes:
                metadata["meeting_notes"] = meeting_notes
            
            # Update step run
            stmt = (
                update(StepRun)
                .where(
                    (StepRun.workflow_run_id == workflow_run_id) &
                    (StepRun.step_id == step_id)
                )
                .values(
                    status=core_status,
                    completed_at=completed_at,
                    approvals_received=approvals_received,
                    meta_data=metadata,
                    updated_at=datetime.now(timezone.utc)
                )
                .returning(StepRun.id, StepRun.due_at)
            )
            
            result = await session.execute(stmt)
            step_data = result.first()
            
            if not step_data:
                # Create if doesn't exist (shouldn't happen normally)
                from uuid import uuid4
                stmt = insert(StepRun).values(
                    id=uuid4(),
                    workflow_run_id=workflow_run_id,
                    step_id=step_id,
                    status=core_status,
                    completed_at=completed_at,
                    approvals_received=approvals_received,
                    meta_data=metadata,
                    created_at=datetime.now(timezone.utc),
                    updated_at=datetime.now(timezone.utc)
                )
                await session.execute(stmt)
            
            # Check SLA violation
            sla_violated = False
            if step_data and step_data[1]:  # due_at exists
                due_at = step_data[1]
                if completed_at > due_at:
                    sla_violated = True
                    logger.warning(
                        f"SLA violated for step {step_id}: "
                        f"due at {due_at}, completed at {completed_at}"
                    )
            
            await session.commit()
            
            logger.info(f"Step {step_id} completed with status {status}")
            
            return {
                "success": True,
                "workflow_run_id": str(workflow_run_id),
                "step_id": step_id,
                "status": status,
                "completed_at": completed_at.isoformat(),
                "sla_violated": sla_violated
            }
            
        except Exception as e:
            await session.rollback()
            logger.error(f"Error recording step completion: {e}")
            return {
                "success": False,
                "error": str(e)
            }


@activity.defn(name="record_workflow_completed")
async def record_workflow_completed(params: Dict[str, Any]) -> Dict[str, Any]:
    """
    Record workflow completion with final status and outputs.
    
    Args:
        params: {
            workflow_run_id: UUID,
            status: str (approved/rejected/completed/failed/etc),
            outputs: Dict (optional),
            completed_at: datetime (optional),
            final_comments: str (optional)
        }
    
    Returns:
        Dict with success status and workflow details
    """
    workflow_run_id = UUID(params["workflow_run_id"])
    status = params["status"]
    outputs = params.get("outputs", {})
    completed_at = params.get("completed_at") or datetime.now(timezone.utc)
    final_comments = params.get("final_comments")
    
    # Map extended status to core status
    core_status = _map_to_core_workflow_status(status)
    
    async with get_async_session() as session:
        try:
            # Get workflow run for SLA check
            stmt = select(WorkflowRun).where(WorkflowRun.id == workflow_run_id)
            result = await session.execute(stmt)
            workflow_run = result.scalar_one_or_none()
            
            if not workflow_run:
                return {
                    "success": False,
                    "error": f"Workflow run {workflow_run_id} not found"
                }
            
            # Check overall SLA violation
            sla_violated = False
            if workflow_run.timeout_at and completed_at > workflow_run.timeout_at:
                sla_violated = True
                logger.warning(
                    f"Workflow SLA violated: due at {workflow_run.timeout_at}, "
                    f"completed at {completed_at}"
                )
            
            # Build final metadata
            metadata = {
                "extended_status": status,
                "outputs": outputs,
                "sla_violated": sla_violated
            }
            
            if final_comments:
                metadata["final_comments"] = final_comments
            
            # Calculate duration
            duration_hours = None
            if workflow_run.started_at:
                duration = completed_at - workflow_run.started_at
                duration_hours = duration.total_seconds() / 3600
                metadata["duration_hours"] = round(duration_hours, 2)
            
            # Update workflow run
            stmt = (
                update(WorkflowRun)
                .where(WorkflowRun.id == workflow_run_id)
                .values(
                    status=core_status,
                    completed_at=completed_at,
                    meta_data=metadata,
                    updated_at=datetime.now(timezone.utc)
                )
            )
            
            await session.execute(stmt)
            await session.commit()
            
            logger.info(
                f"Workflow {workflow_run_id} completed with status {status} "
                f"(duration: {duration_hours:.2f} hours)"
            )
            
            return {
                "success": True,
                "workflow_run_id": str(workflow_run_id),
                "status": status,
                "completed_at": completed_at.isoformat(),
                "duration_hours": duration_hours,
                "sla_violated": sla_violated
            }
            
        except Exception as e:
            await session.rollback()
            logger.error(f"Error recording workflow completion: {e}")
            return {
                "success": False,
                "error": str(e)
            }


# Helper functions

def _map_to_core_step_status(extended_status: str) -> StepRunStatus:
    """Map extended status to core StepRunStatus."""
    mapping = {
        ExtendedStepStatus.PENDING: StepRunStatus.PENDING,
        ExtendedStepStatus.IN_PROGRESS: StepRunStatus.IN_PROGRESS,
        ExtendedStepStatus.COMPLETED: StepRunStatus.COMPLETED,
        ExtendedStepStatus.FAILED: StepRunStatus.FAILED,
        ExtendedStepStatus.SKIPPED: StepRunStatus.SKIPPED,
        ExtendedStepStatus.CANCELLED: StepRunStatus.CANCELLED,
        
        # Approval statuses map to completed
        ExtendedStepStatus.APPROVED: StepRunStatus.COMPLETED,
        ExtendedStepStatus.REJECTED: StepRunStatus.COMPLETED,
        ExtendedStepStatus.AUTO_APPROVED: StepRunStatus.COMPLETED,
        ExtendedStepStatus.AUTO_REJECTED: StepRunStatus.COMPLETED,
        
        # Special statuses
        ExtendedStepStatus.MEETING_REQUESTED: StepRunStatus.IN_PROGRESS,
        ExtendedStepStatus.COMMENTS_ADDED: StepRunStatus.IN_PROGRESS,
        ExtendedStepStatus.ON_HOLD: StepRunStatus.IN_PROGRESS,
        ExtendedStepStatus.ESCALATED: StepRunStatus.IN_PROGRESS,
        ExtendedStepStatus.DELEGATED: StepRunStatus.IN_PROGRESS,
        ExtendedStepStatus.TIMED_OUT: StepRunStatus.FAILED
    }
    
    return mapping.get(extended_status, StepRunStatus.IN_PROGRESS)


def _map_to_core_workflow_status(extended_status: str) -> WorkflowRunStatus:
    """Map extended status to core WorkflowRunStatus."""
    mapping = {
        ExtendedWorkflowStatus.PENDING: WorkflowRunStatus.PENDING,
        ExtendedWorkflowStatus.RUNNING: WorkflowRunStatus.RUNNING,
        ExtendedWorkflowStatus.PAUSED: WorkflowRunStatus.PAUSED,
        ExtendedWorkflowStatus.COMPLETED: WorkflowRunStatus.APPROVED,
        ExtendedWorkflowStatus.FAILED: WorkflowRunStatus.FAILED,
        ExtendedWorkflowStatus.CANCELLED: WorkflowRunStatus.CANCELLED,
        ExtendedWorkflowStatus.TIMED_OUT: WorkflowRunStatus.TIMEOUT,
        
        # Approval statuses
        ExtendedWorkflowStatus.APPROVED: WorkflowRunStatus.APPROVED,
        ExtendedWorkflowStatus.REJECTED: WorkflowRunStatus.REJECTED,
        ExtendedWorkflowStatus.RESUBMITTED: WorkflowRunStatus.RESUBMITTED,
        
        # Special statuses
        ExtendedWorkflowStatus.ON_HOLD: WorkflowRunStatus.PAUSED,
        ExtendedWorkflowStatus.AWAITING_MEETING: WorkflowRunStatus.RUNNING,
        ExtendedWorkflowStatus.PARTIALLY_APPROVED: WorkflowRunStatus.RUNNING
    }
    
    return mapping.get(extended_status, WorkflowRunStatus.RUNNING)


def _find_step_in_snapshot(snapshot: Dict[str, Any], step_id: str) -> Optional[Dict[str, Any]]:
    """Find step configuration in workflow snapshot."""
    # Check direct steps
    if "steps" in snapshot:
        for step in snapshot["steps"]:
            if step.get("id") == step_id:
                return step
    
    # Check step groups
    if "step_groups" in snapshot:
        for group in snapshot["step_groups"]:
            if "steps" in group:
                for step in group["steps"]:
                    if step.get("id") == step_id:
                        return step
    
    return None


# Additional activity for SLA monitoring

@activity.defn(name="check_sla_violations")
async def check_sla_violations(params: Dict[str, Any]) -> Dict[str, Any]:
    """
    Check for SLA violations and return overdue items.
    
    Args:
        params: {
            workflow_run_id: UUID (optional, check specific run),
            check_all: bool (optional, check all active runs)
        }
    
    Returns:
        Dict with overdue workflows and steps
    """
    current_time = datetime.now(timezone.utc)
    overdue_workflows = []
    overdue_steps = []
    
    async with get_async_session() as session:
        try:
            # Check specific workflow or all active
            if params.get("workflow_run_id"):
                workflow_filter = WorkflowRun.id == UUID(params["workflow_run_id"])
            else:
                workflow_filter = WorkflowRun.status.in_([
                    WorkflowRunStatus.RUNNING,
                    WorkflowRunStatus.PENDING
                ])
            
            # Check workflow timeouts
            stmt = (
                select(WorkflowRun)
                .where(
                    workflow_filter &
                    (WorkflowRun.timeout_at != None) &
                    (WorkflowRun.timeout_at < current_time)
                )
            )
            
            result = await session.execute(stmt)
            for workflow in result.scalars():
                overdue_workflows.append({
                    "workflow_run_id": str(workflow.id),
                    "timeout_at": workflow.timeout_at.isoformat(),
                    "overdue_hours": round(
                        (current_time - workflow.timeout_at).total_seconds() / 3600,
                        2
                    )
                })
            
            # Check step timeouts
            step_filter = StepRun.status == StepRunStatus.IN_PROGRESS
            if params.get("workflow_run_id"):
                step_filter = step_filter & (
                    StepRun.workflow_run_id == UUID(params["workflow_run_id"])
                )
            
            stmt = (
                select(StepRun)
                .where(
                    step_filter &
                    (StepRun.due_at != None) &
                    (StepRun.due_at < current_time)
                )
            )
            
            result = await session.execute(stmt)
            for step in result.scalars():
                overdue_steps.append({
                    "workflow_run_id": str(step.workflow_run_id),
                    "step_id": step.step_id,
                    "due_at": step.due_at.isoformat(),
                    "overdue_hours": round(
                        (current_time - step.due_at).total_seconds() / 3600,
                        2
                    )
                })
            
            return {
                "success": True,
                "overdue_workflows": overdue_workflows,
                "overdue_steps": overdue_steps,
                "checked_at": current_time.isoformat()
            }
            
        except Exception as e:
            logger.error(f"Error checking SLA violations: {e}")
            return {
                "success": False,
                "error": str(e)
            }