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
from core_platform.entities.workflow import (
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
    started_at = params.get("started_at")
    if started_at:
        if isinstance(started_at, str):
            started_at = datetime.fromisoformat(started_at.replace('Z', '+00:00'))
        # Convert to timezone-naive for database
        if started_at.tzinfo is not None:
            started_at = started_at.replace(tzinfo=None)
    else:
        started_at = datetime.now(timezone.utc).replace(tzinfo=None)
    
    async for session in get_async_session():
        try:
            # Update workflow run status
            stmt = (
                update(WorkflowRun)
                .where(WorkflowRun.id == workflow_run_id)
                .values(
                    status="running",
                    started_at=started_at,
                    updated_at=datetime.now(timezone.utc).replace(tzinfo=None)
                )
                .returning(WorkflowRun.id)
            )
            
            result = await session.execute(stmt)
            updated_id = result.scalar_one_or_none()
            
            if not updated_id:
                # Wait a bit and retry once (for transaction commit propagation)
                logger.warning(f"Workflow run {workflow_run_id} not found, waiting for transaction commit...")
                import asyncio
                await asyncio.sleep(0.5)  # Wait 500ms for transaction to commit
                
                # Refresh session and retry
                await session.rollback()  # Clear any cached state
                result = await session.execute(stmt)
                updated_id = result.scalar_one_or_none()
                
                if not updated_id:
                    logger.error(f"Workflow run {workflow_run_id} not found after retry")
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
    
    return {"success": False, "error": "Unexpected code path"}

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
    started_at = params.get("started_at")
    if started_at:
        if isinstance(started_at, str):
            started_at = datetime.fromisoformat(started_at.replace('Z', '+00:00'))
        # Convert to timezone-naive for database
        if started_at.tzinfo is not None:
            started_at = started_at.replace(tzinfo=None)
    else:
        started_at = datetime.now(timezone.utc).replace(tzinfo=None)
    assigned_to = params.get("assigned_to", [])
    timeout_hours = params.get("timeout_hours")
    
    # Calculate SLA due time if timeout specified
    due_at = None
    if timeout_hours:
        due_at = started_at + timedelta(hours=timeout_hours)
    
    async for session in get_async_session():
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
            
            # Extract step info from snapshot
            step_name = params.get("step_name", step_id)  # Default to step_id if not provided
            step_type = params.get("step_type", "action")  # Default to action if not provided
            
            if workflow_run.entity_snapshot:
                # entity_snapshot is already a dict from the database
                snapshot_data = workflow_run.entity_snapshot
                if isinstance(snapshot_data, dict):
                    step_config = _find_step_in_snapshot(snapshot_data, step_id)
                else:
                    step_config = None
                    
                if step_config:
                    # Get step metadata from snapshot
                    step_name = step_config.get("name", step_name)
                    step_type = step_config.get("type", step_type)
                    
                    # Extract timeout if not provided
                    if not timeout_hours and "timeout_seconds" in step_config:
                        timeout_hours = step_config["timeout_seconds"] / 3600
                        due_at = started_at + timedelta(hours=timeout_hours)
            
            # Upsert step run (idempotent)
            # Note: assigned_to and due_at are stored in context metadata
            context_metadata = {
                "assigned_to": assigned_to,
                "due_at": due_at.isoformat() if due_at else None,
                "timeout_hours": timeout_hours
            }
            
            stmt = insert(StepRun).values(
                workflow_run_id=workflow_run_id,
                step_id=step_id,
                step_name=step_name,
                step_type=step_type,
                status="running",
                started_at=started_at,
                context=context_metadata,
                account_id=workflow_run.account_id,
                workspace_id=workflow_run.workspace_id,
                created_at=datetime.now(timezone.utc).replace(tzinfo=None),
                updated_at=datetime.now(timezone.utc).replace(tzinfo=None)
            ).on_conflict_do_update(
                index_elements=['workflow_run_id', 'step_id'],
                set_=dict(
                    status="running",
                    started_at=started_at,
                    context=context_metadata,
                    updated_at=datetime.now(timezone.utc).replace(tzinfo=None)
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
    
    return {"success": False, "error": "Unexpected code path"}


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
    completed_at = params.get("completed_at")
    if completed_at:
        if isinstance(completed_at, str):
            completed_at = datetime.fromisoformat(completed_at.replace('Z', '+00:00'))
        # Convert to timezone-naive for database
        if completed_at.tzinfo is not None:
            completed_at = completed_at.replace(tzinfo=None)
    else:
        completed_at = datetime.now(timezone.utc).replace(tzinfo=None)
    approvals_received = params.get("approvals_received", [])
    comments = params.get("comments")
    meeting_notes = params.get("meeting_notes")
    
    # Map extended status to core status for database
    core_status = status
    
    async for session in get_async_session():
        try:
            # Build metadata with extended status and details
            # Store approval info and metadata in result field
            result_data = {
                "extended_status": status,
                "outputs": outputs,
                "completed_at": completed_at.isoformat(),
                "approvals_received": approvals_received
            }
            
            if error:
                result_data["error"] = error
            if comments:
                result_data["comments"] = comments
            if meeting_notes:
                result_data["meeting_notes"] = meeting_notes
            
            # Update step run
            # Note: approvals_received and meta_data columns don't exist, using result instead
            stmt = (
                update(StepRun)
                .where(
                    (StepRun.workflow_run_id == workflow_run_id) &
                    (StepRun.step_id == step_id)
                )
                .values(
                    status=core_status,
                    completed_at=completed_at,
                    result=result_data,
                    error_message=error,
                    updated_at=datetime.now(timezone.utc).replace(tzinfo=None)
                )
                .returning(StepRun.id)
            )
            
            result = await session.execute(stmt)
            step_data = result.first()
            
            if not step_data:
                # Create if doesn't exist (shouldn't happen normally)
                from uuid import uuid4
                
                # Get workflow_run to get account_id and workspace_id
                stmt_wf = select(WorkflowRun).where(WorkflowRun.id == workflow_run_id)
                result_wf = await session.execute(stmt_wf)
                workflow_run = result_wf.scalar_one_or_none()
                
                if not workflow_run:
                    logger.error(f"Workflow run {workflow_run_id} not found")
                    return {
                        "success": False,
                        "error": f"Workflow run {workflow_run_id} not found"
                    }
                
                stmt = insert(StepRun).values(
                    id=uuid4(),
                    workflow_run_id=workflow_run_id,
                    step_id=step_id,
                    step_name=params.get("step_name", step_id),
                    step_type=params.get("step_type", "action"),
                    status=core_status,
                    completed_at=completed_at,
                    result=result_data,
                    error_message=error,
                    account_id=workflow_run.account_id,
                    workspace_id=workflow_run.workspace_id,
                    created_at=datetime.now(timezone.utc).replace(tzinfo=None),
                    updated_at=datetime.now(timezone.utc).replace(tzinfo=None)
                )
                await session.execute(stmt)
            
            sla_violated = False
            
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
    
    return {"success": False, "error": "Unexpected code path"}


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
    completed_at = params.get("completed_at")
    if completed_at:
        if isinstance(completed_at, str):
            completed_at = datetime.fromisoformat(completed_at.replace('Z', '+00:00'))
        # Convert to timezone-naive for database
        if completed_at.tzinfo is not None:
            completed_at = completed_at.replace(tzinfo=None)
    else:
        completed_at = datetime.now(timezone.utc).replace(tzinfo=None)
    final_comments = params.get("final_comments")
    
    # Map extended status to core status
    core_status = _map_to_core_workflow_status(status)
    
    async for session in get_async_session():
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
            if workflow_run.sla_deadline and completed_at > workflow_run.sla_deadline:
                sla_violated = True
                logger.warning(
                    f"Workflow SLA violated: due at {workflow_run.sla_deadline}, "
                    f"completed at {completed_at}"
                )
            
            # Build final metadata
            completion_metadata = {
                "extended_status": status,
                "outputs": outputs,
                "sla_violated": sla_violated
            }
            
            if final_comments:
                completion_metadata["final_comments"] = final_comments
            
            # Calculate duration
            duration_hours = None
            if workflow_run.started_at:
                # Ensure both datetimes are timezone-naive for subtraction
                started_at_naive = workflow_run.started_at.replace(tzinfo=None) if workflow_run.started_at.tzinfo else workflow_run.started_at
                completed_at_naive = completed_at.replace(tzinfo=None) if completed_at.tzinfo else completed_at
                
                duration = completed_at_naive - started_at_naive
                duration_hours = duration.total_seconds() / 3600
                completion_metadata["duration_hours"] = round(duration_hours, 2)
            
            # Merge completion metadata into existing context
            updated_context = workflow_run.context or {}
            if isinstance(updated_context, dict):
                updated_context["completion"] = completion_metadata
            else:
                updated_context = {"completion": completion_metadata}
            
            # Update workflow run
            stmt = (
                update(WorkflowRun)
                .where(WorkflowRun.id == workflow_run_id)
                .values(
                    status=core_status,
                    completed_at=completed_at,
                    context=updated_context,
                    updated_at=datetime.now(timezone.utc).replace(tzinfo=None)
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
    
    return {"success": False, "error": "Unexpected code path"}


# Helper functions

def _map_to_core_workflow_status(extended_status: str) -> str:
    """Map extended status to core WorkflowRunStatus."""
    mapping = {
        "pending": "pending",
        "running": "running",
        "paused": "paused",
        "completed": "completed",
        "failed": "failed",
        "cancelled": "cancelled",
        "timed_out": "expired",
        
        # Approval statuses
        "approved": "completed",
        "rejected": "failed",
        "resubmitted": "pending",
        
        # Special statuses
        "on_hold": "paused",
        "awaiting_meeting": "running",
        "partially_approved": "running"
    }
    
    return mapping.get(extended_status, "running")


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
    
    async for session in get_async_session():
        try:
            # Check specific workflow or all active
            if params.get("workflow_run_id"):
                workflow_filter = WorkflowRun.id == UUID(params["workflow_run_id"])
            else:
                workflow_filter = WorkflowRun.status.in_([
                    "running",
                    "pending"
                ])
            
            # Check workflow timeouts
            stmt = (
                select(WorkflowRun)
                .where(
                    workflow_filter &
                    (WorkflowRun.sla_deadline != None) &
                    (WorkflowRun.sla_deadline < current_time)
                )
            )
            
            result = await session.execute(stmt)
            for workflow in result.scalars():
                overdue_workflows.append({
                    "workflow_run_id": str(workflow.id),
                    "sla_deadline": workflow.sla_deadline.isoformat(),
                    "overdue_hours": round(
                        (current_time - workflow.sla_deadline).total_seconds() / 3600,
                        2
                    )
                })
            
            # Note: Step-level SLA tracking is not implemented in current schema
            # Step timeout checking would require adding due_at field to StepRun
            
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
    
    return {"success": False, "error": "Unexpected code path"}


@activity.defn(name="track_workflow_event")
async def track_workflow_event_activity(event: Dict[str, Any]) -> None:
    """Track workflow event for observability."""
    try:
        from core_platform.entities.workflow import WorkflowTrackingEvent
        from core_platform.entities.workflow.workflow_tracking_event import TrackingEventType
        from core_platform.db.async_session import get_async_session
        
        async for session in get_async_session():
            # Create tracking event directly
            # Handle timestamp conversion
            timestamp = event.get("timestamp")
            if timestamp:
                if isinstance(timestamp, str):
                    timestamp = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
                # Convert to timezone-naive for database
                if timestamp.tzinfo is not None:
                    timestamp = timestamp.replace(tzinfo=None)
            else:
                timestamp = datetime.now(timezone.utc).replace(tzinfo=None)
            
            # Get workspace_id and account_id
            # workspace_id is optional (can be None for account-level workflows)
            # account_id is required
            workspace_id = event.get("workspace_id")
            account_id = event.get("account_id")
            
            if not account_id:
                logger.warning(f"Missing account_id in event, skipping tracking")
                return
            
            tracking_event = WorkflowTrackingEvent(
                workflow_run_id=UUID(event["workflow_run_id"]),
                event_type=TrackingEventType(event["event_type"]),
                step_id=event.get("step_id"),
                step_name=event.get("step_name"),
                actor_id=UUID(event["actor_id"]) if event.get("actor_id") else None,
                metadata=event.get("metadata", {}),
                timestamp=timestamp,
                workspace_id=UUID(workspace_id) if workspace_id else None,
                account_id=UUID(account_id)
            )
            session.add(tracking_event)
            await session.commit()
    except Exception as e:
        logger.error(f"Failed to track event: {e}")


@activity.defn(name="update_workflow_state")
async def update_workflow_state_activity(data: Dict[str, Any]) -> None:
    """Update workflow state in database."""
    try:
        from core_platform.entities.workflow import WorkflowRun
        from core_platform.db.async_session import get_async_session
        from sqlalchemy import update
        
        workflow_run_id = UUID(data["workflow_run_id"])
        state = data["state"]
        
        async for session in get_async_session():
            # Update workflow run state directly
            update_values = {
                "updated_at": datetime.now(timezone.utc).replace(tzinfo=None)
            }
            
            # Only update fields that are provided and exist in the table
            if state.get("status"):
                update_values["status"] = state.get("status")
            if state.get("current_step_id"):
                update_values["current_step"] = state.get("current_step_id")
            if state.get("context"):
                update_values["context"] = state.get("context")
            if state.get("error"):
                update_values["error_message"] = state.get("error")
            
            stmt = (
                update(WorkflowRun)
                .where(WorkflowRun.id == workflow_run_id)
                .values(**update_values)
            )
            await session.execute(stmt)
            await session.commit()
    except Exception as e:
        logger.error(f"Failed to update workflow state: {e}")


@activity.defn(name="create_approval_request")
async def create_approval_request_activity(data: Dict[str, Any]) -> Dict[str, Any]:
    """Create approval request for user tasks."""
    try:
        from core_platform.entities.workflow import ApprovalRequest
        from core_platform.db.async_session import get_async_session
        
        workflow_run_id = UUID(data["workflow_run_id"])
        step_id = data["step_id"]
        title = data["title"]
        assigned_to = data["assigned_to"]
        account_id = data["account_id"]
        workspace_id = data["workspace_id"]
        
        async for session in get_async_session():
            # Create approval request directly
            approval_request = ApprovalRequest(
                workflow_run_id=workflow_run_id,
                step_id=step_id,
                title=title,
                assigned_to=assigned_to,
                account_id=account_id,
                workspace_id=workspace_id,
                description=data.get("description"),
                priority=data.get("priority", "normal"),
                timeout_at=data.get("timeout_at"),
                entity_type=data.get("entity_type"),
                entity_id=UUID(data["entity_id"]) if data.get("entity_id") else None,
                metadata=data.get("metadata", {})
            )
            session.add(approval_request)
            await session.commit()
            
            return {
                "success": True,
                "approval_request_id": str(approval_request.id),
                "workflow_run_id": str(workflow_run_id),
                "step_id": step_id
            }
    except Exception as e:
        logger.error(f"Failed to create approval request: {e}")
        return {"success": False, "error": str(e)}
    
    return {"success": False, "error": "Unexpected code path"}


@activity.defn(name="update_approval_request")
async def update_approval_request_activity(data: Dict[str, Any]) -> Dict[str, Any]:
    """Update approval request status and decision."""
    try:
        from core_platform.entities.workflow import ApprovalRequest
        from core_platform.db.async_session import get_async_session
        
        workflow_run_id = UUID(data["workflow_run_id"])
        step_id = data["step_id"]
        decision = data.get("decision")  # approved or rejected
        decided_by = data.get("decided_by")
        decision_comment = data.get("decision_comment")
        
        # Validate decision
        if not decision:
            logger.error(f"No decision provided for approval request update")
            return {
                "success": False,
                "error": "Decision is required"
            }
        
        # Status should be same as decision for approval requests
        status = decision
        
        async for session in get_async_session():
            # Update all approval requests for this step
            update_values = {
                "status": status,
                "decision": decision,
                "decided_at": datetime.now(timezone.utc),
                "updated_at": datetime.now(timezone.utc).replace(tzinfo=None)
            }
            
            if decided_by:
                update_values["decided_by"] = UUID(decided_by)
            
            if decision_comment:
                update_values["comment"] = decision_comment
            
            stmt = (
                update(ApprovalRequest)
                .where(
                    (ApprovalRequest.workflow_run_id == workflow_run_id) &
                    (ApprovalRequest.step_id == step_id)
                )
                .values(**update_values)
                .returning(ApprovalRequest.id)
            )
            
            result = await session.execute(stmt)
            updated_ids = result.scalars().all()
            await session.commit()
            
            logger.info(f"Updated {len(updated_ids)} approval requests for step {step_id} to {status} (decision: {decision})")
            
            return {
                "success": True,
                "updated_count": len(updated_ids),
                "workflow_run_id": str(workflow_run_id),
                "step_id": step_id,
                "status": status
            }
    except Exception as e:
        logger.error(f"Failed to update approval request: {e}")
        return {"success": False, "error": str(e)}
    
    return {"success": False, "error": "Unexpected code path"}


@activity.defn(name="update_workflow_current_step")
async def update_workflow_current_step_activity(data: Dict[str, Any]) -> Dict[str, Any]:
    """Update workflow run's current step."""
    try:
        from core_platform.entities.workflow import WorkflowRun
        from core_platform.db.async_session import get_async_session
        
        workflow_run_id = UUID(data["workflow_run_id"])
        current_step = data.get("current_step")  # Can be None to clear
        
        async for session in get_async_session():
            stmt = (
                update(WorkflowRun)
                .where(WorkflowRun.id == workflow_run_id)
                .values(
                    current_step=current_step,
                    updated_at=datetime.now(timezone.utc).replace(tzinfo=None)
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
            
            logger.info(f"Updated workflow {workflow_run_id} current_step to {current_step}")
            
            return {
                "success": True,
                "workflow_run_id": str(workflow_run_id),
                "current_step": current_step
            }
    except Exception as e:
        logger.error(f"Failed to update workflow current step: {e}")
        return {"success": False, "error": str(e)}
    
    return {"success": False, "error": "Unexpected code path"}