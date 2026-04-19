"""
When a user is disabled, advance pending Temporal approval steps that still list them.

Signals the existing `approval_decision` workflow signal (CapEx / definition executor).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Set, Tuple
from uuid import UUID

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.constants import (
    RUN_STATUS_PENDING,
    RUN_STATUS_RUNNING,
    STEP_STATUS_PENDING,
    STEP_STATUS_RUNNING,
    STEP_STATUS_WAITING,
    STEP_STATUS_ON_HOLD,
    STEP_TYPE_APPROVAL,
)
from core_platform.entities.workflow import StepRun, WorkflowRun
from core_platform.services.workflow.entity_config_registry import entity_type_uses_temporal_workflow
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


def _step_context_lists_user(context: dict, user_id: UUID) -> bool:
    """True if step_run.context still assigns the user (metadata or resolved_assignees)."""
    if not context or not isinstance(context, dict):
        return False
    uid = str(user_id)
    meta = context.get("metadata") or {}
    if isinstance(meta, dict):
        at = meta.get("assigned_to")
        if isinstance(at, list) and uid in [str(x) for x in at]:
            return True
    ra = context.get("resolved_assignees")
    if isinstance(ra, list) and uid in [str(x) for x in ra]:
        return True
    return False


class UserDisableWorkflowService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def signal_pending_approvals_for_disabled_user(
        self,
        *,
        user_id: UUID,
        account_id: UUID,
        actor_user_id: UUID,
    ) -> None:
        """
        Find in-progress approval step_runs for this account whose context still
        includes ``user_id``, and send an approved decision so the workflow advances.

        Only entity types that use Temporal (e.g. CapEx proposals) are signalled.
        """
        actionable_statuses = {
            STEP_STATUS_PENDING,
            STEP_STATUS_RUNNING,
            STEP_STATUS_WAITING,
            STEP_STATUS_ON_HOLD,
        }
        stmt = (
            select(StepRun, WorkflowRun)
            .join(WorkflowRun, StepRun.workflow_run_id == WorkflowRun.id)
            .where(
                and_(
                    WorkflowRun.account_id == account_id,
                    WorkflowRun.temporal_workflow_id.isnot(None),
                    WorkflowRun.status.in_([RUN_STATUS_PENDING, RUN_STATUS_RUNNING]),
                    StepRun.step_type == STEP_TYPE_APPROVAL,
                    StepRun.status.in_(tuple(actionable_statuses)),
                )
            )
        )
        result = await self.session.execute(stmt)
        rows: List[Tuple[StepRun, WorkflowRun]] = list(result.all())

        temporal_client = None
        signalled: Set[Tuple[str, str]] = set()
        ts = datetime.now(timezone.utc).isoformat()

        for step_run, wf_run in rows:
            if not entity_type_uses_temporal_workflow(getattr(wf_run, "entity_type", "") or ""):
                continue
            ctx = step_run.context if isinstance(step_run.context, dict) else {}
            if not _step_context_lists_user(ctx, user_id):
                continue

            twid = wf_run.temporal_workflow_id
            sid = step_run.step_definition_id
            if not twid or not sid:
                continue
            key = (twid, sid)
            if key in signalled:
                continue

            if temporal_client is None:
                from flow.temporal.client import get_temporal_client

                temporal_client = await get_temporal_client()

            signal_data = {
                "step_id": sid,
                "decision": "approved",
                "user_id": str(actor_user_id),
                "comment": "Assignee deactivated — auto-advanced",
                "timestamp": ts,
            }
            try:
                handle = temporal_client.get_workflow_handle(workflow_id=twid)
                await handle.signal("approval_decision", signal_data)
                signalled.add(key)
                logger.info(
                    "Sent disable-user approval signal",
                    extra={
                        "temporal_workflow_id": twid,
                        "step_id": sid,
                        "disabled_user_id": str(user_id),
                    },
                )
            except Exception as e:
                logger.warning(
                    "Failed to signal workflow for disabled user advance: %s",
                    e,
                    extra={"temporal_workflow_id": twid, "step_id": sid},
                )


async def run_after_user_disabled_workflows(
    user_id: UUID,
    account_id: UUID,
    actor_user_id: UUID,
) -> None:
    """Entry point for FastAPI BackgroundTasks — uses a fresh DB session after commit."""
    from core_platform.db.async_session import get_async_session_context

    async with get_async_session_context() as session:
        svc = UserDisableWorkflowService(session)
        await svc.signal_pending_approvals_for_disabled_user(
            user_id=user_id,
            account_id=account_id,
            actor_user_id=actor_user_id,
        )
