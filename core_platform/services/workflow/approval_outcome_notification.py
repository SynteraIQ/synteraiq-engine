"""
Helpers for approval outcome notifications (decision + timeout).

Used from persistence paths (e.g. update_step_status_activity) and thin Temporal
activity wrappers so notifications stay DB-backed and aligned with committed
workflow state. Notifies the initiator (submitter) only — no prior-step FYI.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Optional, Tuple
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.core.notification_types import NotificationType
from core_platform.entities.workflow import WorkflowRun
from core_platform.repositories.finance.capex.proposal.capex_proposal import (
    CapExProposalRepository,
)
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


def _nx(workflow_run_id: Any, **more: Any) -> Dict[str, Any]:
    d: Dict[str, Any] = {
        "component": "workflow_notification",
        "workflow_run_id": str(workflow_run_id),
    }
    d.update(more)
    return d


def _normalized_entity_type_key(entity_type: Optional[str]) -> str:
    """Normalize entity_type for comparisons (CapExProposal, capex_proposal, etc.)."""
    return re.sub(r"[_\s-]+", "", (entity_type or "").lower())


def notification_type_for_decision(decision: str) -> NotificationType:
    """Map workflow approval decision string to a NotificationType."""
    mapping = {
        "approved": NotificationType.PROPOSAL_APPROVED,
        "rejected": NotificationType.PROPOSAL_REJECTED,
        "hold": NotificationType.PROPOSAL_HELD,
        "release": NotificationType.PROPOSAL_RELEASED,
    }
    return mapping.get(decision.lower(), NotificationType.PROPOSAL_STATUS_CHANGED)


def build_decision_subject_and_message(
    decision: str,
    proposal_label: str,
    entity_type: str,
    entity_id: Optional[str],
    decided_by: str,
    comment: str,
) -> Tuple[str, str]:
    """Subject and body for approval decision emails (parity with legacy ApprovalAgent)."""
    if decision == "approved":
        subject = f"Approved: {proposal_label}"
        message = f"""Your proposal "{proposal_label}" has been APPROVED.

Approver reference: {decided_by}
Comment: {comment or "No comment provided"}

You can now proceed with the next steps."""
    elif decision == "rejected":
        subject = f"Rejected: {proposal_label}"
        message = f"""Your proposal "{proposal_label}" has been REJECTED.

Approver reference: {decided_by}
Reason: {comment or "No reason provided"}

Please review and make necessary changes before resubmitting."""
    elif decision == "hold":
        subject = f"On hold: {proposal_label}"
        message = f"""Your proposal "{proposal_label}" has been put ON HOLD by an approver.

Approver reference: {decided_by}
Note: {comment or "No additional note"}

The proposal will resume when the approver releases it from hold."""
    elif decision == "release":
        subject = f"Released from hold: {proposal_label}"
        message = f"""Your proposal "{proposal_label}" has been RELEASED from hold and is back in the approval queue.

Approver reference: {decided_by}
Note: {comment or "No additional note"}

Approvers may continue processing your proposal."""
    else:
        subject = f"Update: {entity_type} {entity_id or ''}"
        message = f"""Your {entity_type} status was updated ({decision}).

Reference: {decided_by}
Comment: {comment or "N/A"}"""
    return subject, message


def build_timeout_subject_and_message(entity_type: str, entity_id: Optional[str]) -> Tuple[str, str]:
    """Subject and body when an approval step times out."""
    subject = f"Approval timed out: {entity_type} {entity_id or ''}".strip()
    message = f"""Your {entity_type} approval request has TIMED OUT.

No decision was made within the allowed timeframe.

