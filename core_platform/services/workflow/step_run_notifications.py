"""
Single entry point for emails after a StepRun status is committed.

Temporal only persists ``status`` and optional ``result`` (facts). This module
decides approver vs submitter notifications from that state + DB rows.

Uses ``get_logger`` so messages match engine/API structured logging (request_id, etc.).
"""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.workflow.approval_outcome_notification import (
    dispatch_approval_decision_submitter_notification,
)
from core_platform.services.workflow.approval_pending_notification import (
    dispatch_approvers_awaiting_notification,
)
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


def _extra(wf: UUID, step_id: str, **more: Any) -> Dict[str, Any]:
    base: Dict[str, Any] = {
        "component": "workflow_notify",
        "workflow_run_id": str(wf),
        "step_id": step_id,
    }
    base.update(more)
    return base


def _temporal_suffix(log_extra: Optional[Dict[str, str]]) -> str:
    if not log_extra:
        return ""
    wf = log_extra.get("temporal_workflow_id") or ""
    run = log_extra.get("temporal_run_id") or ""
    if not wf and not run:
        return ""
    return f" temporal_workflow_id={wf} temporal_run_id={run}"


def _submitter_decision_from_result(
    status: str, result: Optional[Dict[str, Any]]
) -> Optional[Tuple[str, str, str]]:
    """
    Map StepRun status + result blob to (decision, decided_by, comment).

    Workflow must persist ``decided_by`` (and comment fields) in ``result`` for
    hold / approved / rejected. Missing decided_by => no submitter email.
    """
    r = result or {}
    decided_by = r.get("decided_by")
    if not decided_by:
        return None
    db = str(decided_by).strip()
    if not db:
        return None

    if status == "on_hold":
        comment = str(r.get("comment") or r.get("hold_reason") or "")
        return ("hold", db, comment)
    if status == "approved":
        return ("approved", db, str(r.get("comment") or ""))
    if status == "rejected":
        comment = str(r.get("comment") or r.get("rejection_reason") or "")
        return ("rejected", db, comment)
    return None


async def dispatch_notifications_for_step_transition(
    session: AsyncSession,
    *,
    workflow_run_id: UUID,
    step_id: str,
    new_status: str,
    step_result: Optional[Dict[str, Any]],
    log_extra: Optional[Dict[str, str]] = None,
) -> None:
    """
    Run all notifications implied by this step transition (best-effort, non-fatal errors logged).
    """
    ts = _temporal_suffix(log_extra)
    triplet = _submitter_decision_from_result(new_status, step_result)
    submitter_kind = triplet[0] if triplet else None

    logger.info(
        f"[step_notify] coordinator_start status={new_status} approver_branch={new_status == 'waiting'} "
        f"submitter_branch={submitter_kind or 'none'}{ts}",
        extra=_extra(
            workflow_run_id,
            step_id,
            new_status=new_status,
        ),
    )

    if new_status == "waiting":
        try:
            out = await dispatch_approvers_awaiting_notification(
                session,
                workflow_run_id=workflow_run_id,
                step_id=step_id,
                log_extra=log_extra,
            )
            logger.info(
                f"[step_notify] approver_branch_done success={out.get('success')}{ts}",
                extra=_extra(workflow_run_id, step_id, branch="approver_pending"),
            )
        except Exception as e:
            logger.warning(
                f"[step_notify] approver_branch_error error={e}{ts}",
                extra=_extra(workflow_run_id, step_id, branch="approver_pending"),
                exc_info=True,
            )

    if triplet:
        decision, decided_by, comment = triplet
        try:
            out = await dispatch_approval_decision_submitter_notification(
                session,
                workflow_run_id=workflow_run_id,
                step_id=step_id,
                decision=decision,
                decided_by=decided_by,
                comment=comment,
                log_extra=log_extra,
            )
            logger.info(
                f"[step_notify] submitter_branch_done decision={decision} success={out.get('success')}{ts}",
                extra=_extra(
                    workflow_run_id,
                    step_id,
                    branch="submitter_decision",
                    decision=decision,
                ),
            )
        except Exception as e:
            logger.warning(
                f"[step_notify] submitter_branch_error decision={decision} error={e}{ts}",
                extra=_extra(
                    workflow_run_id,
                    step_id,
                    branch="submitter_decision",
                    decision=decision,
                ),
                exc_info=True,
            )
    elif new_status in ("on_hold", "approved", "rejected"):
        logger.debug(
            f"[step_notify] skip_submitter_no_decided_by status={new_status}",
            extra=_extra(workflow_run_id, step_id),
        )

    logger.info(
        f"[step_notify] coordinator_done status={new_status}{ts}",
        extra=_extra(workflow_run_id, step_id),
    )
