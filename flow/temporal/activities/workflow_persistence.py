"""
Temporal activities for workflow persistence.

Provides idempotent activities for recording workflow and step execution state
using the immutable definition snapshot with SLA tracking.
"""

from typing import Optional, Dict, Any, List
from uuid import UUID, uuid4
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from enum import Enum
import logging

from temporalio import activity
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import and_, select, update
from sqlalchemy.dialects.postgresql import insert

from core_platform.db.async_session import get_async_session
from core_platform.entities.workflow import (
    WorkflowRun,
    StepRun,
    WorkflowRunStatus,
    StepRunStatus
)
from core_platform.constants import StepStatusEnum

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

    IDEMPOTENT: If workflow already started, returns success without updating.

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
            # ✅ IDEMPOTENCY CHECK: Get existing workflow run first
            stmt_get = select(WorkflowRun).where(WorkflowRun.id == workflow_run_id)
            result_get = await session.execute(stmt_get)
            workflow_run = result_get.scalar_one_or_none()

            if not workflow_run:
                # Wait a bit and retry once (for transaction commit propagation)
                logger.warning(f"Workflow run {workflow_run_id} not found, waiting for transaction commit...")
                import asyncio
                await asyncio.sleep(0.5)  # Wait 500ms for transaction to commit

                # Refresh session and retry
                await session.rollback()  # Clear any cached state
                result_get = await session.execute(stmt_get)
                workflow_run = result_get.scalar_one_or_none()

                if not workflow_run:
                    logger.error(f"Workflow run {workflow_run_id} not found after retry")
                    return {
                        "success": False,
                        "error": f"Workflow run {workflow_run_id} not found"
                    }

            # ✅ IDEMPOTENCY: If already started, return success without updating
            if workflow_run.started_at is not None:
                logger.info(
                    f"Workflow {workflow_run_id} already started at {workflow_run.started_at} "
                    f"(idempotent - skipping update)"
                )
                return {
                    "success": True,
                    "workflow_run_id": str(workflow_run_id),
                    "started_at": workflow_run.started_at.isoformat(),
                    "idempotent": True
                }

            # Update workflow run status (only if not already started)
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
                logger.error(f"Failed to update workflow run {workflow_run_id}")
                return {
                    "success": False,
                    "error": f"Failed to update workflow run {workflow_run_id}"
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

            # ✅ CENTRALIZED DESERIALIZATION - Use step_run.get_config()!
            from core_platform.repositories.workflow import StepRunRepository
            from core_platform.entities.workflow.steps import (
                ApprovalStep,
                BusinessRoleAssignment,
                RoleAssignment,
                DynamicAssignment,
                UserAssignment
            )

            step_run_repo = StepRunRepository(session)
            existing_step_run = await step_run_repo.find_by_workflow_run_and_step_id(
                workflow_run_id=workflow_run_id,
                step_id=step_id
            )

            if not existing_step_run:
                logger.error(
                    f"❌ StepRun not found for workflow_run={workflow_run_id} step_id={step_id} during record_step_started"
                )
                return {
                    "success": False,
                    "error": f"StepRun for {step_id} not found"
                }

            step_name = params.get("step_name", step_id)
            step_type = params.get("step_type", "action")
            step_config = None

            try:
                # ✅ Centralized deserialization to typed Pydantic model!
                step_config = existing_step_run.get_config()

                logger.info(
                    f"  📋 Step config deserialized: {type(step_config).__name__} "
                    f"(assignment type={step_config.assignment.type})"
                )

                step_name = step_config.name
                step_type = step_config.type

                # Extract timeout if not provided
                if not timeout_hours and hasattr(step_config, 'sla_hours') and step_config.sla_hours:
                    timeout_hours = step_config.sla_hours
                    due_at = started_at + timedelta(hours=timeout_hours)

            except Exception as e:
                logger.warning(f"  ⚠️ Could not deserialize step config: {e} - will skip runtime resolution")

            # ✅ Runtime Resolution: Type-safe polymorphic assignment handling!
            if step_config and not assigned_to:
                assignment_type = step_config.assignment.type

                logger.info(f"  🔍 Step assignment type: {assignment_type}")

                # Check if runtime resolution is needed
                if step_config.is_runtime_resolution:
                    # Get role/path info for logging
                    if isinstance(step_config.assignment, BusinessRoleAssignment):
                        role_info = f"{step_config.assignment.role_code} ({step_config.assignment.role_name})"
                    elif isinstance(step_config.assignment, RoleAssignment):
                        role_info = step_config.assignment.role_slug
                    elif isinstance(step_config.assignment, DynamicAssignment):
                        role_info = step_config.assignment.path
                    else:
                        role_info = 'N/A'

                    logger.info(
                        f"  🔄 Runtime resolution: Resolving users for {assignment_type.upper()} "
                        f"assignment ({role_info})"
                    )

                    try:
                        # ✅ Type-safe polymorphic handling!
                        if isinstance(step_config.assignment, BusinessRoleAssignment):
                            # Use ApproverResolutionService for business role
                            from core_platform.services.workflow.core import ApproverResolutionService

                            # ✅ Type-safe access to assignment fields!
                            business_role_id = step_config.assignment.role_id
                            role_code = step_config.assignment.role_code

                            if business_role_id:
                                approver_service = ApproverResolutionService(session)

                                # ✅ department_id comes ONLY from step metadata (no fallback)
                                step_metadata = step_config.metadata or {}
                                department_id = step_metadata.get('department_id')  # Can be None for account-level steps

                                resolver = step_metadata.get('resolver', 'unknown')
                                logger.info(
                                    f"  🔍 Resolving approvers for {role_code} | "
                                    f"resolver={resolver} | "
                                    f"department_id={department_id}"
                                )

                                approvers = await approver_service.resolve_approvers_for_role(
                                    business_role_id=business_role_id,
                                    account_id=workflow_run.account_id,
                                    department_id=department_id,
                                    workspace_id=workflow_run.workspace_id
                                )

                                assigned_to = [str(user.id) for user in approvers] if approvers else []

                                logger.info(
                                    f"  ✅ Resolved {len(assigned_to)} user(s) for "
                                    f"{step_config.assignment.role_name or role_code}"
                                )
                            else:
                                logger.warning(f"  ⚠️ No business_role_id in assignment for {role_code}")
                                assigned_to = []

                        elif isinstance(step_config.assignment, RoleAssignment):
                            # ROLE: Resolve users with system role
                            from core_platform.repositories.core import UserRepository

                            user_repo = UserRepository(session)
                            users = await user_repo.get_users_by_role_slug_and_workspace(
                                role_slug=step_config.assignment.role_slug,
                                account_id=workflow_run.account_id,
                                workspace_id=workflow_run.workspace_id
                            )

                            assigned_to = [str(user.id) for user in users] if users else []
                            logger.info(f"  ✅ Resolved {len(assigned_to)} user(s) for role {step_config.assignment.role_slug}")

                        elif isinstance(step_config.assignment, DynamicAssignment):
                            # DYNAMIC: Resolve from entity properties using EntityAdapter
                            entity_id = workflow_run.entity_id
                            entity_type = workflow_run.entity_type

                            # Load entity using adapter registry
                            entity = None
                            try:
                                from core_platform.services.workflow.adapters import get_adapter_registry

                                adapter_registry = get_adapter_registry()
                                if adapter_registry.is_registered(entity_type):
                                    adapter = adapter_registry.get_adapter(entity_type)
                                    entity = await adapter.load_entity(entity_id, session)
                                else:
                                    logger.warning(f"  ⚠️ No adapter registered for entity type: {entity_type}")
                            except Exception as e:
                                logger.error(f"  ❌ Failed to load entity for dynamic assignment: {e}")

                            if entity:
                                # Navigate dynamic path
                                from core_platform.entities.workflow.steps.assignment_types import _resolve_dynamic_path

                                assigned_to = _resolve_dynamic_path(entity, step_config.assignment.path)
                                logger.info(f"  ✅ Resolved {len(assigned_to)} user(s) from {step_config.assignment.path}")
                            else:
                                logger.warning(f"  ⚠️ Could not load entity for dynamic resolution")
                                assigned_to = []

                        if not assigned_to:
                            # ⚠️ No users found - workflow will wait for approval signal
                            # Permission resolver will check at QUERY time (when UI loads)
                            # Once admin assigns the business role, they'll be able to approve
                            logger.warning(
                                f"  ⚠️ No users found for {assignment_type.upper()} assignment ({role_info}) "
                                f"in account {workflow_run.account_id}. "
                                f"Step will wait for approval - admin can assign role later."
                            )
                            # Continue with empty assigned_to - don't fail the workflow

                    except Exception as e:
                        # Log error but DON'T fail the workflow - let it wait
                        # Permission resolver will handle validation at query/action time
                        error_msg = str(e)
                        logger.warning(
                            f"  ⚠️ Error resolving {assignment_type.upper()} assignment: {error_msg}. "
                            f"Step will wait for approval.",
                            exc_info=True
                        )
                        # Continue with empty assigned_to - don't fail the workflow
                        assigned_to = []

                elif isinstance(step_config.assignment, UserAssignment):
                    users = step_config.assignment.users or []
                    assigned_to = [str(u) for u in users]
                    logger.info(
                        f"  ✅ User assignment: {len(assigned_to)} explicit user(s) for step {step_id}"
                    )

            # Merge context metadata without losing existing config/resolution info
            existing_context = existing_step_run.context or {}
            if not isinstance(existing_context, dict):
                existing_context = {}

            metadata = existing_context.get("metadata", {}) or {}
            metadata.update({
                "assigned_to": assigned_to,
                "due_at": due_at.isoformat() if due_at else None,
                "timeout_hours": timeout_hours
            })
            existing_context["metadata"] = metadata

            if assigned_to:
                existing_context["resolved_assignees"] = assigned_to
            elif "resolved_assignees" not in existing_context:
                existing_context["resolved_assignees"] = []

            existing_step_run.context = existing_context

            previous_status = existing_step_run.status or StepStatusEnum.PENDING.value
            transitionable_statuses = {
                StepStatusEnum.PENDING.value,
                StepStatusEnum.NOT_STARTED.value
            }

            new_status = (
                StepStatusEnum.RUNNING.value
                if previous_status in transitionable_statuses
                else previous_status
            )

            status_changed = new_status != previous_status
            existing_step_run.status = new_status

            # For approval steps, don't set started_at here - it will be set when approval decision is made
            # For automation steps, set started_at when processing begins
            if not existing_step_run.started_at:
                # Check if this is an approval step
                is_approval_step = False
                if step_config and hasattr(step_config, 'type'):
                    is_approval_step = step_config.type == "approval"

                if not is_approval_step:
                    # Only set started_at for non-approval steps
                    existing_step_run.started_at = started_at

            existing_step_run.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)

            session.add(existing_step_run)

            # ✅ Update workflow_run current_step
            workflow_run.current_step = step_id
            session.add(workflow_run)

            await session.commit()

            if status_changed and new_status == StepStatusEnum.RUNNING.value:
                # 🔒 Notify entity about workflow start (first actionable step)
                await _handle_entity_workflow_lifecycle_event(
                    session=session,
                    workflow_run=workflow_run,
                    event_type='started',
                    step_id=step_id,
                    step_name=step_name
                )

            logger.info(
                f"Step {step_id} recorded for workflow {workflow_run_id} (status={new_status})"
            )

            return {
                "success": True,
                "workflow_run_id": str(workflow_run_id),
                "step_id": step_id,
                "status": new_status,
                "started_at": started_at.isoformat(),
                "due_at": due_at.isoformat() if due_at else None,
                # So ApprovalAgent / create_approval_request see runtime-resolved users
                "assigned_to": assigned_to,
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
    # Don't default to now() - only set if explicitly provided for terminal statuses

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
                "approvals_received": approvals_received
            }

            # Only include completed_at in result if it was provided
            if completed_at:
                result_data["completed_at"] = completed_at.isoformat()

            if error:
                result_data["error"] = error
            if comments:
                result_data["comments"] = comments
            if meeting_notes:
                result_data["meeting_notes"] = meeting_notes

            # ✅ IDEMPOTENCY CHECK: Get existing step run first
            stmt_get = select(StepRun).where(
                (StepRun.workflow_run_id == workflow_run_id) &
                (StepRun.step_definition_id == step_id)
            )
            result_get = await session.execute(stmt_get)
            existing_step = result_get.scalar_one_or_none()

            # ✅ IDEMPOTENCY: If already completed, return success without updating
            if existing_step and existing_step.completed_at is not None:
                logger.info(
                    f"Step {step_id} in workflow {workflow_run_id} already completed at "
                    f"{existing_step.completed_at} (idempotent - skipping update)"
                )
                return {
                    "success": True,
                    "workflow_run_id": str(workflow_run_id),
                    "step_id": step_id,
                    "status": existing_step.status,
                    "completed_at": existing_step.completed_at.isoformat(),
                    "idempotent": True
                }

            # Update step run (only if not already completed)
            # Note: approvals_received and meta_data columns don't exist, using result instead
            stmt = (
                update(StepRun)
                .where(
                    (StepRun.workflow_run_id == workflow_run_id) &
                    (StepRun.step_definition_id == step_id)  # step_id parameter contains definition ID from Temporal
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
                (StepRun.step_definition_id == step_id)  # step_id parameter contains definition ID from Temporal
            )
            result_step = await session.execute(stmt_step)
            step = result_step.scalar_one_or_none()

            # Note: Entity-specific business logic should be handled in lifecycle handlers
            # not in generic workflow persistence activities
            logger.info(
                f"✅ Successfully recorded step completion | "
                f"step_id={step_id} | step_status={status}"
            )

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

    logger.info(
        f"🔍 [RECORD-COMPLETION] ═════════════════════════════════════════════════════════════\n"
        f"🔍 [RECORD-COMPLETION] ACTIVITY ENTRY: record_workflow_completed\n"
        f"🔍 [RECORD-COMPLETION] ═════════════════════════════════════════════════════════════\n"
        f"🔍 [RECORD-COMPLETION] Parameters:\n"
        f"🔍 [RECORD-COMPLETION]   - workflow_run_id: {workflow_run_id}\n"
        f"🔍 [RECORD-COMPLETION]   - status: '{status}'\n"
        f"🔍 [RECORD-COMPLETION]   - final_comments: '{final_comments}'\n"
        f"🔍 [RECORD-COMPLETION]   - completed_at: {completed_at}\n"
        f"🔍 [RECORD-COMPLETION]   - outputs keys: {list(outputs.keys()) if outputs else []}\n"
        f"🔍 [RECORD-COMPLETION] ═════════════════════════════════════════════════════════════"
    )

    # Map extended status to core status
    core_status = _map_to_core_workflow_status(status)

    logger.info(f"🔍 [RECORD-COMPLETION] Status mapping: '{status}' → '{core_status}'")


    async for session in get_async_session():
        try:
            # ✅ IDEMPOTENCY CHECK: Get existing workflow run first
            stmt_get = select(WorkflowRun).where(WorkflowRun.id == workflow_run_id)
            result_get = await session.execute(stmt_get)
            workflow_run = result_get.scalar_one_or_none()

            if not workflow_run:
                logger.error(
                    f"🔍 [RECORD-COMPLETION] ❌ ERROR: Workflow run not found | "
                    f"workflow_run_id={workflow_run_id}"
                )
                return {
                    "success": False,
                    "error": f"Workflow run {workflow_run_id} not found"
                }

            logger.info(
                f"🔍 [RECORD-COMPLETION] ✅ Workflow run loaded from database:\n"
                f"🔍 [RECORD-COMPLETION]   - entity_type: '{workflow_run.entity_type}'\n"
                f"🔍 [RECORD-COMPLETION]   - entity_id: {workflow_run.entity_id}\n"
                f"🔍 [RECORD-COMPLETION]   - current_status: '{workflow_run.status}'\n"
                f"🔍 [RECORD-COMPLETION]   - already_completed: {workflow_run.completed_at is not None}"
            )

            # ✅ IDEMPOTENCY: If already completed, return success without updating
            if workflow_run.completed_at is not None:
                logger.info(
                    f"Workflow {workflow_run_id} already completed at {workflow_run.completed_at} "
                    f"(idempotent - skipping update)"
                )
                return {
                    "success": True,
                    "workflow_run_id": str(workflow_run_id),
                    "status": workflow_run.status,
                    "completed_at": workflow_run.completed_at.isoformat(),
                    "idempotent": True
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
                f"🔍 [RECORD-COMPLETION] ✅ Database updated: workflow_run.status = '{core_status}', completed_at = {completed_at}"
            )

            logger.info(
                f"🔍 [RECORD-COMPLETION] ─────────────────────────────────────────────────────────────\n"
                f"🔍 [RECORD-COMPLETION] CALLING LIFECYCLE DISPATCHER:\n"
                f"🔍 [RECORD-COMPLETION]   - workflow_run_id: {workflow_run_id}\n"
                f"🔍 [RECORD-COMPLETION]   - entity_type: '{workflow_run.entity_type}'\n"
                f"🔍 [RECORD-COMPLETION]   - entity_id: {workflow_run.entity_id}\n"
                f"🔍 [RECORD-COMPLETION]   - event_type: 'completed'\n"
                f"🔍 [RECORD-COMPLETION]   - final_status: '{status}'\n"
                f"🔍 [RECORD-COMPLETION] ─────────────────────────────────────────────────────────────"
            )

            # Extract approved_amount only from the final approval step's output (outputs keyed by step_definition_id)
            approved_amount = None
            outputs = params.get("outputs", {})
            if isinstance(outputs, dict) and outputs:
                stmt_final = (
                    select(StepRun.step_definition_id)
                    .where(
                        and_(
                            StepRun.workflow_run_id == workflow_run_id,
                            StepRun.step_type == "approval"
                        )
                    )
                    .order_by(StepRun.sequence.desc())
                    .limit(1)
                )
                result_final = await session.execute(stmt_final)
                final_step_definition_id = result_final.scalar_one_or_none()
                if final_step_definition_id is not None:
                    step_out = outputs.get(str(final_step_definition_id))
                    if isinstance(step_out, dict) and step_out.get("approved_amount") is not None:
                        approved_amount = step_out.get("approved_amount")
                        logger.info(
                            f"🔍 [RECORD-COMPLETION] approved_amount={approved_amount} from final approval step {final_step_definition_id}"
                        )

            # Notify entity about workflow completion
            await _handle_entity_workflow_lifecycle_event(
                session=session,
                workflow_run=workflow_run,
                event_type='completed',
                final_status=status,  # Pass the actual status (approved/rejected/failed)
                approved_amount=approved_amount
            )
            await session.commit()

            logger.info(
                f"🔍 [RECORD-COMPLETION] ✅ Lifecycle handler returned successfully, changes committed"
            )

            logger.info(
                f"🔍 [RECORD-COMPLETION] ═════════════════════════════════════════════════════════════\n"
                f"🔍 [RECORD-COMPLETION] ACTIVITY EXIT: record_workflow_completed - SUCCESS\n"
                f"🔍 [RECORD-COMPLETION]   - workflow_run_id: {workflow_run_id}\n"
                f"🔍 [RECORD-COMPLETION]   - final_status: '{status}'\n"
                f"🔍 [RECORD-COMPLETION]   - duration: {duration_hours:.2f} hours\n"
                f"🔍 [RECORD-COMPLETION] ═════════════════════════════════════════════════════════════"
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
            # Raise the exception with context so Temporal knows the activity failed
            raise Exception(f"Failed to record workflow completion for {workflow_run_id}: {str(e)}") from e

    # This should never be reached
    raise Exception("Unexpected code path in record_workflow_completed")


@activity.defn(name="record_workflow_held")
async def record_workflow_held(params: Dict[str, Any]) -> Dict[str, Any]:
    """
    Record workflow hold event and update entity status.

    Calls the entity-specific lifecycle handler to update proposal status.

    Args:
        params: {
            workflow_run_id: UUID,
            step_id: str,
            reason: str (optional)
        }

    Returns:
        Dict with success status
    """
    workflow_run_id = UUID(params["workflow_run_id"])
    step_id = params["step_id"]
    reason = params.get("reason")

    logger.info(
        f"🔍 [RECORD-HOLD] Recording workflow hold | "
        f"workflow_run_id={workflow_run_id} | step_id={step_id} | reason={reason}"
    )

    async for session in get_async_session():
        try:
            # Get workflow run to determine entity type
            stmt = select(WorkflowRun).where(WorkflowRun.id == workflow_run_id)
            result = await session.execute(stmt)
            workflow_run = result.scalar_one_or_none()

            if not workflow_run:
                logger.error(f"Workflow run {workflow_run_id} not found")
                return {"success": False, "error": "Workflow run not found"}

            # Call entity-specific lifecycle handler
            from core_platform.services.workflow.entity_lifecycle_registry import get_lifecycle_handler

            handler = get_lifecycle_handler(workflow_run.entity_type, session)
            if handler:
                logger.info(
                    f"✅ [RECORD-HOLD] Lifecycle handler resolved | "
                    f"entity_type={workflow_run.entity_type} | "
                    f"handler={handler.__class__.__name__}"
                )
                await handler.on_workflow_held(
                    entity_id=workflow_run.entity_id,
                    workflow_run_id=workflow_run_id,
                    step_id=step_id,
                    reason=reason
                )
            else:
                logger.error(
                    f"❌ [RECORD-HOLD] No lifecycle handler registered | "
                    f"entity_type={workflow_run.entity_type} | "
                    f"workflow_run_id={workflow_run_id} | "
                    f"entity_id={workflow_run.entity_id}"
                )

            await session.commit()

            logger.info(
                f"✅ Workflow hold recorded | "
                f"workflow_run_id={workflow_run_id} | "
                f"entity_type={workflow_run.entity_type} | "
                f"entity_id={workflow_run.entity_id}"
            )

            return {
                "success": True,
                "workflow_run_id": str(workflow_run_id),
                "step_id": step_id
            }

        except Exception as e:
            await session.rollback()
            logger.error(f"Error recording workflow hold: {e}")
            raise Exception(f"Failed to record workflow hold for {workflow_run_id}: {str(e)}") from e

    raise Exception("Unexpected code path in record_workflow_held")


@activity.defn(name="record_workflow_released")
async def record_workflow_released(params: Dict[str, Any]) -> Dict[str, Any]:
    """
    Record workflow release event and update entity status.

    Calls the entity-specific lifecycle handler to update proposal status.

    Args:
        params: {
            workflow_run_id: UUID,
            step_id: str
        }

    Returns:
        Dict with success status
    """
    workflow_run_id = UUID(params["workflow_run_id"])
    step_id = params["step_id"]

    logger.info(
        f"🔍 [RECORD-RELEASE] Recording workflow release | "
        f"workflow_run_id={workflow_run_id} | step_id={step_id}"
    )

    async for session in get_async_session():
        try:
            # Get workflow run to determine entity type
            stmt = select(WorkflowRun).where(WorkflowRun.id == workflow_run_id)
            result = await session.execute(stmt)
            workflow_run = result.scalar_one_or_none()

            if not workflow_run:
                logger.error(f"Workflow run {workflow_run_id} not found")
                return {"success": False, "error": "Workflow run not found"}

            # Call entity-specific lifecycle handler
            from core_platform.services.workflow.entity_lifecycle_registry import get_lifecycle_handler

            handler = get_lifecycle_handler(workflow_run.entity_type, session)
            if handler:
                logger.info(
                    f"✅ [RECORD-RELEASE] Lifecycle handler resolved | "
                    f"entity_type={workflow_run.entity_type} | "
                    f"handler={handler.__class__.__name__}"
                )
                await handler.on_workflow_released(
                    entity_id=workflow_run.entity_id,
                    workflow_run_id=workflow_run_id,
                    step_id=step_id
                )
            else:
                logger.error(
                    f"❌ [RECORD-RELEASE] No lifecycle handler registered | "
                    f"entity_type={workflow_run.entity_type} | "
                    f"workflow_run_id={workflow_run_id} | "
                    f"entity_id={workflow_run.entity_id}"
                )

            await session.commit()

            logger.info(
                f"✅ Workflow release recorded | "
                f"workflow_run_id={workflow_run_id} | "
                f"entity_type={workflow_run.entity_type} | "
                f"entity_id={workflow_run.entity_id}"
            )

            return {
                "success": True,
                "workflow_run_id": str(workflow_run_id),
                "step_id": step_id
            }

        except Exception as e:
            await session.rollback()
            logger.error(f"Error recording workflow release: {e}")
            raise Exception(f"Failed to record workflow release for {workflow_run_id}: {str(e)}") from e

    raise Exception("Unexpected code path in record_workflow_released")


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
        "rejected": "rejected",  # Keep as rejected (not failed)
        "resubmitted": "pending",

        # Special statuses
        "on_hold": "paused",
        "awaiting_meeting": "running",
        "partially_approved": "running"
    }

    return mapping.get(extended_status, "running")


def _find_step_in_snapshot(snapshot: Dict[str, Any], step_id: str) -> Optional[Dict[str, Any]]:
    """
    Find step configuration in workflow snapshot.

    Supports the new 'items' structure where each item can be:
    - A Step (has 'id' directly)
    - A StepGroup (has nested 'steps' list)
    """
    if "items" not in snapshot:
        return None

    for item in snapshot["items"]:
        # Check if item is a Step (has id directly)
        if item.get("id") == step_id:
            return item
        # Check if item is a StepGroup (has nested steps)
        if "steps" in item:
            for step in item["steps"]:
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
    logger.info(
        f"🔍 [LIFECYCLE-DISPATCHER] ═════════════════════════════════════════════════════════════\n"
        f"🔍 [LIFECYCLE-DISPATCHER] DISPATCHER ENTRY: _handle_entity_workflow_lifecycle_event\n"
        f"🔍 [LIFECYCLE-DISPATCHER] ═════════════════════════════════════════════════════════════\n"
        f"🔍 [LIFECYCLE-DISPATCHER] Parameters:\n"
        f"🔍 [LIFECYCLE-DISPATCHER]   - workflow_run_id: {workflow_run.id}\n"
        f"🔍 [LIFECYCLE-DISPATCHER]   - entity_type: '{workflow_run.entity_type}'\n"
        f"🔍 [LIFECYCLE-DISPATCHER]   - entity_id: {workflow_run.entity_id}\n"
        f"🔍 [LIFECYCLE-DISPATCHER]   - event_type: '{event_type}'\n"
        f"🔍 [LIFECYCLE-DISPATCHER]   - step_id: {step_id}\n"
        f"🔍 [LIFECYCLE-DISPATCHER]   - step_name: {step_name}\n"
        f"🔍 [LIFECYCLE-DISPATCHER]   - kwargs: {kwargs}\n"
        f"🔍 [LIFECYCLE-DISPATCHER] ═════════════════════════════════════════════════════════════"
    )

    # ✅ Capture values BEFORE try block to avoid lazy-loading in exception handler
    # (SQLAlchemy will raise PendingRollbackError if session is rolled back)
    entity_type_str = str(workflow_run.entity_type)
    entity_id_str = str(workflow_run.entity_id)
    workflow_run_id_str = str(workflow_run.id)

    try:
        # Route to entity-specific handler via registry
        from core_platform.services.workflow.entity_lifecycle_registry import get_lifecycle_handler

        handler = get_lifecycle_handler(workflow_run.entity_type, session)

        if handler:
            logger.info(
                f"🔍 [LIFECYCLE-DISPATCHER] ✅ Found handler for entity_type='{workflow_run.entity_type}'"
            )

            if event_type == 'started':
                logger.info(
                    f"🔍 [LIFECYCLE-DISPATCHER] Event type 'started' - checking if this is first step"
                )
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
                    logger.info(
                        f"🔍 [LIFECYCLE-DISPATCHER] ✅ First step detected, calling handler.on_workflow_started"
                    )
                    await handler.on_workflow_started(
                        entity_id=workflow_run.entity_id,
                        workflow_run_id=workflow_run.id,
                        step_name=step_name or step_id
                    )
                    await session.commit()
                    logger.info(
                        f"🔍 [LIFECYCLE-DISPATCHER] ✅ on_workflow_started completed and committed"
                    )
                else:
                    logger.info(
                        f"🔍 [LIFECYCLE-DISPATCHER] ⏭️  Not first step ({len(existing_started_steps)} steps already started), skipping on_workflow_started"
                    )

            elif event_type == 'completed':
                final_status = kwargs.get('final_status', 'completed')
                approved_amount = kwargs.get('approved_amount')
                logger.info(
                    f"🔍 [LIFECYCLE-DISPATCHER] BEFORE handler.on_workflow_completed | "
                    f"entity_id={workflow_run.entity_id}, workflow_run_id={workflow_run.id}, "
                    f"final_status='{final_status}', approved_amount={approved_amount}"
                )

                await handler.on_workflow_completed(
                    entity_id=workflow_run.entity_id,
                    workflow_run_id=workflow_run.id,
                    final_status=final_status,
                    approved_amount=approved_amount
                )

                logger.info(
                    f"🔍 [LIFECYCLE-DISPATCHER] AFTER handler.on_workflow_completed (before commit) | "
                    f"entity_id={workflow_run.entity_id}"
                )

                await session.commit()

                logger.info(
                    f"🔍 [LIFECYCLE-DISPATCHER] AFTER session.commit | "
                    f"entity_id={workflow_run.entity_id} - COMPLETED SUCCESSFULLY"
                )

            elif event_type == 'failed':
                error_message = kwargs.get('error', '')
                logger.info(
                    f"🔍 [LIFECYCLE-DISPATCHER] Event type 'failed', calling handler.on_workflow_failed | "
                    f"error='{error_message}'"
                )
                if hasattr(handler, 'on_workflow_failed'):
                    await handler.on_workflow_failed(
                        entity_id=workflow_run.entity_id,
                        workflow_run_id=workflow_run.id,
                        error=error_message
                    )
                await session.commit()
                logger.info(
                    f"🔍 [LIFECYCLE-DISPATCHER] ✅ on_workflow_failed completed and committed"
                )

            logger.info(
                f"🔍 [LIFECYCLE-DISPATCHER] ═════════════════════════════════════════════════════════════\n"
                f"🔍 [LIFECYCLE-DISPATCHER] DISPATCHER EXIT: SUCCESS\n"
                f"🔍 [LIFECYCLE-DISPATCHER]   - entity_type: '{workflow_run.entity_type}'\n"
                f"🔍 [LIFECYCLE-DISPATCHER]   - event_type: '{event_type}'\n"
                f"🔍 [LIFECYCLE-DISPATCHER]   - entity_id: {workflow_run.entity_id}\n"
                f"🔍 [LIFECYCLE-DISPATCHER] ═════════════════════════════════════════════════════════════"
            )

        else:
            from core_platform.services.workflow.entity_lifecycle_registry import get_lifecycle_handler_registry
            registry = get_lifecycle_handler_registry()
            available_types = [h.entity_type for h in registry._handlers.values()]

            logger.warning(
                f"⚠️ [LIFECYCLE-DISPATCHER] ═════════════════════════════════════════════════════════════\n"
                f"⚠️ [LIFECYCLE-DISPATCHER] NO HANDLER FOUND\n"
                f"⚠️ [LIFECYCLE-DISPATCHER]   - entity_type: '{workflow_run.entity_type}' (not recognized)\n"
                f"⚠️ [LIFECYCLE-DISPATCHER]   - entity_id: {workflow_run.entity_id}\n"
                f"⚠️ [LIFECYCLE-DISPATCHER]   - event_type: '{event_type}'\n"
                f"⚠️ [LIFECYCLE-DISPATCHER]   - Registered handlers: {available_types}\n"
                f"⚠️ [LIFECYCLE-DISPATCHER]   - Entity status will NOT be updated!\n"
                f"⚠️ [LIFECYCLE-DISPATCHER]   - To add handler: Implement EntityLifecycleHandler and register in entity_lifecycle_registry.py\n"
                f"⚠️ [LIFECYCLE-DISPATCHER] ═════════════════════════════════════════════════════════════"
            )

    except Exception as e:
        # ✅ Use captured string values to avoid lazy-loading from potentially rolled-back session
        logger.error(
            f"❌ [LIFECYCLE-DISPATCHER] ═════════════════════════════════════════════════════════════\n"
            f"❌ [LIFECYCLE-DISPATCHER] EXCEPTION IN DISPATCHER\n"
            f"❌ [LIFECYCLE-DISPATCHER]   - workflow_run_id: {workflow_run_id_str}\n"
            f"❌ [LIFECYCLE-DISPATCHER]   - entity_type: '{entity_type_str}'\n"
            f"❌ [LIFECYCLE-DISPATCHER]   - entity_id: {entity_id_str}\n"
            f"❌ [LIFECYCLE-DISPATCHER]   - event_type: '{event_type}'\n"
            f"❌ [LIFECYCLE-DISPATCHER]   - error: {str(e)}\n"
            f"❌ [LIFECYCLE-DISPATCHER] ═════════════════════════════════════════════════════════════",
            exc_info=True
        )
        # Re-raise to ensure Temporal sees the failure
        raise


@activity.defn(name="get_workflow_step_statuses")
async def get_workflow_step_statuses(params: Dict[str, Any]) -> Dict[str, Any]:
    """
    Get all step statuses for a workflow run.

    Args:
        params: {
            workflow_run_id: UUID
        }

    Returns:
        Dict with step statuses: {
            "workflow_run_id": str,
            "steps": [{"step_id": str, "status": str, "started_at": str, "completed_at": str}, ...]
        }
    """
    workflow_run_id = UUID(params["workflow_run_id"])

    async for session in get_async_session():
        try:
            # Query all step runs for this workflow
            stmt = (
                select(StepRun)
                .where(StepRun.workflow_run_id == workflow_run_id)
                .order_by(StepRun.started_at)
            )

            result = await session.execute(stmt)
            step_runs = result.scalars().all()

            steps = []
            for step_run in step_runs:
                steps.append({
                    "step_id": step_run.step_definition_id,
                    "step_name": step_run.step_name,
                    "status": step_run.status,
                    "started_at": step_run.started_at.isoformat() if step_run.started_at else None,
                    "completed_at": step_run.completed_at.isoformat() if step_run.completed_at else None
                })

            logger.info(
                f"🔍 [GET-STEP-STATUSES] Retrieved {len(steps)} step runs | "
                f"workflow_run_id={workflow_run_id} | "
                f"Details: {[(s['step_id'], s['status']) for s in steps]}"
            )

            return {
                "workflow_run_id": str(workflow_run_id),
                "steps": steps
            }

        except Exception as e:
            logger.error(f"Error retrieving step statuses for workflow {workflow_run_id}: {e}")
            raise Exception(f"Failed to get step statuses for {workflow_run_id}: {str(e)}") from e

    raise Exception("Unexpected code path in get_workflow_step_statuses")



@activity.defn(name="get_step_runs_for_workflow_run")
async def get_step_runs_for_workflow_run(params: Dict[str, Any]) -> Dict[str, Any]:
    """
    Load all step_runs for a workflow_run_id, ordered by sequence.

    This is the source of truth for execution - step_runs are already created
    at submission time with approval chains expanded.

    Args:
        params: Dictionary containing:
            - workflow_run_id: UUID string of the workflow run

    Returns:
        Dictionary containing:
            - step_runs: List of step_run dictionaries (already ordered by sequence)
            - count: Number of step_runs
    """
    from core_platform.repositories.workflow.step_run import StepRunRepository

    logger.info(
        f"get_step_runs_for_workflow_run - Loading step_runs",
        extra={
            "workflow_run_id": params.get("workflow_run_id")
        }
    )

    async for session in get_async_session():
        try:
            workflow_run_id = UUID(params["workflow_run_id"])

            # Query step_runs from database (already ordered by sequence)
            step_run_repo = StepRunRepository(session)
            step_runs = await step_run_repo.find_by_workflow_run(workflow_run_id)

            logger.info(
                f"get_step_runs_for_workflow_run - Found {len(step_runs)} step_runs",
                extra={
                    "workflow_run_id": str(workflow_run_id),
                    "step_count": len(step_runs)
                }
            )

            # Convert step_runs to dictionaries for serialization
            step_run_dicts = []
            for step_run in step_runs:
                step_run_dict = {
                    "id": str(step_run.id),
                    "step_definition_id": step_run.step_definition_id,
                    "step_name": step_run.step_name,
                    "step_type": step_run.step_type,
                    "sequence": step_run.sequence,
                    "status": step_run.status,
                    "context": step_run.context or {},
                    "parent_group_id": step_run.parent_group_id,
                    "account_id": str(step_run.account_id) if step_run.account_id else None,
                    "workspace_id": str(step_run.workspace_id) if step_run.workspace_id else None
                }
                step_run_dicts.append(step_run_dict)

            return {
                "step_runs": step_run_dicts,
                "count": len(step_run_dicts)
            }

        except Exception as e:
            logger.error(
                f"get_step_runs_for_workflow_run - Failed: {e}",
                exc_info=True,
                extra={
                    "workflow_run_id": params.get("workflow_run_id")
                }
            )
            raise


@activity.defn(name="expand_approval_chain")
async def expand_approval_chain(params: Dict[str, Any]) -> Dict[str, Any]:
    """
    Expand an approval_chain step group into concrete approval steps.

    NOTE: approval_chain is a dynamic step group - it only exists in workflow definition,
    NOT as a step_run. This activity loads the step definition and creates child step_runs.

    Args:
        params: Dictionary containing:
            - workflow_run_id: UUID of workflow run
            - step_id: ID of approval_chain step from workflow definition
            - workflow_context: Current workflow context (flattened)
            - entity_type: Entity type (e.g., 'CapExProposal')
            - entity_id: Entity UUID
            - workspace_id: Workspace UUID
            - account_id: Account UUID

    Returns:
        Dictionary containing:
            - expanded_step_ids: List of created step_run IDs
            - expanded_count: Number of steps created
            - strategy: Strategy name used for expansion
    """
    from core_platform.services.workflow.approval_chain_executor import ApprovalChainExecutor
    from core_platform.repositories.workflow.run import WorkflowRunRepository
    from core_platform.entities.workflow.steps import ApprovalChainStep

    logger.info(
        f"expand_approval_chain - Starting expansion",
        extra={
            "workflow_run_id": params.get("workflow_run_id"),
            "step_id": params.get("step_id")
        }
    )

    async for session in get_async_session():
        try:
            from sqlalchemy import select
            from sqlalchemy.orm import selectinload
            from core_platform.entities.workflow import WorkflowDefinition

            workflow_run_id = UUID(params["workflow_run_id"])
            step_id = params["step_id"]
            workflow_context = params["workflow_context"]

            # Get workflow run with eagerly loaded workflow definition
            workflow_run_repo = WorkflowRunRepository(session)
            workflow_run = await workflow_run_repo.get_by_id(workflow_run_id)

            if not workflow_run:
                raise ValueError(f"Workflow run not found: {workflow_run_id}")

            # Eagerly load the workflow definition to avoid lazy loading issues
            result = await session.execute(
                select(WorkflowDefinition)
                .where(WorkflowDefinition.id == workflow_run.workflow_definition_id)
            )
            workflow_definition = result.scalar_one_or_none()

            if not workflow_definition:
                raise ValueError(f"Workflow definition not found: {workflow_run.workflow_definition_id}")

            # Find approval_chain step in workflow definition
            approval_chain_step_dict = None
            if workflow_definition.definition and 'items' in workflow_definition.definition:
                for item in workflow_definition.definition['items']:
                    if item.get('id') == step_id and item.get('type') == 'approval_chain':
                        approval_chain_step_dict = item
                        break

            if not approval_chain_step_dict:
                raise ValueError(f"Approval chain step not found in workflow definition: {step_id}")

            # Parse step definition into ApprovalChainStep object
            approval_chain_step = ApprovalChainStep(**approval_chain_step_dict)

            # Parse UUIDs, handling None for workspace_id
            entity_id = UUID(params["entity_id"])
            account_id = UUID(params["account_id"])
            workspace_id_str = params.get("workspace_id")
            workspace_id = UUID(workspace_id_str) if workspace_id_str and workspace_id_str != "None" else None

            # Normalize entity_type: capex_proposal -> CapExProposal
            # The adapter registry expects PascalCase entity names
            entity_type = params["entity_type"]
            if entity_type == "capex_proposal":
                entity_type = "CapExProposal"

            # IDEMPOTENCY CHECK: Check if approval_chain already expanded
            # Query for existing step_runs with this parent_group_id
            from core_platform.entities.workflow import StepRun
            existing_check = await session.execute(
                select(StepRun)
                .where(StepRun.workflow_run_id == workflow_run_id)
                .where(StepRun.parent_group_id == step_id)
            )
            existing_step_runs = existing_check.scalars().all()

            if existing_step_runs:
                # Already expanded - return existing step IDs (idempotent)
                expanded_step_ids = [str(step.id) for step in existing_step_runs]

                logger.info(
                    f"expand_approval_chain - Already expanded (idempotent)",
                    extra={
                        "workflow_run_id": str(workflow_run_id),
                        "step_id": step_id,
                        "expanded_count": len(expanded_step_ids),
                        "note": "Returning existing step_run IDs"
                    }
                )

                return {
                    "expanded_step_ids": expanded_step_ids,
                    "expanded_count": len(expanded_step_ids),
                    "strategy": approval_chain_step.strategy,
                    "already_expanded": True
                }

            # Not yet expanded - create new step_runs
            executor = ApprovalChainExecutor(session)
            expanded_step_runs = await executor.expand_and_create_steps(
                workflow_run_id=workflow_run_id,
                approval_chain_step_definition=approval_chain_step,
                workflow_context=workflow_context,
                entity_type=entity_type,
                entity_id=entity_id,
                workspace_id=workspace_id,
                account_id=account_id
            )

            # Commit to database
            await session.commit()

            expanded_step_ids = [str(step.id) for step in expanded_step_runs]
            strategy_name = approval_chain_step.strategy

            logger.info(
                f"expand_approval_chain - Success",
                extra={
                    "workflow_run_id": str(workflow_run_id),
                    "step_id": step_id,
                    "expanded_count": len(expanded_step_ids),
                    "strategy": strategy_name
                }
            )

            return {
                "expanded_step_ids": expanded_step_ids,
                "expanded_count": len(expanded_step_ids),
                "strategy": strategy_name
            }

        except Exception as e:
            logger.error(
                f"expand_approval_chain - Failed: {e}",
                exc_info=True,
                extra={
                    "workflow_run_id": params.get("workflow_run_id"),
                    "step_id": params.get("step_id")
                }
            )
            await session.rollback()
            raise

    raise Exception("Unexpected code path in expand_approval_chain")


@activity.defn(name="load_step_for_execution")
async def load_step_for_execution(params: Dict[str, Any]) -> Dict[str, Any]:
    """
    Load a step_run from database for execution.

    Args:
        params: Dictionary containing:
            - workflow_run_id: UUID of workflow run
            - step_id: ID of step to load

    Returns:
        Dictionary containing step data:
            - step_id: Step ID
            - step_name: Step name
            - step_type: Step type
            - agent_type: Agent type
            - inputs: Step inputs
            - metadata: Step metadata
            - context: Full step context
    """
    from core_platform.repositories.workflow.step_run import StepRunRepository

    logger.info(
        f"load_step_for_execution - Loading step",
        extra={
            "workflow_run_id": params.get("workflow_run_id"),
            "step_id": params.get("step_id")
        }
    )

    async for session in get_async_session():
        try:
            workflow_run_id = UUID(params["workflow_run_id"])
            step_id = params["step_id"]

            # Load step_run
            step_run_repo = StepRunRepository(session)
            step_run = await step_run_repo.get_by_id(UUID(step_id))

            if not step_run:
                raise ValueError(f"Step run not found: {step_id}")

            # Extract step data from context (flattened structure)
            context = step_run.context or {}

            return {
                "step_id": step_run.step_definition_id,
                "step_name": step_run.step_name,
                "step_type": step_run.step_type,
                "agent_type": context.get("agent_type", "approval_agent"),
                "inputs": context.get("inputs", {}),
                "metadata": context.get("metadata", {}),
                "context": context
            }

        except Exception as e:
            logger.error(
                f"load_step_for_execution - Failed: {e}",
                exc_info=True,
                extra={
                    "workflow_run_id": params.get("workflow_run_id"),
                    "step_id": params.get("step_id")
                }
            )
            raise

    raise Exception("Unexpected code path in load_step_for_execution")