Please contact the approvers or resubmit your request."""
    return subject, message


async def resolve_submitter_and_notification_context(
    session: AsyncSession,
    workflow_run: WorkflowRun,
) -> Tuple[Optional[UUID], Dict[str, Any]]:
    """
    Resolve the submitter user id and dispatcher context from DB.

    For CapEx proposals, uses submitted_by / created_by. Falls back to workflow run started_by.
    """
    base: Dict[str, Any] = {
        "proposal_title": "",
        "proposal_id": str(workflow_run.entity_id),
        "proposal_no": "",
        "amount_display": "",
        "department": "",
        "workflow_run_id": str(workflow_run.id),
        "entity_type": workflow_run.entity_type,
        "entity_id": str(workflow_run.entity_id),
    }

    wr_id = str(workflow_run.id)
    et_key = _normalized_entity_type_key(workflow_run.entity_type)
    # capex_proposal, CapExProposal, or legacy "proposal" for CapEx workflow runs
    if et_key in ("capexproposal", "proposal"):
        repo = CapExProposalRepository(session)
        proposal = await repo.get_by_id(workflow_run.entity_id)
        if proposal:
            sub_field = "submitted_by" if proposal.submitted_by else (
                "created_by" if proposal.created_by else None
            )
            recipient = proposal.submitted_by or proposal.created_by
            label = proposal.name or proposal.proposal_no or str(proposal.id)
            base["proposal_title"] = label
            base["proposal_no"] = proposal.proposal_no or ""
            if proposal.amount is not None:
                cur = proposal.currency or "INR"
                base["amount_display"] = f"{float(proposal.amount):,.0f} {cur}"
            if recipient:
                logger.info(
                    f"[approval_notify.resolve] path=capex_proposal entity_type={workflow_run.entity_type} "
                    f"entity_id={workflow_run.entity_id} proposal_no={proposal.proposal_no or '-'} "
                    f"recipient_user_id={recipient} recipient_field={sub_field or 'none'}",
                    extra=_nx(
                        wr_id,
                        path="capex_proposal",
                        entity_type=workflow_run.entity_type,
                        entity_id=str(workflow_run.entity_id),
                    ),
                )
                return recipient, base
            logger.warning(
                f"[approval_notify.resolve] path=capex_proposal proposal_id={proposal.id} "
                "submitted_by and created_by null; will try started_by",
                extra=_nx(wr_id, path="capex_proposal", proposal_id=str(proposal.id)),
            )
        else:
            logger.warning(
                f"[approval_notify.resolve] path=capex_lookup_no_row entity_type={workflow_run.entity_type} "
                f"entity_id={workflow_run.entity_id}; will try started_by",
                extra=_nx(
                    wr_id,
                    path="capex_lookup_no_row",
                    entity_type=workflow_run.entity_type,
                    entity_id=str(workflow_run.entity_id),
                ),
            )
    else:
        logger.info(
            f"[approval_notify.resolve] path=skip_capex_lookup entity_type={workflow_run.entity_type} "
            f"entity_id={workflow_run.entity_id} entity_key={et_key or '-'}; using started_by",
            extra=_nx(
                wr_id,
                path="skip_capex_lookup",
                entity_type=workflow_run.entity_type,
                entity_id=str(workflow_run.entity_id),
            ),
        )

    sb = workflow_run.started_by
    logger.info(
        f"[approval_notify.resolve] path=workflow_started_by recipient_user_id={sb}",
        extra=_nx(wr_id, path="workflow_started_by"),
    )
    return sb, base


def _approval_notify_log_suffix(log_extra: Optional[Dict[str, str]]) -> str:
    if not log_extra:
        return ""
    wf = log_extra.get("temporal_workflow_id") or "n/a"
    run = log_extra.get("temporal_run_id") or "n/a"
    return f" temporal_workflow_id={wf} temporal_run_id={run}"


async def dispatch_approval_decision_submitter_notification(
    session: AsyncSession,
    *,
    workflow_run_id: UUID,
    step_id: str,
    decision: str,
    decided_by: str,
    comment: str = "",
    log_extra: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """
    Notify workflow submitter of an approval decision; update ApprovalRequest when approved/rejected.

    Call after step state is persisted (e.g. from update_step_status_activity). Use a dedicated
    session/context if the caller has already committed step updates.
    """
    from core_platform.repositories.workflow import (
        ApprovalRequestRepository,
        WorkflowRunRepository,
    )
    from core_platform.services.notification_dispatcher import send_notification

    tid = _approval_notify_log_suffix(log_extra)
    logger.info(
        f"[approval_notify.decision] START step_id={step_id} decision={decision} decided_by={decided_by}{tid}",
        extra=_nx(workflow_run_id, step_id=step_id, phase="decision_start"),
    )

    try:
        run_repo = WorkflowRunRepository(session)
        workflow_run = await run_repo.get_by_id(workflow_run_id)
        if not workflow_run:
            logger.error(
                f"[approval_notify.decision] ABORT workflow_run_not_found{tid}",
                extra=_nx(workflow_run_id, step_id=step_id),
                exc_info=False,
            )
            return {"success": False, "error": "workflow_run_not_found"}

        recipient_id, nctx = await resolve_submitter_and_notification_context(
            session, workflow_run
        )
        if not recipient_id:
            logger.error(
                f"[approval_notify.decision] ABORT no_recipient entity_type={workflow_run.entity_type} "
                f"entity_id={workflow_run.entity_id} started_by={workflow_run.started_by}{tid}",
                extra=_nx(
                    workflow_run_id,
                    step_id=step_id,
                    entity_type=workflow_run.entity_type,
                    entity_id=str(workflow_run.entity_id),
                ),
                exc_info=False,
            )
            return {"success": False, "error": "no_recipient"}

        proposal_label = (
            nctx.get("proposal_title")
            or nctx.get("proposal_no")
            or nctx.get("proposal_id")
            or str(workflow_run.entity_id)
        )

        if decision in ("approved", "rejected"):
            try:
                decided_uuid = UUID(decided_by)
            except (ValueError, TypeError):
                decided_uuid = None
            if not decided_uuid:
                logger.warning(
                    f"[approval_notify.decision] skip_approval_request_update invalid_decided_by={decided_by!r}",
                    extra=_nx(workflow_run_id, step_id=step_id),
                )
            else:
                try:
                    approval_repo = ApprovalRequestRepository(session)
                    ar = await approval_repo.get_by_workflow_run_and_step(
                        workflow_run_id, step_id
                    )
                    if ar:
                        await approval_repo.update_decision(
                            approval_request_id=ar.id,
                            decision=decision,
                            decided_by=decided_uuid,
                            comment=comment or None,
                        )
                        logger.info(
                            f"[approval_notify.decision] approval_request_updated approval_request_id={ar.id}",
                            extra=_nx(
                                workflow_run_id,
                                step_id=step_id,
                                approval_request_id=str(ar.id),
                            ),
                        )
                    else:
                        logger.warning(
                            "[approval_notify.decision] approval_request_not_found (notification still sent)",
                            extra=_nx(workflow_run_id, step_id=step_id),
                        )
                except Exception as ar_err:
                    logger.error(
                        f"[approval_notify.decision] approval_request_update_failed: {ar_err}",
                        extra=_nx(workflow_run_id, step_id=step_id),
                        exc_info=True,
                    )

        ntype = notification_type_for_decision(decision)
        subject, message = build_decision_subject_and_message(
            decision=decision,
            proposal_label=proposal_label,
            entity_type=workflow_run.entity_type or "item",
            entity_id=nctx.get("entity_id"),
            decided_by=decided_by,
            comment=comment,
        )
        extra_ctx = {
            **nctx,
            "decision": decision,
            "decided_by": decided_by,
            "status": decision,
        }
        if comment:
            extra_ctx["comment"] = comment

        subj_preview = subject[:120] + ("…" if len(subject) > 120 else "")
        logger.info(
            f"[approval_notify.decision] DISPATCH_CALL submitter_batch notification_type={ntype.value} "
            f"recipient_count=1 recipient_user_id={recipient_id} proposal_label={proposal_label!r} "
            f"subject={subj_preview!r}",
            extra=_nx(
                workflow_run_id,
                step_id=step_id,
                notification_type=ntype.value,
                recipient_user_id=str(recipient_id),
                batch="submitter",
                recipient_count=1,
            ),
        )

        result = await send_notification(
            session=session,
            notification_type=ntype,
            recipients=[recipient_id],
            context=extra_ctx,
            subject_override=subject,
            message_override=message,
        )
        if result.get("success"):
            logger.info(
                f"[approval_notify.decision] END_SENT submitter decision={decision} recipient_user_id={recipient_id}",
                extra=_nx(
                    workflow_run_id,
                    step_id=step_id,
                    decision=decision,
                    recipient_user_id=str(recipient_id),
                    batch="submitter",
                ),
            )
        else:
            logger.warning(
                f"[approval_notify.decision] END_NOT_SENT submitter decision={decision} "
                f"recipient_user_id={recipient_id}",
                extra=_nx(
                    workflow_run_id,
                    step_id=step_id,
                    decision=decision,
                    recipient_user_id=str(recipient_id),
                    batch="submitter",
                ),
            )

        return {
            "success": result.get("success", False),
            "dispatch": result,
            "submitter_recipient_count": 1,
        }
    except Exception as e:
        logger.error(
            f"[approval_notify.decision] EXCEPTION error={e}",
            extra=_nx(workflow_run_id, step_id=step_id),
            exc_info=True,
        )
        return {"success": False, "error": str(e)}


async def dispatch_approval_timeout_submitter_notification(
    session: AsyncSession,
    *,
    workflow_run_id: UUID,
    step_id: str = "",
    log_extra: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Notify submitter when an approval step times out (DB-backed resolution)."""
    from core_platform.entities.core.notification_types import NotificationType
    from core_platform.repositories.workflow import WorkflowRunRepository
    from core_platform.services.notification_dispatcher import send_notification

    tid = _approval_notify_log_suffix(log_extra)
    logger.info(
        f"[approval_notify.timeout] START step_id={step_id}{tid}",
        extra=_nx(workflow_run_id, step_id=step_id, phase="timeout_start"),
    )

    try:
        run_repo = WorkflowRunRepository(session)
        workflow_run = await run_repo.get_by_id(workflow_run_id)
        if not workflow_run:
            logger.error(
                "[approval_notify.timeout] ABORT workflow_run_not_found",
                extra=_nx(workflow_run_id, step_id=step_id),
                exc_info=False,
            )
            return {"success": False, "error": "workflow_run_not_found"}

        recipient_id, nctx = await resolve_submitter_and_notification_context(
            session, workflow_run
        )
        if not recipient_id:
            logger.error(
                f"[approval_notify.timeout] ABORT no_recipient entity_type={workflow_run.entity_type} "
                f"entity_id={workflow_run.entity_id} started_by={workflow_run.started_by}",
                extra=_nx(
                    workflow_run_id,
                    step_id=step_id,
                    entity_type=workflow_run.entity_type,
                    entity_id=str(workflow_run.entity_id),
                ),
                exc_info=False,
            )
            return {"success": False, "error": "no_recipient"}

        subject, message = build_timeout_subject_and_message(
            entity_type=workflow_run.entity_type or "item",
            entity_id=nctx.get("entity_id"),
        )
        extra_ctx = {
            **nctx,
            "status": "timeout",
            "step_id": step_id,
        }

        subj_preview = subject[:120] + ("…" if len(subject) > 120 else "")
        logger.info(
            f"[approval_notify.timeout] DISPATCH_CALL submitter_batch "
            f"notification_type={NotificationType.PROPOSAL_STATUS_CHANGED.value} "
            f"recipient_count=1 recipient_user_id={recipient_id} subject={subj_preview!r}",
            extra=_nx(
                workflow_run_id,
                step_id=step_id,
                recipient_user_id=str(recipient_id),
                batch="submitter",
                recipient_count=1,
            ),
        )

        result = await send_notification(
            session=session,
            notification_type=NotificationType.PROPOSAL_STATUS_CHANGED,
            recipients=[recipient_id],
            context=extra_ctx,
            subject_override=subject,
            message_override=message,
        )
        if result.get("success"):
            logger.info(
                f"[approval_notify.timeout] END_SENT submitter recipient_user_id={recipient_id}",
                extra=_nx(
                    workflow_run_id,
                    step_id=step_id,
                    recipient_user_id=str(recipient_id),
                    batch="submitter",
                ),
            )
        else:
            logger.warning(
                f"[approval_notify.timeout] END_NOT_SENT submitter recipient_user_id={recipient_id}",
                extra=_nx(
                    workflow_run_id,
                    step_id=step_id,
                    recipient_user_id=str(recipient_id),
                    batch="submitter",
                ),
            )

        return {
            "success": result.get("success", False),
            "dispatch": result,
            "submitter_recipient_count": 1,
        }
    except Exception as e:
        logger.error(
            f"[approval_notify.timeout] EXCEPTION error={e}",
            extra=_nx(workflow_run_id, step_id=step_id),
            exc_info=True,
        )
        return {"success": False, "error": str(e)}
