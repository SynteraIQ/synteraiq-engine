"""
Temporal activities for workflow persistence.

Provides idempotent activities for recording workflow and step execution state
using the immutable definition snapshot with SLA tracking.
"""

from typing import Optional, Dict, Any, List
from uuid import UUID, uuid4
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

@activity.defn(name="create_workflow_run_activity")
async def create_workflow_run_activity(
    workflow_definition: Dict[str, Any],
    context: Dict[str, Any],
    run_id: Optional[str] = None
) -> Dict[str, Any]:
    """
    Create a new workflow run record in the database.

    Args:
        workflow_definition: Workflow definition with id, name, version, etc.
        context: Execution context with account_id, user_id, etc.
        run_id: Optional workflow run ID (generated if not provided)

    Returns:
        Created workflow run record:
            - id: Workflow run ID
            - workflow_id: Workflow definition ID
            - status: Initial status (running)
            - created_at: Creation timestamp
            - context: Stored context
    """
    from core_platform.constants import RUN_STATUS_RUNNING

    run_id = run_id or str(uuid4())

    # Extract workflow definition ID from context (most reliable source)
    workflow_id = (
        context.get("workflow", {}).get("definition_id") or  # From context.workflow.definition_id
        workflow_definition.get("id") or                      # Fallback to definition.id
        "unknown"
    )
    workflow_name = workflow_definition.get("name", workflow_id)

    logger.info(
        f"[Persistence] Initializing workflow run '{run_id}' "
        f"for workflow '{workflow_name}' (def_id: {workflow_id})"
    )

    try:
        async for session in get_async_session():
            # Store workflow definition info in context
            enriched_context = {
                **context,
                "workflow_id": workflow_id,
                "workflow_name": workflow_name,
                "workflow_version": workflow_definition.get("version", "1.0"),
                "workflow_definition": workflow_definition
            }

            # Extract entity info from context
            entity_info = context.get("entity", {})
            entity_type = entity_info.get("type", context.get("entity_type", "workflow"))
            entity_id = entity_info.get("id", context.get("entity_id", run_id))

            # Get account_id and workspace_id
            account_id = context.get("account_id")
            workspace_id = context.get("workspace_id", account_id)  # Use account_id as fallback
            user_id = context.get("user_id") or context.get("user", {}).get("id")

            # Check if workflow run already exists (created by service layer)
            run_uuid = UUID(run_id) if isinstance(run_id, str) else run_id
            stmt = select(WorkflowRun).where(WorkflowRun.id == run_uuid)
            result = await session.execute(stmt)
            existing_run = result.scalar_one_or_none()

            if existing_run:
                # Update existing workflow run with enriched context
                logger.info(f"[Persistence] Workflow run '{run_id}' already exists, updating context")
                existing_run.context = enriched_context
                existing_run.status = RUN_STATUS_RUNNING
                if not existing_run.started_at:
                    existing_run.started_at = datetime.now(timezone.utc).replace(tzinfo=None)

                await session.commit()
                await session.refresh(existing_run)

                logger.info(f"[Persistence] Updated existing workflow run '{run_id}'")

                return {
                    "id": str(existing_run.id),
                    "workflow_id": workflow_id,
                    "workflow_name": workflow_name,
                    "status": existing_run.status,
                    "created_at": existing_run.created_at.isoformat(),
                    "context": existing_run.context
                }
            else:
                # Create new workflow run
                logger.info(f"[Persistence] Creating new workflow run '{run_id}'")
                workflow_run = WorkflowRun(
                    id=run_uuid,
                    workflow_definition_id=UUID(workflow_id) if workflow_id != "unknown" else run_uuid,
                    entity_type=entity_type,
                    entity_id=UUID(entity_id) if entity_id else run_uuid,
                    run_number=run_id[:8],  # Use first 8 chars of run_id as run_number
                    status=RUN_STATUS_RUNNING,
                    account_id=UUID(account_id) if account_id else None,
                    workspace_id=UUID(workspace_id) if workspace_id else None,
                    started_by=UUID(user_id) if user_id else run_uuid,
                    context=enriched_context,
                    created_at=datetime.now(timezone.utc).replace(tzinfo=None),
                    started_at=datetime.now(timezone.utc).replace(tzinfo=None)
                )

                session.add(workflow_run)
                await session.commit()
                await session.refresh(workflow_run)

                logger.info(f"[Persistence] Created workflow run '{run_id}' with status RUNNING")

                return {
                    "id": str(workflow_run.id),
                    "workflow_id": workflow_id,
                    "workflow_name": workflow_name,
                    "status": workflow_run.status,
                    "created_at": workflow_run.created_at.isoformat(),
                    "context": workflow_run.context
                }

    except Exception as e:
        logger.error(f"[Persistence] Failed to create workflow run: {str(e)}")
        # Return minimal record on failure
        return {
            "id": run_id,
            "workflow_id": workflow_id,
            "status": "error",
            "error": str(e),
            "created_at": datetime.now(timezone.utc).replace(tzinfo=None).isoformat()
        }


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
            # Get workflow run with workflow definition eager loaded
            from sqlalchemy.orm import selectinload
            from core_platform.entities.workflow import WorkflowDefinition

            stmt = (
                select(WorkflowRun)
                .options(selectinload(WorkflowRun.workflow_definition))
                .where(WorkflowRun.id == workflow_run_id)
            )
            result = await session.execute(stmt)
            workflow_run = result.scalar_one_or_none()

            if not workflow_run:
                return {
                    "success": False,
                    "error": f"Workflow run {workflow_run_id} not found"
                }

            # Extract step info from workflow definition (not entity_snapshot!)
            step_name = params.get("step_name", step_id)  # Default to step_id if not provided
            step_type = params.get("step_type", "action")  # Default to action if not provided
            step_config = None

            # Get step configuration from workflow definition
            if workflow_run.workflow_definition and workflow_run.workflow_definition.definition:
                definition = workflow_run.workflow_definition.definition

                # Handle both flat 'steps' and nested 'step_groups' structures
                workflow_steps = []
                if isinstance(definition, dict):
                    workflow_steps = definition.get('steps', [])

                    # If no flat steps, check for step_groups
                    if not workflow_steps and 'step_groups' in definition:
                        for group in definition['step_groups']:
                            if 'steps' in group:
                                workflow_steps.extend(group['steps'])

                # Find the step by step_id
                for step in workflow_steps:
                    if step.get('step_id') == step_id or step.get('id') == step_id:
                        step_config = step
                        break

                if step_config:
                    # Get step metadata from definition
                    step_name = step_config.get("name", step_name)
                    step_type = step_config.get("type", step_type)

                    # Extract timeout if not provided
                    if not timeout_hours:
                        if "timeout_seconds" in step_config:
                            timeout_hours = step_config["timeout_seconds"] / 3600
                        elif "sla_hours" in step_config:
                            timeout_hours = step_config["sla_hours"]

                        if timeout_hours:
                            due_at = started_at + timedelta(hours=timeout_hours)

            # ✅ Runtime Resolution: Resolve users based on assignment_type
            if step_config and not assigned_to:
                assignment_type = step_config.get("assignment_type")

                # Note: assignment_type values are lowercase enum strings: 'user', 'role', 'business_role', 'dynamic', 'none'
                if assignment_type in ["role", "business_role", "dynamic"]:
                    # Get assignment metadata
                    role_info = (
                        step_config.get('assigned_to_role') or
                        step_config.get('assigned_to_business_role') or
                        step_config.get('business_role_code') or
                        step_config.get('assigned_to_dynamic') or
                        'N/A'
                    )

                    logger.info(
                        f"  🔄 Runtime resolution: Resolving users for {assignment_type.upper()} "
                        f"assignment ({role_info})"
                    )

                    try:
                        # BUSINESS_ROLE: Use ApproverResolutionService (we have business_role_id in metadata)
                        if assignment_type == "business_role":
                            from core_platform.services.workflow.core import ApproverResolutionService
                            from core_platform.repositories.core import BusinessRoleRepository

                            business_role_id = step_config.get('metadata', {}).get('business_role_id')
                            if not business_role_id:
                                # Fallback: try direct field
                                business_role_id = step_config.get('business_role_id')

                            if business_role_id:
                                business_role_repo = BusinessRoleRepository(session)
                                approver_service = ApproverResolutionService(session)

                                approvers = await approver_service.resolve_approvers_for_role(
                                    business_role_id=UUID(business_role_id),
                                    account_id=workflow_run.account_id,
                                    department_id=workflow_run.entity_snapshot.get('department_id') if workflow_run.entity_snapshot else None,
                                    workspace_id=workflow_run.workspace_id
                                )

                                assigned_to = [str(user.id) for user in approvers] if approvers else []
                            else:
                                logger.warning(f"  ⚠️ No business_role_id found in step config for {role_info}")
                                assigned_to = []

                        else:
                            # ROLE, DYNAMIC: Use generic resolve_assignment
                            from core_platform.entities.workflow.steps.assignment_types import (
                                AssignmentType,
                                AssignmentResolutionContext,
                                resolve_assignment
                            )

                            # Get entity for dynamic resolution
                            entity = None
                            entity_id = workflow_run.entity_id
                            entity_type = workflow_run.entity_type

                            # Load entity if needed for DYNAMIC resolution
                            if assignment_type == "dynamic" and entity_id:
                                if entity_type == "capex_proposal":
                                    from core_platform.entities.finance.capex import CapExProposal
                                    from sqlalchemy import select

                                    stmt = select(CapExProposal).where(CapExProposal.id == entity_id)
                                    result = await session.execute(stmt)
                                    entity = result.scalar_one_or_none()

                            # Create resolution context
                            context = AssignmentResolutionContext(
                                entity=entity,
                                entity_type=entity_type,
                                workspace_id=workflow_run.workspace_id,
                                account_id=workflow_run.account_id,
                                session=session
                            )

                            # Convert string to AssignmentType enum
                            assignment_type_enum = AssignmentType(assignment_type)

                            # Resolve assignment
                            assigned_to = await resolve_assignment(
                                assignment_type=assignment_type_enum,
                                assignment_config=step_config,
                                context=context
                            )

                        if assigned_to:
                            logger.info(
                                f"  ✅ Resolved {len(assigned_to)} user(s) for {assignment_type} "
                                f"assignment ({role_info})"
                            )
                        else:
                            # ⚠️ No users found - log warning but don't fail
                            logger.warning(
                                f"  ⚠️ No users found for {assignment_type} assignment ({role_info}) "
                                f"in account {workflow_run.account_id}. "
                                f"Step will remain pending until users are assigned."
                            )
                            assigned_to = []

                    except Exception as e:
                        logger.error(
                            f"  ❌ Failed to resolve users for {assignment_type} assignment ({role_info}): {e}",
                            exc_info=True
                        )
                        # Don't fail the workflow - just log and continue
                        assigned_to = []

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

            # ✅ Update workflow_run current_step
            workflow_run.current_step = step_id
            session.add(workflow_run)

            await session.commit()

            # 🔒 Notify entity about workflow start (first step only)
            # Delegates to entity-specific handler for business logic
            await _handle_entity_workflow_lifecycle_event(
                session=session,
                workflow_run=workflow_run,
                event_type='started',
                step_id=step_id,
                step_name=step_name
            )

            logger.info(f"Step {step_id} started for workflow {workflow_run_id} (current_step updated)")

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

            # ✅ Update workflow progress_percentage
            # Get total steps and completed steps
            stmt_total = select(StepRun).where(StepRun.workflow_run_id == workflow_run_id)
            result_total = await session.execute(stmt_total)
            all_steps = result_total.scalars().all()

            total_steps = len(all_steps)
            completed_steps = sum(1 for s in all_steps if s.status in ['completed', 'approved', 'rejected', 'skipped'])

            if total_steps > 0:
                progress = int((completed_steps / total_steps) * 100)

                # Get workflow_run to update progress
                stmt_wf = select(WorkflowRun).where(WorkflowRun.id == workflow_run_id)
                result_wf = await session.execute(stmt_wf)
                workflow_run = result_wf.scalar_one_or_none()

                if workflow_run:
                    workflow_run.progress_percentage = progress
                    session.add(workflow_run)
                    logger.info(f"Updated workflow {workflow_run_id} progress to {progress}%")

            await session.commit()

            # ========== STEP-LEVEL SIDE EFFECTS ==========
            # Handle side effects immediately when steps complete
            # Don't wait for workflow completion!

            # Get the step to check its config
            stmt_step = select(StepRun).where(
                (StepRun.workflow_run_id == workflow_run_id) &
                (StepRun.step_id == step_id)
            )
            result_step = await session.execute(stmt_step)
            step = result_step.scalar_one_or_none()

            if step and step.config:
                step_config = step.config

                # Check if this is a cross-util allocation step
                if step_config.get('entity_type') == 'CrossUtilizationRequest':
                    cross_util_request_id = step_config.get('entity_id')

                    if cross_util_request_id and status in ['approved', 'completed']:
                        logger.info(f"🔄 Cross-util step completed - executing budget transfers")

                        try:
                            from core_platform.services.finance.capex.budget import CrossUtilizationService

                            cu_service = CrossUtilizationService(session)

                            # Execute budget transfers for this request
                            transfer_result = await cu_service.execute_budget_transfers(
                                request_id=UUID(cross_util_request_id),
                                performed_by=UUID(params.get('performed_by', step.created_by))
                            )

                            logger.info(
                                f"✅ Cross-util budget transfers executed | "
                                f"request={cross_util_request_id} | "
                                f"transferred={transfer_result.get('total_transferred', 0)}"
                            )

                            await session.commit()

                        except Exception as e:
                            logger.error(
                                f"❌ Cross-util budget transfer failed: {str(e)}",
                                exc_info=True
                            )
                            # Don't fail the step - log and continue
                            # Budget can be manually corrected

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


