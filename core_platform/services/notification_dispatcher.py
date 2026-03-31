"""
Notification Dispatcher Service

Central coordinator for sending notifications across all channels:
- Email (Azure/Outlook, SMTP, SendGrid)
- In-App (Database + Polling)
- Microsoft Teams

Respects user preferences and provides unified notification API.
"""

from __future__ import annotations
from typing import Optional, Dict, Any, List, Tuple
from uuid import UUID
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.config import settings
from core_platform.services.base_service import BaseService
from core_platform.services.email_service import EmailService
from core_platform.services.teams_service import TeamsService
from core_platform.services.notification_service import NotificationService
from core_platform.repositories.core.user_notification_preferences import UserNotificationPreferencesRepository
from core_platform.repositories.core.user import UserRepository
from core_platform.entities.core.notification_types import (
    NotificationType,
    NotificationChannel,
    NotificationCategory,
    NotificationPriority,
    NOTIFICATION_TYPE_CATEGORY,
    NOTIFICATION_TYPE_PRIORITY,
)
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


def default_notification_channels() -> List[NotificationChannel]:
    """
    Channels used when ``dispatch`` is called without an explicit ``channels`` list.

    Email only for now (in-app and Teams re-enable via settings when ready).
    """
    ch: List[NotificationChannel] = [NotificationChannel.EMAIL]
    if getattr(settings, "NOTIFICATION_IN_APP_ENABLED", False):
        ch.append(NotificationChannel.IN_APP)
    if getattr(settings, "NOTIFICATION_TEAMS_ENABLED", False):
        ch.append(NotificationChannel.TEAMS)
    return ch


# Email subject templates for each notification type
NOTIFICATION_SUBJECTS = {
    NotificationType.AOP_UPLOAD_SUCCESS: "AOP Data Upload Successful",
    NotificationType.AOP_UPLOAD_FAILURE: "AOP Data Upload Failed – Validation Errors",
    NotificationType.UNBUDGETED_PROJECT_CREATED: "Unbudgeted Project Created – Action Required",

    NotificationType.PROPOSAL_SUBMITTED: "Proposal Submitted Successfully",
    NotificationType.PROPOSAL_ASSIGNED: "New Proposal Awaiting Your Approval",
    NotificationType.PROPOSAL_REJECTED: "Proposal Status Update – Rejected",
    NotificationType.PROPOSAL_HELD: "Proposal Status Update – Held",
    NotificationType.PROPOSAL_RELEASED: "Proposal Released from Hold",
    NotificationType.PROPOSAL_APPROVED: "Proposal Approved",
    NotificationType.PROPOSAL_STATUS_CHANGED: "Proposal Status Updated",
    NotificationType.CROSS_UTIL_RAISED: "Cross Utilization Request Raised",
    NotificationType.CROSS_UTIL_ALLOCATED: "Cross Utilization Budget Allocation Request",
    NotificationType.CROSS_UTIL_DECISION: "Cross Utilization Request Decision",

    NotificationType.APPROVAL_ASSIGNED: "Approval Request Assigned",
    NotificationType.MEETING_REQUESTED: "Meeting Requested by Approver",
    NotificationType.QUESTION_POSTED: "Query Raised on Proposal",
    NotificationType.PROPOSAL_RESUBMITTED: "Proposal Resubmitted",

    NotificationType.IOWBS_SUBMITTED: "IO/WBS Request Submitted",
    NotificationType.IOWBS_GENERATED: "IO/WBS Generated for Your Proposal",

    NotificationType.ROLE_CHANGED: "Role Updated in CapEx",
}


