"""
Helpers for approval outcome notifications (decision + timeout).

Used from persistence paths (e.g. update_step_status_activity) and thin Temporal
activity wrappers so notifications stay DB-backed and aligned with committed
workflow state. Sends submitter-centric copy to the initiator and neutral FYI
copy to users involved in prior approval steps (chain n-1).
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence, Tuple
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.workflow import ApprovalRequest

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


def _user_uuids_from_assigned_to(assigned_to: Optional[Sequence[str]]) -> List[UUID]:
    out: List[UUID] = []
    if not assigned_to:
        return out
    for raw in assigned_to:
        try:
            out.append(UUID(str(raw).strip()))
        except (ValueError, TypeError):
            logger.debug(
                f"[approval_notify.stakeholders] skip assigned_to entry (not a user UUID): {raw!r}",
            )
    return out


def _user_ids_from_prior_approval_rows(prior_rows: Sequence[ApprovalRequest]) -> List[UUID]:
    seen: set[UUID] = set()
    ordered: List[UUID] = []
    for ar in prior_rows:
        if ar.decided_by and ar.decided_by not in seen:
            seen.add(ar.decided_by)
            ordered.append(ar.decided_by)
        for uid in _user_uuids_from_assigned_to(ar.assigned_to):
            if uid not in seen:
                seen.add(uid)
                ordered.append(uid)
    return ordered


async def collect_prior_stakeholder_user_ids(
    session: AsyncSession,
    workflow_run_id: UUID,
    current_step_id: str,
    *,
    exclude_user_id: Optional[UUID] = None,
) -> List[UUID]:
    """
    User IDs involved in approval steps before the current step (sequence n-1).

    Uses approval_requests ordered by sequence_number. If no row matches
    current_step_id, returns an empty list and logs a warning.
    """
    from core_platform.repositories.workflow import ApprovalRequestRepository

    ar_repo = ApprovalRequestRepository(session)
    chain = await ar_repo.get_approval_chain(workflow_run_id)
    current_ar: Optional[ApprovalRequest] = None
    for ar in chain:
        if ar.step_id == current_step_id:
            current_ar = ar
            break
    if not current_ar:
        logger.warning(
            f"[approval_notify.stakeholders] no_approval_request_for_step "
            f"workflow_run_id={workflow_run_id} step_id={current_step_id} chain_len={len(chain)}",
            extra=_nx(workflow_run_id, step_id=current_step_id, phase="stakeholders_skip"),
        )
        return []

    prior = [ar for ar in chain if ar.sequence_number < current_ar.sequence_number]
    ids = _user_ids_from_prior_approval_rows(prior)
    if exclude_user_id:
        ids = [u for u in ids if u != exclude_user_id]
    return ids


async def collect_n1_n2_rejection_recipients(
    session: AsyncSession,
    workflow_run_id: UUID,
    current_step_id: str,
    *,
    exclude_user_id: Optional[UUID] = None,
) -> List[UUID]:
    """
    User IDs from the N-1 and N-2 approval chain steps for rejection notifications.

    Reads assigned_to + decided_by from the 2 ApprovalRequest rows with the
    highest sequence_number below the rejected step — scoped to only the 2
    immediately preceding steps instead of collecting all prior steps. Returns
    at most 2 steps worth of approvers, deduped and excluding exclude_user_id.
    """
    from core_platform.repositories.workflow import ApprovalRequestRepository

    ar_repo = ApprovalRequestRepository(session)
    chain = await ar_repo.get_approval_chain(workflow_run_id)
    current_ar: Optional[ApprovalRequest] = None
    for ar in chain:
        if ar.step_id == current_step_id:
            current_ar = ar
            break
    if not current_ar:
        logger.warning(
            f"[approval_notify.n1_n2] no_approval_request_for_step "
            f"workflow_run_id={workflow_run_id} step_id={current_step_id} chain_len={len(chain)}",
            extra=_nx(workflow_run_id, step_id=current_step_id, phase="n1_n2_skip"),
        )
        return []

    prior = sorted(
        [ar for ar in chain if ar.sequence_number < current_ar.sequence_number],
        key=lambda ar: ar.sequence_number,
        reverse=True,
    )
    n1_n2_rows = prior[:2]
    ids = _user_ids_from_prior_approval_rows(n1_n2_rows)
    if exclude_user_id:
        ids = [u for u in ids if u != exclude_user_id]
    return ids


def build_stakeholder_decision_subject_and_message(
    decision: str,
    proposal_label: str,
    step_id: str,
    decided_by: str,
    comment: str,
) -> Tuple[str, str]:
    """Neutral FYI copy for prior-step stakeholders (not submitter-centric)."""
    comment_line = comment or "N/A"
    if decision == "approved":
        subject = f"Update: {proposal_label} approved"
        message = (
            f'Proposal "{proposal_label}" was APPROVED at workflow step "{step_id}".\n\n'
            f"Approver reference: {decided_by}\n"
            f"Comment: {comment_line}\n"
        )
    elif decision == "rejected":
        subject = f"Update: {proposal_label} rejected"
        message = (
            f'Proposal "{proposal_label}" was REJECTED at workflow step "{step_id}".\n\n'
            f"Approver reference: {decided_by}\n"
            f"Reason: {comment_line}\n"
        )
    elif decision == "hold":
        subject = f"Update: {proposal_label} on hold"
        message = (
            f'Proposal "{proposal_label}" was placed ON HOLD at workflow step "{step_id}".\n\n'
            f"Approver reference: {decided_by}\n"
            f"Note: {comment_line}\n"
        )
    elif decision == "release":
        subject = f"Update: {proposal_label} released from hold"
        message = (
            f'Proposal "{proposal_label}" was RELEASED from hold at workflow step "{step_id}".\n\n'
            f"Approver reference: {decided_by}\n"
            f"Note: {comment_line}\n"
        )
    else:
        subject = f"Update: {proposal_label} ({decision})"
        message = (
            f'Proposal "{proposal_label}" status was updated ({decision}) at step "{step_id}".\n\n'
            f"Reference: {decided_by}\n"
            f"Comment: {comment_line}\n"
        )
    return subject, message


def build_stakeholder_timeout_subject_and_message(
    proposal_label: str,
    entity_type: str,
    step_id: str,
) -> Tuple[str, str]:
    """Neutral FYI when a step times out (stakeholders)."""
    subject = f"Update: approval timed out — {proposal_label}"
    message = (
        f'Approval for "{proposal_label}" ({entity_type}) timed out at workflow step "{step_id}".\n\n'
        "No decision was made within the allowed timeframe.\n"
    )
    return subject, message


def build_stakeholder_release_subject_and_message(proposal_label: str) -> Tuple[str, str]:
    """Neutral FYI when a proposal is released from hold (stakeholders)."""
    subject = f"Update: {proposal_label} released from hold"
    message = (
        f'Proposal "{proposal_label}" was released from hold and returned to pending approval.\n\n'
        "Approvers may continue processing the proposal.\n"
    )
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

        if decision == "rejected":
            stakeholder_ids = await collect_n1_n2_rejection_recipients(
                session,
                workflow_run_id,
                step_id,
                exclude_user_id=recipient_id,
            )
        else:
            stakeholder_ids = await collect_prior_stakeholder_user_ids(
                session,
                workflow_run_id,
                step_id,
                exclude_user_id=recipient_id,
            )
        stakeholder_result: Optional[Dict[str, Any]] = None
        if stakeholder_ids:
            sh_subject, sh_message = build_stakeholder_decision_subject_and_message(
                decision=decision,
                proposal_label=proposal_label,
                step_id=step_id,
                decided_by=decided_by,
                comment=comment,
            )
            sh_ctx = {**extra_ctx, "step_id": step_id, "audience": "prior_stakeholder"}
            sh_preview = sh_subject[:120] + ("…" if len(sh_subject) > 120 else "")
            logger.info(
                f"[approval_notify.decision] DISPATCH_CALL stakeholder_batch notification_type={ntype.value} "
                f"recipient_count={len(stakeholder_ids)} subject={sh_preview!r}",
                extra=_nx(
                    workflow_run_id,
                    step_id=step_id,
                    notification_type=ntype.value,
                    batch="stakeholder",
                    recipient_count=len(stakeholder_ids),
                ),
            )
            stakeholder_result = await send_notification(
                session=session,
                notification_type=ntype,
                recipients=stakeholder_ids,
                context=sh_ctx,
                subject_override=sh_subject,
                message_override=sh_message,
            )
            if stakeholder_result.get("success"):
                logger.info(
                    f"[approval_notify.decision] END_SENT stakeholder decision={decision} "
                    f"recipient_count={len(stakeholder_ids)}",
                    extra=_nx(
                        workflow_run_id,
                        step_id=step_id,
                        decision=decision,
                        batch="stakeholder",
                        recipient_count=len(stakeholder_ids),
                    ),
                )
            else:
                logger.warning(
                    f"[approval_notify.decision] END_NOT_SENT stakeholder decision={decision} "
                    f"recipient_count={len(stakeholder_ids)}",
                    extra=_nx(
                        workflow_run_id,
                        step_id=step_id,
                        decision=decision,
                        batch="stakeholder",
                        recipient_count=len(stakeholder_ids),
                    ),
                )
        else:
            logger.info(
                f"[approval_notify.decision] skip_stakeholder_batch decision={decision} recipient_count=0",
                extra=_nx(
                    workflow_run_id,
                    step_id=step_id,
                    decision=decision,
                    batch="stakeholder",
                    recipient_count=0,
                ),
            )

        return {
            "success": result.get("success", False),
            "dispatch": result,
            "stakeholder_dispatch": stakeholder_result,
            "submitter_recipient_count": 1,
            "stakeholder_recipient_count": len(stakeholder_ids),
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

        proposal_label = (
            nctx.get("proposal_title")
            or nctx.get("proposal_no")
            or nctx.get("proposal_id")
            or str(workflow_run.entity_id)
        )
        et = workflow_run.entity_type or "item"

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

        stakeholder_ids = await collect_prior_stakeholder_user_ids(
            session,
            workflow_run_id,
            step_id,
            exclude_user_id=recipient_id,
        )
        stakeholder_result: Optional[Dict[str, Any]] = None
        if stakeholder_ids:
            sh_subject, sh_message = build_stakeholder_timeout_subject_and_message(
                proposal_label=proposal_label,
                entity_type=et,
                step_id=step_id,
            )
            sh_ctx = {**extra_ctx, "audience": "prior_stakeholder"}
            sh_preview = sh_subject[:120] + ("…" if len(sh_subject) > 120 else "")
            logger.info(
                f"[approval_notify.timeout] DISPATCH_CALL stakeholder_batch "
                f"notification_type={NotificationType.PROPOSAL_STATUS_CHANGED.value} "
                f"recipient_count={len(stakeholder_ids)} subject={sh_preview!r}",
                extra=_nx(
                    workflow_run_id,
                    step_id=step_id,
                    batch="stakeholder",
                    recipient_count=len(stakeholder_ids),
                ),
            )
            stakeholder_result = await send_notification(
                session=session,
                notification_type=NotificationType.PROPOSAL_STATUS_CHANGED,
                recipients=stakeholder_ids,
                context=sh_ctx,
                subject_override=sh_subject,
                message_override=sh_message,
            )
            if stakeholder_result.get("success"):
                logger.info(
                    f"[approval_notify.timeout] END_SENT stakeholder recipient_count={len(stakeholder_ids)}",
                    extra=_nx(
                        workflow_run_id,
                        step_id=step_id,
                        batch="stakeholder",
                        recipient_count=len(stakeholder_ids),
                    ),
                )
            else:
                logger.warning(
                    f"[approval_notify.timeout] END_NOT_SENT stakeholder recipient_count={len(stakeholder_ids)}",
                    extra=_nx(
                        workflow_run_id,
                        step_id=step_id,
                        batch="stakeholder",
                        recipient_count=len(stakeholder_ids),
                    ),
                )
        else:
            logger.info(
                "[approval_notify.timeout] skip_stakeholder_batch recipient_count=0",
                extra=_nx(
                    workflow_run_id,
                    step_id=step_id,
                    batch="stakeholder",
                    recipient_count=0,
                ),
            )

        return {
            "success": result.get("success", False),
            "dispatch": result,
            "stakeholder_dispatch": stakeholder_result,
            "submitter_recipient_count": 1,
            "stakeholder_recipient_count": len(stakeholder_ids),
        }
    except Exception as e:
        logger.error(
            f"[approval_notify.timeout] EXCEPTION error={e}",
            extra=_nx(workflow_run_id, step_id=step_id),
            exc_info=True,
        )
        return {"success": False, "error": str(e)}
