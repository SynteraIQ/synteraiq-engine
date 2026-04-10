"""
Notify approvers when a workflow step is awaiting their decision.

Invoked from ``step_run_notifications.dispatch_notifications_for_step_transition``
when ``StepRun`` status becomes ``waiting``, after ``ApprovalRequest`` exists.

Recipients are derived from ``approval_requests.assigned_to`` (same lineage as the
workflow step’s resolved assignees). Inbox/list visibility for proposals still uses
``resolve_department_access`` on read APIs — do not conflate the two.
"""

from __future__ import annotations

import asyncio
from typing import Any, Dict, List, Optional, Set
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.core.notification_types import NotificationType
from core_platform.repositories.core.role import RoleRepository
from core_platform.repositories.core.user import UserRepository
from core_platform.repositories.workflow import ApprovalRequestRepository, WorkflowRunRepository
from core_platform.services.core.user_role_service import UserRoleService
from core_platform.services.notification_dispatcher import NotificationDispatcher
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


async def _resolve_approval_recipient_user_ids(
    session: AsyncSession,
    workflow_run: Any,
    assigned_to: Optional[List[str]],
    *,
    workflow_run_id: UUID,
    step_id: str,
) -> List[UUID]:
    """
    Map ``approval_requests.assigned_to`` to user UUIDs for email/in-app dispatch.

    Handles the same patterns as ApprovalAgent (``role:`` / ``user:`` prefixes),
    plain user UUIDs, and plain UUIDs that refer to a role when no user exists.
    """
    out: List[UUID] = []
    seen: Set[UUID] = set()
    account_id = getattr(workflow_run, "account_id", None)

    if not assigned_to:
        return out

    user_repo = UserRepository(session)
    role_repo = RoleRepository(session)
    urs = UserRoleService(session)

    async def _add_uid(uid: UUID) -> None:
        if uid in seen:
            return
        seen.add(uid)
        out.append(uid)

    async def _expand_role(role_id: UUID) -> None:
        if not account_id:
            logger.warning(
                f"[approval_pending.notify] cannot_expand_role_no_account role_id={role_id}",
                extra=_nx(workflow_run_id, step_id),
            )
            return
        res = await urs.get_role_users(
            role_id=role_id,
            account_id=UUID(str(account_id)),
            workspace_id=None,
            page=1,
            page_size=1000,
        )
        if not res.success or not res.data:
            logger.warning(
                f"[approval_pending.notify] get_role_users_failed role_id={role_id} msg={getattr(res, 'message', '')}",
                extra=_nx(workflow_run_id, step_id),
            )
            return
        for u in res.data.get("users") or []:
            raw_uid = u.get("user_id") or u.get("id")
            if not raw_uid:
                continue
            try:
                await _add_uid(UUID(str(raw_uid).strip()))
            except (ValueError, TypeError):
                continue

    for raw in assigned_to:
        s = str(raw).strip()
        if not s:
            continue
        if ":" in s:
            prefix, rest = s.split(":", 1)
            prefix = prefix.strip().lower()
            rest = rest.strip()
            try:
                rid = UUID(rest)
            except (ValueError, TypeError):
                logger.warning(
                    f"[approval_pending.notify] skip assigned_to bad_uuid_in_prefix entry={raw!r}",
                    extra=_nx(workflow_run_id, step_id),
                )
                continue
            if prefix == "user":
                u = await user_repo.get_by_id(rid)
                if u:
                    await _add_uid(rid)
                else:
                    logger.warning(
                        f"[approval_pending.notify] user prefix but no user row id={rid}",
                        extra=_nx(workflow_run_id, step_id),
                    )
            elif prefix == "role":
                await _expand_role(rid)
            else:
                logger.warning(
                    f"[approval_pending.notify] unknown_prefix prefix={prefix!r} entry={raw!r}",
                    extra=_nx(workflow_run_id, step_id),
                )
            continue

        try:
            uid = UUID(s)
        except (ValueError, TypeError):
            logger.warning(
                f"[approval_pending.notify] skip assigned_to not_uuid entry={raw!r}",
                extra=_nx(workflow_run_id, step_id),
            )
            continue

        u = await user_repo.get_by_id(uid)
        if u:
            await _add_uid(uid)
            continue

        role = await role_repo.get_by_id(uid)
        if role:
            await _expand_role(uid)
            continue

        logger.warning(
            f"[approval_pending.notify] assigned_to id neither user nor role id={uid}",
            extra=_nx(workflow_run_id, step_id),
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
        ar = None
        for attempt in range(1, 4):
            ar = await ar_repo.get_by_workflow_run_and_step(workflow_run_id, step_id)
            if ar is not None:
                break
            if attempt < 3:
                logger.info(
                    f"[approval_pending.notify] retry_get_approval_request attempt={attempt}",
                    extra=_nx(workflow_run_id, step_id, phase="retry_ar"),
                )
                await asyncio.sleep(0.08 * attempt)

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

        recipient_ids = await _resolve_approval_recipient_user_ids(
            session,
            workflow_run,
            ar.assigned_to,
            workflow_run_id=workflow_run_id,
            step_id=step_id,
        )
        if not recipient_ids:
            logger.warning(
                f"[approval_pending.notify] ABORT no_recipient_users assigned_to={ar.assigned_to!r}",
                extra=_nx(workflow_run_id, step_id, phase="abort"),
            )
            return {"success": False, "error": "no_recipient_users"}

        submitter_id, nctx = await resolve_submitter_and_notification_context(
            session, workflow_run
        )
        logger.info(
            "[approval_pending.notify] submitter_for_cc submitter_id=%s workflow_run_id=%s",
            submitter_id,
            workflow_run_id,
            extra=_nx(workflow_run_id, step_id, phase="submitter_cc"),
        )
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

        dispatcher = NotificationDispatcher(session)
        result = await dispatcher.dispatch_approval_assigned_with_submitter_cc(
            to_user_ids=recipient_ids,
            submitter_user_id=submitter_id,
            context=extra_ctx,
            subject=subject,
            message=message,
            notification_type=NotificationType.APPROVAL_ASSIGNED,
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