class NotificationDispatcher(BaseService):
    """
    Central notification dispatcher.

    Coordinates sending notifications across all channels while respecting
    user preferences. Provides a unified API for all notification needs.
    """

    def __init__(self, session: AsyncSession):
        super().__init__(session=session)
        self.session = session

        # Initialize services
        self.email_service = EmailService(session=session)
        self.teams_service = TeamsService(session=session)
        self.notification_service = NotificationService(session=session)

        # Initialize repositories
        self.preferences_repo = UserNotificationPreferencesRepository(session)
        self.user_repo = UserRepository(session)

    def get_service_name(self) -> str:
        return "NotificationDispatcher"

    def _snapshot_context_for_log(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """Small non-PII subset for notification_delivery_logs rows."""
        if not context:
            return {}
        keys = (
            "proposal_id",
            "proposal_title",
            "workflow_run_id",
            "step_run_id",
            "approval_request_id",
            "session",
        )
        out: Dict[str, Any] = {}
        for k in keys:
            if k not in context or context[k] is None:
                continue
            v = context[k]
            if isinstance(v, UUID):
                out[k] = str(v)
            elif isinstance(v, str):
                out[k] = v[:500]
            else:
                out[k] = str(v)[:500]
        return out

    async def _record_delivery_log(
        self,
        *,
        recipient_id: UUID,
        notification_type: NotificationType,
        channel: str,
        status: str,
        detail_message: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Best-effort append-only audit; never raises."""
        try:
            from core_platform.entities.core.notification_delivery_log import (
                NotificationDeliveryLog,
            )

            dm = detail_message
            if dm and len(dm) > 4000:
                dm = dm[:3997] + "..."

            row = NotificationDeliveryLog(
                recipient_user_id=recipient_id,
                notification_type=notification_type.value,
                channel=channel,
                status=status,
                detail_message=dm,
                context_snapshot=self._snapshot_context_for_log(context or {}) or None,
            )
            self.session.add(row)
            await self.session.flush()
        except Exception as e:
            logger.warning("notification_delivery_log insert failed: %s", e)

    async def dispatch(
        self,
        notification_type: NotificationType,
        recipients: List[UUID],
        context: Dict[str, Any],
        channels: Optional[List[NotificationChannel]] = None,
        subject_override: Optional[str] = None,
        message_override: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Dispatch a notification to multiple recipients across enabled channels.

        Args:
            notification_type: Type of notification
            recipients: List of user IDs to notify
            context: Context data for the notification (proposal info, etc.)
            channels: Optional list of channels to use (defaults to all)
            subject_override: Optional custom subject line
            message_override: Optional custom message

        Returns:
            Dictionary with dispatch results
        """
        if not recipients:
            logger.warning(
                f"Notification dispatch skipped: no recipients (type={notification_type.value})"
            )
            return {"success": False, "message": "No recipients", "results": []}

        results = []
        all_channels = channels or default_notification_channels()

        # Get subject and build message
        subject = subject_override or NOTIFICATION_SUBJECTS.get(
            notification_type,
            "CapEx Notification"
        )
        message = message_override or self._build_message(notification_type, context)

        ch_list = [c.value for c in all_channels]
        sub_preview = subject[:200] + ("…" if len(subject) > 200 else "")
        logger.info(
            f"Notification dispatch start: type={notification_type.value} "
            f"recipients={len(recipients)} channels={ch_list} subject={sub_preview}"
        )

        # Process each recipient
        for recipient_id in recipients:
            recipient_result = await self._dispatch_to_recipient(
                recipient_id=recipient_id,
                notification_type=notification_type,
                subject=subject,
                message=message,
                context=context,
                channels=all_channels
            )
            results.append(recipient_result)

        # Summarize results
        success_count = sum(1 for r in results if r.get("success"))
        total_count = len(results)

        def _channel_summary(r: Dict[str, Any]) -> str:
            parts = []
            for name, cr in (r.get("channels") or {}).items():
                if cr.get("sent") or cr.get("success"):
                    parts.append(f"{name}=sent")
                elif cr.get("reason"):
                    parts.append(f"{name}=skip:{cr['reason']}")
                elif cr.get("error"):
                    parts.append(f"{name}=error")
                elif cr.get("message_id"):
                    parts.append(f"{name}=sent")
                else:
                    parts.append(f"{name}=no")
            return ",".join(parts) if parts else "no_channels"

        for r in results:
            logger.info(
                f"Notification recipient outcome: user={r.get('recipient_id')} "
                f"type={notification_type.value} success={r.get('success')} "
                f"{_channel_summary(r)} reason={r.get('reason') or '-'}"
            )

        logger.info(
            f"Notification dispatch end: type={notification_type.value} "
            f"ok_recipients={success_count}/{total_count}"
        )

        return {
            "success": success_count > 0,
            "message": f"Dispatched to {success_count}/{total_count} recipients",
            "results": results
        }

    async def dispatch_approval_assigned_with_submitter_cc(
        self,
        *,
        to_user_ids: List[UUID],
        submitter_user_id: Optional[UUID],
        context: Dict[str, Any],
        subject: str,
        message: str,
        notification_type: NotificationType = NotificationType.APPROVAL_ASSIGNED,
        channels: Optional[List[NotificationChannel]] = None,
    ) -> Dict[str, Any]:
        """
        Approver notification: one Mail API call with all approvers in To and submitter in Cc.

        In-app and Teams remain per approver. Respects each approver's notification preferences.
        Submitter is Cc on email only when notifications are enabled and their address is not
        already a To recipient.
        """
        if not to_user_ids:
            logger.warning(
                "dispatch_approval_assigned_with_submitter_cc: no recipients (type=%s)",
                notification_type.value,
            )
            return {"success": False, "message": "No recipients", "results": []}

        all_channels = channels or default_notification_channels()
        ch_list = [c.value for c in all_channels]
        logger.info(
            "dispatch_approval_assigned_with_submitter_cc: type=%s approvers=%s channels=%s",
            notification_type.value,
            len(to_user_ids),
            ch_list,
        )

        ordered: List[UUID] = []
        uid_to_entry: Dict[UUID, Dict[str, Any]] = {}
        for uid in to_user_ids:
            ordered.append(uid)
            uid_to_entry[uid] = {
                "recipient_id": str(uid),
                "success": False,
                "channels": {},
            }

        batch_pairs: List[Tuple[UUID, str]] = []
        first_approver_display: Optional[str] = None

        for uid in ordered:
            entry = uid_to_entry[uid]
            prefs = await self.preferences_repo.get_or_create_for_user(uid)
            if not prefs.notifications_enabled:
                logger.info(
                    "Notification not sent: user=%s type=%s reason=notifications_master_disabled",
                    uid,
                    notification_type.value,
                )
                entry["reason"] = "notifications_disabled"
                await self._record_delivery_log(
                    recipient_id=uid,
                    notification_type=notification_type,
                    channel="dispatch",
                    status="skipped",
                    detail_message="notifications_master_disabled",
                    context=context,
                )
                continue

            user = await self.user_repo.get_by_id(uid)
            if not user:
                logger.warning(
                    "Notification not sent: user=%s type=%s reason=user_not_found",
                    uid,
                    notification_type.value,
                )
                entry["reason"] = "user_not_found"
                await self._record_delivery_log(
                    recipient_id=uid,
                    notification_type=notification_type,
                    channel="dispatch",
                    status="skipped",
                    detail_message="user_not_found",
                    context=context,
                )
                continue

            for channel in all_channels:
                if not prefs.is_channel_enabled(channel.value):
                    entry["channels"][channel.value] = {"sent": False, "reason": "disabled"}
                    await self._record_delivery_log(
                        recipient_id=uid,
                        notification_type=notification_type,
                        channel=channel.value,
                        status="skipped",
                        detail_message="user_pref_disabled",
                        context=context,
                    )
                    continue

                try:
                    if channel == NotificationChannel.EMAIL:
                        to_addr = (user.email or "").strip()
                        if not to_addr:
                            entry["channels"]["email"] = {"sent": False, "reason": "no_email"}
                            await self._record_delivery_log(
                                recipient_id=uid,
                                notification_type=notification_type,
                                channel="email",
                                status="skipped",
                                detail_message="no_email",
                                context=context,
                            )
                            continue
                        batch_pairs.append((uid, to_addr))
                        if first_approver_display is None:
                            first_approver_display = (
                                getattr(user, "display_name", None)
                                or getattr(user, "full_name", None)
                                or to_addr
                            )
                    elif channel == NotificationChannel.IN_APP:
                        result = await self._send_in_app(
                            user_id=uid,
                            notification_type=notification_type,
                            title=subject,
                            message=message,
                            context=context,
                        )
                        entry["channels"]["in_app"] = result
                        _ok = bool(result.get("sent") or result.get("success", False))
                        await self._record_delivery_log(
                            recipient_id=uid,
                            notification_type=notification_type,
                            channel="in_app",
                            status="sent" if _ok else "failed",
                            detail_message=result.get("notification_id"),
                            context=context,
                        )
                    elif channel == NotificationChannel.TEAMS:
                        result = await self._send_teams(
                            notification_type=notification_type,
                            title=subject,
                            message=message,
                            context=context,
                        )
                        entry["channels"]["teams"] = result
                        _tok = bool(result.get("sent") or result.get("success", False))
                        await self._record_delivery_log(
                            recipient_id=uid,
                            notification_type=notification_type,
                            channel="teams",
                            status="sent" if _tok else "failed",
                            detail_message=None,
                            context=context,
                        )
                except Exception as e:
                    logger.error(
                        "dispatch_approval_assigned_with_submitter_cc channel error user=%s ch=%s: %s",
                        uid,
                        channel.value,
                        e,
                        exc_info=True,
                    )
                    entry["channels"][channel.value] = {"sent": False, "error": str(e)}
                    await self._record_delivery_log(
                        recipient_id=uid,
                        notification_type=notification_type,
                        channel=channel.value,
                        status="failed",
                        detail_message=str(e),
                        context=context,
                    )

        email_channel_on = NotificationChannel.EMAIL in all_channels
        if email_channel_on and not batch_pairs and ordered:
            logger.warning(
                "approval_assigned batch_email: no approvers qualified for email "
                "(prefs off, no address, or channel disabled) workflow_run_id=%s step_id=%s approver_count=%s",
                context.get("workflow_run_id"),
                context.get("step_id"),
                len(ordered),
            )

        if batch_pairs:
            to_list: List[str] = []
            to_lower_seen: set[str] = set()
            for _, em in batch_pairs:
                lk = em.lower()
                if lk in to_lower_seen:
                    continue
                to_lower_seen.add(lk)
                to_list.append(em)

            unique_to_count = len(to_list)
            greeting = (
                (first_approver_display or "there")
                if unique_to_count == 1
                else "Team"
            )

            cc_list: List[str] = []
            cc_skip_reason: Optional[str] = None
            if submitter_user_id:
                sp = await self.preferences_repo.get_or_create_for_user(submitter_user_id)
                if not sp.notifications_enabled:
                    cc_skip_reason = "submitter_notifications_master_disabled"
                else:
                    su = await self.user_repo.get_by_id(submitter_user_id)
                    cc_addr = (su.email or "").strip() if su else ""
                    if not su:
                        cc_skip_reason = "submitter_user_not_found"
                    elif not cc_addr:
                        cc_skip_reason = "submitter_no_email"
                    elif cc_addr.lower() in to_lower_seen:
                        cc_skip_reason = "submitter_already_in_to"
                    else:
                        cc_list.append(cc_addr)
            else:
                cc_skip_reason = "no_submitter_id"

            logger.info(
                "approval_assigned batch_email_send workflow_run_id=%s step_id=%s "
                "to_unique=%s to_user_rows=%s cc_count=%s cc_skip=%s",
                context.get("workflow_run_id"),
                context.get("step_id"),
                unique_to_count,
                len(batch_pairs),
                len(cc_list),
                cc_skip_reason or "cc_ok",
            )

            html_content = self._build_email_html(
                notification_type=notification_type,
                title=subject,
                message=message,
                user_name=greeting,
                context=context,
            )
            prefixed_subject = f"[SynteraIQ CapEx] {subject}"
            batch_result = await self.email_service.send_email_batch(
                to_emails=to_list,
                subject=prefixed_subject,
                html_content=html_content,
                text_content=message,
                template_type=notification_type.value,
                cc_emails=cc_list if cc_list else None,
                attachments=None,
            )
            msg_id = batch_result.get("message_id")
            batch_ok = bool(batch_result.get("success"))
            if batch_ok:
                logger.info(
                    "approval_assigned batch_email_result ok workflow_run_id=%s message_id=%s",
                    context.get("workflow_run_id"),
                    msg_id,
                )
            else:
                logger.warning(
                    "approval_assigned batch_email_result failed workflow_run_id=%s err=%s",
                    context.get("workflow_run_id"),
                    (batch_result.get("message") or "")[:500],
                )
            for buid, _bem in batch_pairs:
                ent = uid_to_entry[buid]
                if batch_ok:
                    ent["channels"]["email"] = {
                        "sent": True,
                        "message_id": msg_id,
                        "provider": batch_result.get("provider") or "mail_api",
                    }
                    await self._record_delivery_log(
                        recipient_id=buid,
                        notification_type=notification_type,
                        channel="email",
                        status="sent",
                        detail_message=msg_id,
                        context=context,
                    )
                else:
                    detail = (batch_result.get("message") or "email_send_failed")[:4000]
                    ent["channels"]["email"] = {
                        "sent": False,
                        "message": detail,
                    }
                    await self._record_delivery_log(
                        recipient_id=buid,
                        notification_type=notification_type,
                        channel="email",
                        status="failed",
                        detail_message=detail,
                        context=context,
                    )

        for uid in ordered:
            ent = uid_to_entry[uid]
            ent["success"] = any(
                bool(r.get("sent") or r.get("success"))
                for r in (ent.get("channels") or {}).values()
            )

        results = [uid_to_entry[u] for u in ordered]
        success_count = sum(1 for r in results if r.get("success"))
        logger.info(
            "dispatch_approval_assigned_with_submitter_cc end: ok=%s/%s",
            success_count,
            len(results),
        )
        return {
            "success": success_count > 0,
            "message": f"Dispatched to {success_count}/{len(results)} recipients",
            "results": results,
        }

    async def _dispatch_to_recipient(
        self,
        recipient_id: UUID,
        notification_type: NotificationType,
        subject: str,
        message: str,
        context: Dict[str, Any],
        channels: List[NotificationChannel]
    ) -> Dict[str, Any]:
        """
        Dispatch notification to a single recipient.

        Args:
            recipient_id: User ID
            notification_type: Type of notification
            subject: Email subject
            message: Notification message
            context: Context data
            channels: Channels to use

        Returns:
            Dictionary with per-recipient results
        """
        # Get user preferences
        prefs = await self.preferences_repo.get_or_create_for_user(recipient_id)

        # Check master toggle
        if not prefs.notifications_enabled:
            logger.info(
                f"Notification not sent: user={recipient_id} type={notification_type.value} "
                "reason=notifications_master_disabled"
            )
            await self._record_delivery_log(
                recipient_id=recipient_id,
                notification_type=notification_type,
                channel="dispatch",
                status="skipped",
                detail_message="notifications_master_disabled",
                context=context,
            )
            return {
                "recipient_id": str(recipient_id),
                "success": False,
                "reason": "notifications_disabled",
                "channels": {}
            }

        # Get user info for email
        user = await self.user_repo.get_by_id(recipient_id)
        if not user:
            logger.warning(
                f"Notification not sent: user={recipient_id} type={notification_type.value} "
                "reason=user_not_found"
            )
            await self._record_delivery_log(
                recipient_id=recipient_id,
                notification_type=notification_type,
                channel="dispatch",
                status="skipped",
                detail_message="user_not_found",
                context=context,
            )
            return {
                "recipient_id": str(recipient_id),
                "success": False,
                "reason": "user_not_found",
                "channels": {}
            }

        channel_results = {}

        # Send via each enabled channel
        for channel in channels:
            if not prefs.is_channel_enabled(channel.value):
                channel_results[channel.value] = {"sent": False, "reason": "disabled"}
                logger.info(
                    f"Notification channel skipped: user={recipient_id} type={notification_type.value} "
                    f"channel={channel.value} reason=user_pref_disabled"
                )
                await self._record_delivery_log(
                    recipient_id=recipient_id,
                    notification_type=notification_type,
                    channel=channel.value,
                    status="skipped",
                    detail_message="user_pref_disabled",
                    context=context,
                )
                continue

            try:
                if channel == NotificationChannel.EMAIL:
                    display = (
                        getattr(user, "display_name", None)
                        or getattr(user, "full_name", None)
                        or user.email
                    )
                    to_addr = user.email or ""
                    domain = to_addr.split("@")[-1] if "@" in to_addr else "unknown"
                    logger.info(
                        f"Notification sending email: user={recipient_id} type={notification_type.value} "
                        f"to_domain={domain}"
                    )
                    result = await self._send_email(
                        to_email=user.email,
                        user_name=display or user.email,
                        subject=subject,
                        message=message,
                        notification_type=notification_type,
                        context=context
                    )
                    channel_results["email"] = result
                    if result.get("sent"):
                        logger.info(
                            f"Notification email sent: user={recipient_id} type={notification_type.value} "
                            f"provider={result.get('provider') or 'email'}"
                        )
                        await self._record_delivery_log(
                            recipient_id=recipient_id,
                            notification_type=notification_type,
                            channel="email",
                            status="sent",
                            detail_message=result.get("message_id"),
                            context=context,
                        )
                    else:
                        logger.warning(
                            f"Notification email failed: user={recipient_id} type={notification_type.value} "
                            f"message={(result.get('message') or '')[:200]}"
                        )
                        await self._record_delivery_log(
                            recipient_id=recipient_id,
                            notification_type=notification_type,
                            channel="email",
                            status="failed",
                            detail_message=(result.get("message") or "email_send_failed")[:4000],
                            context=context,
                        )

                elif channel == NotificationChannel.IN_APP:
                    result = await self._send_in_app(
                        user_id=recipient_id,
                        notification_type=notification_type,
                        title=subject,
                        message=message,
                        context=context
                    )
                    channel_results["in_app"] = result
                    _ok = bool(result.get("sent") or result.get("success", False))
                    logger.info(
                        f"Notification in_app: user={recipient_id} type={notification_type.value} "
                        f"created={_ok}"
                    )
                    await self._record_delivery_log(
                        recipient_id=recipient_id,
                        notification_type=notification_type,
                        channel="in_app",
                        status="sent" if _ok else "failed",
                        detail_message=result.get("notification_id"),
                        context=context,
                    )

                elif channel == NotificationChannel.TEAMS:
                    result = await self._send_teams(
                        notification_type=notification_type,
                        title=subject,
                        message=message,
                        context=context
                    )
                    channel_results["teams"] = result
                    _tok = bool(result.get("sent") or result.get("success", False))
                    logger.info(
                        f"Notification teams: user={recipient_id} type={notification_type.value} "
                        f"sent={_tok}"
                    )
                    await self._record_delivery_log(
                        recipient_id=recipient_id,
                        notification_type=notification_type,
                        channel="teams",
                        status="sent" if _tok else "failed",
                        detail_message=None,
                        context=context,
                    )

            except Exception as e:
                logger.error(
                    f"Notification channel error: user={recipient_id} type={notification_type.value} "
                    f"channel={channel.value} error={e}",
                    exc_info=True,
                )
                channel_results[channel.value] = {"sent": False, "error": str(e)}
                await self._record_delivery_log(
                    recipient_id=recipient_id,
                    notification_type=notification_type,
                    channel=channel.value,
                    status="failed",
                    detail_message=str(e),
                    context=context,
                )

        # Determine overall success
        any_sent = any(
            r.get("sent") or r.get("success")
            for r in channel_results.values()
        )

        return {
            "recipient_id": str(recipient_id),
            "success": any_sent,
            "channels": channel_results
        }

    async def _send_email(
        self,
        to_email: str,
        user_name: str,
        subject: str,
        message: str,
        notification_type: NotificationType,
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Send email notification."""
        # Build HTML content from template
        html_content = self._build_email_html(
            notification_type=notification_type,
            title=subject,
            message=message,
            user_name=user_name,
            context=context
        )

        result = await self.email_service.send_email(
            to_email=to_email,
            subject=f"[SynteraIQ CapEx] {subject}",
            html_content=html_content,
            text_content=message,
            template_type=notification_type.value
        )

        return {
            "sent": result.get("success", False),
            "message_id": result.get("message_id"),
            "provider": result.get("provider")
        }

    async def _send_in_app(
        self,
        user_id: UUID,
        notification_type: NotificationType,
        title: str,
        message: str,
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Send in-app notification."""
        category = NOTIFICATION_TYPE_CATEGORY.get(
            notification_type,
            NotificationCategory.SYSTEM
        )
        priority = NOTIFICATION_TYPE_PRIORITY.get(
            notification_type,
            NotificationPriority.NORMAL
        )

        notification = await self.notification_service.create_notification(
            user_id=user_id,
            notification_type=notification_type.value,
            title=title,
            message=message,
            category=category.value,
            priority=priority.value,
            metadata=context
        )

        return {
            "sent": notification is not None,
            "notification_id": str(notification.id) if notification else None
        }

    async def _send_teams(
        self,
        notification_type: NotificationType,
        title: str,
        message: str,
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Send Teams notification."""
        result = await self.teams_service.send_notification(
            notification_type=notification_type,
            title=title,
            message=message,
            context=context
        )

        return {
            "sent": result.get("success", False),
            "provider": "teams"
        }

    def _build_message(
        self,
        notification_type: NotificationType,
        context: Dict[str, Any]
    ) -> str:
        """Build notification message from context."""
        proposal_title = context.get("proposal_title", "")
        proposal_id = context.get("proposal_id", "")
        department = context.get("department", "")
        amount = context.get("amount_display", "")
        status = context.get("status", "")
        submitted_by = context.get("submitted_by", "")
        role = context.get("role", "")
        project = context.get("project", "")

        project_name = context.get("project_name", "")
        project_no = context.get("project_no", "")

        messages = {
            NotificationType.AOP_UPLOAD_SUCCESS: f"AOP data has been uploaded successfully for {department}.",
            NotificationType.AOP_UPLOAD_FAILURE: f"AOP data upload failed for {department}. Please review the validation errors.",
            NotificationType.UNBUDGETED_PROJECT_CREATED: f"Unbudgeted project '{project_name}' ({project_no}) has been created. HOD/SPG review required.",

            NotificationType.PROPOSAL_SUBMITTED: f"Your proposal '{proposal_title}' for {amount} has been submitted successfully.",
            NotificationType.PROPOSAL_ASSIGNED: f"A new proposal '{proposal_title}' for {amount} is awaiting your approval.",
            NotificationType.PROPOSAL_REJECTED: f"Your proposal '{proposal_title}' has been rejected.",
            NotificationType.PROPOSAL_HELD: f"Your proposal '{proposal_title}' has been placed on hold.",
            NotificationType.PROPOSAL_RELEASED: (
                f"Your proposal '{proposal_title}' has been released from hold and is back "
                f"in pending approval for the next approver."
            ),
            NotificationType.PROPOSAL_APPROVED: f"Congratulations! Your proposal '{proposal_title}' for {amount} has been approved.",
            NotificationType.PROPOSAL_STATUS_CHANGED: f"The status of proposal '{proposal_title}' has been updated to {status}.",

            NotificationType.CROSS_UTIL_RAISED: f"Cross utilization request raised by {department} for {amount}.",
            NotificationType.CROSS_UTIL_ALLOCATED: f"SPG has requested cross-utilization from project '{project}' for {amount}.",
            NotificationType.CROSS_UTIL_DECISION: f"Your cross-utilization request for {amount} has been {status}.",

            NotificationType.APPROVAL_ASSIGNED: f"You have been assigned to approve proposal '{proposal_title}'.",
            NotificationType.MEETING_REQUESTED: f"A meeting has been requested for proposal '{proposal_title}'.",
            NotificationType.QUESTION_POSTED: f"A query has been raised on proposal '{proposal_title}'.",
            NotificationType.PROPOSAL_RESUBMITTED: f"Proposal '{proposal_title}' has been resubmitted for your review.",

            NotificationType.IOWBS_SUBMITTED: f"IO/WBS request submitted by {department}.",
            NotificationType.IOWBS_GENERATED: f"IO/WBS has been generated for your proposal '{proposal_title}'.",

            NotificationType.ROLE_CHANGED: f"Your role in CapEx has been updated to {role}.",
        }

        return messages.get(notification_type, "You have a new notification.")

    def _build_email_html(
        self,
        notification_type: NotificationType,
        title: str,
        message: str,
        user_name: str,
        context: Dict[str, Any]
    ) -> str:
        """Build HTML email content."""
        # Determine color scheme based on notification type
        if notification_type in {NotificationType.PROPOSAL_APPROVED, NotificationType.AOP_UPLOAD_SUCCESS}:
            header_color = "#10B981"  # Green
            icon = "✅"
        elif notification_type in {NotificationType.PROPOSAL_REJECTED, NotificationType.AOP_UPLOAD_FAILURE}:
            header_color = "#EF4444"  # Red
            icon = "❌"
        elif notification_type in {
            NotificationType.PROPOSAL_ASSIGNED,
            NotificationType.APPROVAL_ASSIGNED,
            NotificationType.PROPOSAL_RELEASED,
        }:
            header_color = "#F59E0B"  # Amber
            icon = "⚡"
        else:
            header_color = "#3B82F6"  # Blue
            icon = "📋"

        # Build context section
        context_html = ""
        if context.get("proposal_title"):
            context_html += f"<p><strong>Proposal:</strong> {context['proposal_title']}</p>"
        if context.get("amount_display"):
            context_html += f"<p><strong>Amount:</strong> {context['amount_display']}</p>"
        if context.get("department"):
            context_html += f"<p><strong>Department:</strong> {context['department']}</p>"
        if context.get("status"):
            context_html += f"<p><strong>Status:</strong> {context['status']}</p>"

        # Build action button if URL provided
        action_html = ""
        if context.get("action_url"):
            action_label = context.get("action_label", "View Details")
            action_html = f'''
            <div style="text-align: center; margin: 30px 0;">
                <a href="{context['action_url']}"
                   style="background-color: {header_color}; color: white; padding: 12px 30px;
                          text-decoration: none; border-radius: 6px; font-weight: 600;">
                    {action_label}
                </a>
            </div>
            '''

        return f'''
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="utf-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>{title}</title>
        </head>
        <body style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
                     margin: 0; padding: 0; background-color: #f8fafc;">
            <div style="max-width: 600px; margin: 0 auto; background-color: white;">
                <!-- Header -->
                <div style="background-color: {header_color}; padding: 30px; text-align: center;">
                    <h1 style="color: white; margin: 0; font-size: 24px; font-weight: 600;">
                        {icon} {title}
                    </h1>
                </div>

                <!-- Content -->
                <div style="padding: 30px;">
                    <p style="font-size: 16px;">Hello {user_name},</p>
                    <p style="font-size: 16px; color: #374151;">{message}</p>

                    <!-- Context Details -->
                    <div style="background-color: #f8fafc; padding: 20px; border-radius: 8px; margin: 20px 0;">
                        {context_html}
                    </div>

                    {action_html}

                    <p style="color: #6B7280; font-size: 14px; margin-top: 30px;">
                        Best regards,<br>
                        The SynteraIQ CapEx Team
                    </p>
                </div>

                <!-- Footer -->
                <div style="background-color: #f8fafc; padding: 20px; text-align: center;
                            color: #6B7280; font-size: 12px;">
                    <p>© 2024 SynteraIQ. All rights reserved.</p>
                    <p>This is an automated notification from SynteraIQ CapEx.</p>
                </div>
            </div>
        </body>
        </html>
        '''


# Convenience function for quick notifications
async def send_notification(
    session: AsyncSession,
    notification_type: NotificationType,
    recipients: List[UUID],
    context: Dict[str, Any],
    **kwargs
) -> Dict[str, Any]:
    """
    Convenience function to send a notification.

    Args:
        session: Database session
        notification_type: Type of notification
        recipients: List of user IDs
        context: Notification context

    Returns:
        Dispatch result
    """
    dispatcher = NotificationDispatcher(session)
    return await dispatcher.dispatch(
        notification_type=notification_type,
        recipients=recipients,
        context=context,
        **kwargs
    )
