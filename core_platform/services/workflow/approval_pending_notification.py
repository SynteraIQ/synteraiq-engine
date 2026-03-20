"""
Notify approvers when a workflow step is awaiting their decision.

Invoked from ``step_run_notifications.dispatch_notifications_for_step_transition``
when ``StepRun`` status becomes ``waiting``, after ``ApprovalRequest`` exists.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.core.notification_types import NotificationType
from core_platform.repositories.workflow import ApprovalRequestRepository, WorkflowRunRepository
from core_platform.services.notification_dispatcher import send_notification
from core_platform.services.workflow.approval_outcome_notification import (
    resolve_submitter_and_notification_context,
)
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


def _nx(wf: UUID, step_id: str, **more: Any) -> Dict[str, Any]:
    d: Dict[str, Any] = {
        "component": "workflow_notification",
        "workflow_run_id": str(wf),
        "step_id": step_id,
    }
    d.update(more)
    return d


def _workflow_action_url(entity_type: Optional[str], workflow_run_id: str, step_id: str) -> str:
    try:
        from core_platform.services.workflow.entity_config_registry import get_entity_config_registry

        registry = get_entity_config_registry()
        config = registry.get_config(entity_type or "")
        return config.get_workflow_url(workflow_run_id, step_id)
    except Exception:
        return f"/workflow/?workflow_run_id={workflow_run_id}&step_id={step_id}"


def _parse_recipient_uuids(
    assigned_to: Optional[List[str]],
    *,
    workflow_run_id: Optional[UUID] = None,
    step_id: str = "",
) -> List[UUID]:
    out: List[UUID] = []
    if not assigned_to:
        return out
    for raw in assigned_to:
        try:
            out.append(UUID(str(raw).strip()))
        except (ValueError, TypeError):
            extra: Dict[str, Any] = {"assigned_to_raw": repr(raw)}
            if workflow_run_id is not None:
                extra.update(_nx(workflow_run_id, step_id))
            logger.warning(
                f"[approval_pending.notify] skip assigned_to entry (not a user UUID): {raw!r}",
                extra=extra,
            )
    return out


async def dispatch_approvers_awaiting_notification(
    session: AsyncSession,
    *,
    workflow_run_id: UUID,
    step_id: str,
    log_extra: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """
    Email/in-app (per dispatcher defaults) to approvers for a pending ApprovalRequest.

    Uses NotificationType.APPROVAL_ASSIGNED with proposal context when available.
    """
    suffix = ""
    if log_extra:
        suffix = (
            f" temporal_workflow_id={log_extra.get('temporal_workflow_id', 'n/a')} "
            f"temporal_run_id={log_extra.get('temporal_run_id', 'n/a')}"
        )

    logger.info(
        f"[approval_pending.notify] START{suffix}",
        extra=_nx(workflow_run_id, step_id, phase="start"),
    )

    try:
        run_repo = WorkflowRunRepository(session)
        workflow_run = await run_repo.get_by_id(workflow_run_id)
        if not workflow_run:
            logger.error(
                "[approval_pending.notify] ABORT workflow_run_not_found",
                extra=_nx(workflow_run_id, step_id, phase="abort"),
                exc_info=False,
            )
            return {"success": False, "error": "workflow_run_not_found"}

        ar_repo = ApprovalRequestRepository(session)
        ar = await ar_repo.get_by_workflow_run_and_step(workflow_run_id, step_id)
        if not ar:
            logger.warning(
                "[approval_pending.notify] SKIP no_approval_request",
                extra=_nx(workflow_run_id, step_id, phase="skip"),
            )
            return {"success": False, "error": "no_approval_request"}

        if ar.status != "pending":
            logger.info(
                f"[approval_pending.notify] SKIP approval_request_not_pending status={ar.status} id={ar.id}",
                extra=_nx(workflow_run_id, step_id, approval_request_id=str(ar.id)),
            )
            return {"success": True, "skipped": True, "reason": "not_pending"}

        recipient_ids = _parse_recipient_uuids(
            ar.assigned_to, workflow_run_id=workflow_run_id, step_id=step_id
        )
        if not recipient_ids:
            logger.warning(
                f"[approval_pending.notify] ABORT no_recipient_uuids assigned_to={ar.assigned_to!r}",
                extra=_nx(workflow_run_id, step_id, phase="abort"),
            )
            return {"success": False, "error": "no_recipient_uuids"}

        _, nctx = await resolve_submitter_and_notification_context(session, workflow_run)
        proposal_label = (
            nctx.get("proposal_title")
            or nctx.get("proposal_no")
            or nctx.get("proposal_id")
            or str(workflow_run.entity_id)
        )

        subject = f"Approval required: {proposal_label}"
        custom = (ar.description or "").strip()
        message = f"""You have a pending approval request.

Proposal: {proposal_label}
Step: {step_id}

{custom if custom else "Please review and approve or reject in CapEx."}

Workflow run: {workflow_run_id}
"""

        extra_ctx = {
            **nctx,
            "step_id": step_id,
            "approval_request_id": str(ar.id),
            "workflow_run_id": str(workflow_run_id),
            "proposal_title": proposal_label,
            "action_url": _workflow_action_url(
                workflow_run.entity_type, str(workflow_run_id), step_id
            ),
            "approval_required": True,
        }

        logger.info(
            f"[approval_pending.notify] DISPATCH type={NotificationType.APPROVAL_ASSIGNED.value} "
            f"recipients={len(recipient_ids)} subject={subject[:120]!r}",
            extra=_nx(workflow_run_id, step_id, phase="dispatch"),
        )

        result = await send_notification(
            session=session,
            notification_type=NotificationType.APPROVAL_ASSIGNED,
            recipients=recipient_ids,
            context=extra_ctx,
            subject_override=subject,
            message_override=message,
        )
        ok = bool(result.get("success"))
        if ok:
            logger.info(
                f"[approval_pending.notify] END_SENT recipients={len(recipient_ids)}",
                extra=_nx(workflow_run_id, step_id, phase="end_sent"),
            )
        else:
            logger.warning(
                "[approval_pending.notify] END_NOT_SENT",
                extra=_nx(workflow_run_id, step_id, phase="end_not_sent"),
            )
        return {"success": ok, "dispatch": result}
    except Exception as e:
        logger.error(
            f"[approval_pending.notify] EXCEPTION error={e}",
            extra=_nx(workflow_run_id, step_id, phase="exception"),
            exc_info=True,
        )
        return {"success": False, "error": str(e)}