# ==================== Helper Methods ====================

async def _handle_entity_workflow_lifecycle_event(
    session,
    workflow_run: 'WorkflowRun',
    event_type: str,
    step_id: str = None,
    step_name: str = None,
    **kwargs
) -> None:
    """
    Route workflow lifecycle events to entity-specific handlers.

    This dispatcher delegates to entity-specific handler classes that
    implement workflow lifecycle logic (status updates, locking, etc.)

    ARCHITECTURE:
    - Activity (Temporal domain) → owns workflow execution state
    - Handler (Business domain) → owns entity business logic
    - Clean separation → easy to test, easy to extend

    CURRENT STATE (2025-11-04):
    - Only CapExProposal handler exists
    - Using simple if/else (1 entity type)

    ADDING ENTITY #2 (e.g., PurchaseOrder):
    Step 1: Create handler class
      core_platform/services/procurement/workflow/
        po_workflow_lifecycle_handler.py

    Step 2: Add elif here:
      elif workflow_run.entity_type == 'PurchaseOrder':
          from core_platform.services.procurement.workflow import POWorkflowLifecycleHandler
          handler = POWorkflowLifecycleHandler(session)
          ...

    Step 3: Done! No other changes needed.

    FUTURE (3+ entities):
    - Extract to EntityHandlerRegistry pattern
    - See: docs/architecture/ENTITY_WORKFLOW_HANDLERS.md

    Args:
        session: Database session
        workflow_run: WorkflowRun entity
        event_type: Lifecycle event ('started', 'completed', 'failed')
        step_id: Step ID (for started event)
        step_name: Step name (for started event)
        **kwargs: Event-specific parameters
    """
    try:
        # Route to entity-specific handler
        if workflow_run.entity_type == 'CapExProposal':
            from core_platform.services.finance.capex.workflow import CapExProposalWorkflowLifecycleHandler

            handler = CapExProposalWorkflowLifecycleHandler(session)

            if event_type == 'started':
                # Check if this is the first step
                from core_platform.entities.workflow import StepRun

                stmt = select(StepRun).where(
                    StepRun.workflow_run_id == workflow_run.id,
                    StepRun.status.in_(['running', 'completed'])
                )
                result = await session.execute(stmt)
                existing_started_steps = result.scalars().all()

                # Only update entity on FIRST step
                if len(existing_started_steps) <= 1:  # Only current step
                    await handler.on_workflow_started(
                        proposal_id=workflow_run.entity_id,
                        workflow_run_id=workflow_run.id,
                        step_name=step_name or step_id
                    )
                    await session.commit()

            elif event_type == 'completed':
                await handler.on_workflow_completed(
                    proposal_id=workflow_run.entity_id,
                    workflow_run_id=workflow_run.id,
                    final_status=kwargs.get('final_status', 'completed')
                )
                await session.commit()

            elif event_type == 'failed':
                await handler.on_workflow_failed(
                    proposal_id=workflow_run.entity_id,
                    workflow_run_id=workflow_run.id,
                    error=kwargs.get('error', '')
                )
                await session.commit()

        # FUTURE: Add more entity types here (copy pattern above)
        # elif workflow_run.entity_type == 'PurchaseOrder':
        #     from core_platform.services.procurement.workflow import POWorkflowLifecycleHandler
        #     handler = POWorkflowLifecycleHandler(session)
        #     if event_type == 'started':
        #         await handler.on_workflow_started(...)
        #     ...

        else:
            # No handler registered for this entity type
            logger.debug(f"No workflow lifecycle handler for entity type: {workflow_run.entity_type}")

    except Exception as e:
        logger.error(
            f"Error handling workflow lifecycle event | "
            f"entity_type: {workflow_run.entity_type} | "
            f"event: {event_type} | "
            f"error: {e}",
            exc_info=True
        )
        # Don't raise - workflow should continue even if entity update fails
