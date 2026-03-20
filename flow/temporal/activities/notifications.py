"""
Notification activities.

Clean, focused activities for sending notifications via various channels.
"""
from typing import Dict, Any, Optional, List
from datetime import datetime
import logging
from enum import Enum

from temporalio import activity

logger = logging.getLogger(__name__)


def _temporal_correlation_ids() -> Dict[str, str]:
    """Workflow/run/activity ids for log correlation (non-fatal if outside activity context)."""
    try:
        info = activity.info()
        return {
            "temporal_workflow_id": info.workflow_id,
            "temporal_run_id": info.run_id,
            "temporal_activity_id": str(info.activity_id),
        }
    except Exception:
        return {
            "temporal_workflow_id": "n/a",
            "temporal_run_id": "n/a",
            "temporal_activity_id": "n/a",
        }


class NotificationChannel(str, Enum):
    """Supported notification channels."""
    EMAIL = "email"
    SMS = "sms"
    SLACK = "slack"
    WEBHOOK = "webhook"
    IN_APP = "in_app"


class NotificationType(str, Enum):
    """Types of notifications."""
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    SUCCESS = "success"
    APPROVAL_REQUEST = "approval_request"
    APPROVAL_DECISION = "approval_decision"
    TASK_ASSIGNED = "task_assigned"
    TASK_COMPLETED = "task_completed"
    WORKFLOW_STARTED = "workflow_started"
    WORKFLOW_COMPLETED = "workflow_completed"
    WORKFLOW_FAILED = "workflow_failed"


@activity.defn
async def send_notification_activity(
    channel: str,
    recipient: str,
    subject: str,
    message: str,
    notification_type: str = "info",
    metadata: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Send a notification through the specified channel.
    
    This is the main notification activity that routes to specific channel handlers.
    
    Args:
        channel: Notification channel (email, sms, slack, etc.)
        recipient: Recipient identifier (email, phone, slack ID, etc.)
        subject: Notification subject/title
        message: Notification message body
        notification_type: Type of notification for styling/priority
        metadata: Additional metadata (workflow_id, step_id, etc.)
        
    Returns:
        Notification result:
            - sent: Boolean indicating success
            - channel: Channel used
            - recipient: Recipient identifier
            - message_id: Channel-specific message ID
            - error: Error message if failed
    """
    start_time = datetime.utcnow()
    
    logger.info(
        f"[Notifications] Sending {notification_type} notification via {channel} to {recipient}"
    )
    
    try:
        # Validate channel
        try:
            channel_enum = NotificationChannel(channel.lower())
        except ValueError:
            logger.error(f"[Notifications] Invalid channel: {channel}")
            return {
                "sent": False,
                "channel": channel,
                "recipient": recipient,
                "error": f"Unsupported channel: {channel}"
            }
        
        # Route to appropriate channel handler
        if channel_enum == NotificationChannel.EMAIL:
            result = await _send_email(
                recipient, subject, message, notification_type, metadata
            )
        elif channel_enum == NotificationChannel.SLACK:
            result = await _send_slack(
                recipient, subject, message, notification_type, metadata
            )
        elif channel_enum == NotificationChannel.SMS:
            result = await _send_sms(
                recipient, message, metadata
            )
        elif channel_enum == NotificationChannel.WEBHOOK:
            result = await _send_webhook(
                recipient, subject, message, notification_type, metadata
            )
        elif channel_enum == NotificationChannel.IN_APP:
            result = await _send_in_app(
                recipient, subject, message, notification_type, metadata
            )
        else:
            result = {
                "sent": False,
                "error": f"Channel {channel} not implemented"
            }
        
        # Add common fields
        result["channel"] = channel
        result["recipient"] = recipient
        result["notification_type"] = notification_type
        result["duration_ms"] = int((datetime.utcnow() - start_time).total_seconds() * 1000)
        
        if result["sent"]:
            logger.info(
                f"[Notifications] Successfully sent {notification_type} notification "
                f"via {channel} to {recipient}"
            )
        else:
            logger.error(
                f"[Notifications] Failed to send notification: {result.get('error')}"
            )
        
        return result
        
    except Exception as e:
        logger.error(f"[Notifications] Unexpected error: {str(e)}")
        return {
            "sent": False,
            "channel": channel,
            "recipient": recipient,
            "error": str(e),
            "duration_ms": int((datetime.utcnow() - start_time).total_seconds() * 1000)
        }


async def _send_email(
    recipient: str,
    subject: str,
    message: str,
    notification_type: str,
    metadata: Optional[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Send email notification.

    When MAIL_API_URL is set, uses the Mail API HTTP client (e.g. GHIAL sendMail).
    If recipient looks like a user ID (UUID), resolves to email via DB.
    Otherwise treats recipient as email address. If Mail API is not configured,
    returns simulated success for backward compatibility.
    """
    logger.debug(f"[Notifications] Sending email to {recipient}")

    try:
        from core_platform.config import settings
        mail_api_url = (getattr(settings, "MAIL_API_URL", None) or "").strip()
    except Exception:
        mail_api_url = ""

    if not mail_api_url:
        logger.debug("[Notifications] MAIL_API_URL not set - email simulated")
        return {
            "sent": True,
            "message_id": f"email-{datetime.utcnow().timestamp()}",
            "provider": "simulated",
        }

    to_email = recipient
    # If recipient looks like a UUID, resolve to email
    if recipient and len(recipient) == 36 and recipient.count("-") == 4:
        try:
            from uuid import UUID
            from core_platform.db.async_session import AsyncSessionLocal
            from core_platform.repositories.core.user import UserRepository
            async with AsyncSessionLocal() as session:
                repo = UserRepository(session)
                user = await repo.get_by_id(UUID(recipient))
                if user and getattr(user, "email", None):
                    to_email = user.email
        except Exception as e:
            logger.warning(f"[Notifications] Could not resolve user {recipient} to email: {e}")

    if not to_email or "@" not in str(to_email):
        logger.warning(f"[Notifications] No valid email for recipient {recipient}")
        return {
            "sent": False,
            "error": "No valid email address for recipient",
        }

    from core_platform.services.mail_api_client import send_mail as mail_api_send
    result = await mail_api_send(
        to=[to_email],
        subject=subject,
        message=message,
        cc=None,
        bcc=None,
        attachments=None,
    )
    if result.get("success"):
        return {
            "sent": True,
            "message_id": result.get("message_id"),
            "provider": "mail_api",
        }
    return {
        "sent": False,
        "error": result.get("error", "Mail API failed"),
    }


async def _send_slack(
    recipient: str,
    subject: str,
    message: str,
    notification_type: str,
    metadata: Optional[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Send Slack notification.
    
    Recipient can be a channel ID, user ID, or webhook URL.
    """
    logger.debug(f"[Notifications] Sending Slack message to {recipient}")
    
    # TODO: Implement actual Slack sending
    # from slack_sdk import WebClient
    # client = WebClient(token=settings.SLACK_TOKEN)
    # response = client.chat_postMessage(channel=recipient, text=message)
    
    # Format message based on notification type
    emoji = {
        "info": ":information_source:",
        "warning": ":warning:",
        "error": ":x:",
        "success": ":white_check_mark:",
        "approval_request": ":question:",
        "workflow_started": ":arrow_forward:",
        "workflow_completed": ":checkered_flag:",
        "workflow_failed": ":octagonal_sign:"
    }.get(notification_type, ":bell:")
    
    formatted_message = f"{emoji} *{subject}*\n{message}"
    
    return {
        "sent": True,
        "message_id": f"slack-{datetime.utcnow().timestamp()}",
        "formatted_message": formatted_message
    }


async def _send_sms(
    recipient: str,
    message: str,
    metadata: Optional[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Send SMS notification.
    
    Recipient should be a phone number in E.164 format.
    """
    logger.debug(f"[Notifications] Sending SMS to {recipient}")
    
    # TODO: Implement actual SMS sending
    # from twilio.rest import Client
    # client = Client(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)
    # message = client.messages.create(
    #     body=message,
    #     from_=settings.TWILIO_PHONE_NUMBER,
    #     to=recipient
    # )
    
    # Truncate message for SMS (160 char limit)
    if len(message) > 160:
        message = message[:157] + "..."
    
    return {
        "sent": True,
        "message_id": f"sms-{datetime.utcnow().timestamp()}",
        "truncated": len(message) > 160,
        "provider": "twilio"  # or "aws-sns", etc.
    }


async def _send_webhook(
    recipient: str,
    subject: str,
    message: str,
    notification_type: str,
    metadata: Optional[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Send webhook notification.
    
    Recipient should be a webhook URL.
    """
    logger.debug(f"[Notifications] Sending webhook to {recipient}")
    
    # TODO: Implement actual webhook sending
    # import aiohttp
    # async with aiohttp.ClientSession() as session:
    #     payload = {
    #         "subject": subject,
    #         "message": message,
    #         "type": notification_type,
    #         "metadata": metadata,
    #         "timestamp": datetime.utcnow().isoformat()
    #     }
    #     async with session.post(recipient, json=payload) as response:
    #         return {"sent": response.status == 200}
    
    return {
        "sent": True,
        "message_id": f"webhook-{datetime.utcnow().timestamp()}",
        "url": recipient
    }


async def _send_in_app(
    recipient: str,
    subject: str,
    message: str,
    notification_type: str,
    metadata: Optional[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Send in-app notification.
    
    This would typically store the notification in the database
    and potentially trigger a WebSocket event.
    """
    logger.debug(f"[Notifications] Creating in-app notification for {recipient}")
    
    # TODO: Implement Notification entity in core_platform.entities
    # For now, just log the notification
    try:
        logger.info(
            f"[Notifications] In-app notification: "
            f"recipient={recipient}, type={notification_type}, "
            f"subject={subject}, message={message[:100] if message else 'N/A'}"
        )
        
        # TODO: Once Notification entity is created:
        # from core_platform.db.async_session import AsyncSessionLocal
        # from core_platform.entities.notification import Notification
        # from uuid import UUID, uuid4
        # 
        # async with AsyncSessionLocal() as session:
        #     notification = Notification(
        #         id=uuid4(),
        #         user_id=UUID(recipient) if recipient else None,
        #         type=notification_type,
        #         subject=subject,
        #         message=message,
        #         metadata=metadata or {},
        #         read=False,
        #         created_at=datetime.utcnow()
        #     )
        #     session.add(notification)
        #     await session.commit()
        #     
        # TODO: Trigger WebSocket event
        # await websocket_manager.send_notification(recipient, notification)
        
        return {
            "sent": True,
            "message_id": f"in-app-{datetime.utcnow().timestamp()}",
            "stored": False  # Not actually stored until Notification entity is implemented
        }
            
    except Exception as e:
        logger.error(f"[Notifications] Failed to create in-app notification: {str(e)}")
        return {
            "sent": False,
            "error": str(e)
        }


@activity.defn
async def send_bulk_notifications_activity(
    notifications: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Send multiple notifications in bulk.
    
    Args:
        notifications: List of notification dictionaries, each containing:
            - channel: Notification channel
            - recipient: Recipient identifier
            - subject: Notification subject
            - message: Notification message
            - notification_type: Type of notification
            - metadata: Optional metadata
            
    Returns:
        Bulk send result:
            - total: Total notifications to send
            - sent: Number successfully sent
            - failed: Number failed
            - results: Individual results
    """
    logger.info(f"[Notifications] Sending {len(notifications)} bulk notifications")
    
    results = []
    sent_count = 0
    failed_count = 0
    
    for notification in notifications:
        recipient = notification.get("recipient")
        if not recipient:
            failed_count += 1
            results.append({"sent": False, "error": "Missing recipient"})
            continue
        
        result = await send_notification_activity(
            channel=notification.get("channel", "email"),
            recipient=recipient,
            subject=notification.get("subject", "Notification"),
            message=notification.get("message", ""),
            notification_type=notification.get("notification_type", "info"),
            metadata=notification.get("metadata")
        )
        
        results.append(result)
        
        if result.get("sent"):
            sent_count += 1
        else:
            failed_count += 1
    
    logger.info(
        f"[Notifications] Bulk send complete: {sent_count} sent, {failed_count} failed"
    )
    
    return {
        "total": len(notifications),
        "sent": sent_count,
        "failed": failed_count,
        "results": results
    }


@activity.defn
async def send_approval_request_activity(
    approver_id: str,
    approval_id: str,
    title: str,
    description: str,
    requester_name: str,
    workflow_run_id: str,
    step_id: str,
    metadata: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Send an approval request notification.
    
    Specialized activity for approval requests with rich formatting.
    
    Args:
        approver_id: ID of the approver (user ID)
        approval_id: Unique approval request ID
        title: Approval title
        description: Detailed description
        requester_name: Name of person requesting approval
        workflow_run_id: Associated workflow run
        step_id: Associated workflow step
        metadata: Additional context
        
    Returns:
        Notification result
    """
    logger.info(
        f"[Notifications] Sending approval request {approval_id} to {approver_id}"
    )
    
    # Format approval message
    message = f"""
**Approval Request**

From: {requester_name}
Title: {title}

{description}

Workflow: {workflow_run_id}
Step: {step_id}

Please review and respond to this approval request.
"""
    
    # Default channels (in-app gated by NOTIFICATION_IN_APP_ENABLED)
    from core_platform.config import settings
    channels = ["email"]
    if settings.NOTIFICATION_IN_APP_ENABLED:
        channels.append("in_app")
    
    results = []
    for channel in channels:
        result = await send_notification_activity(
            channel=channel,
            recipient=approver_id,
            subject=f"Approval Required: {title}",
            message=message,
            notification_type="approval_request",
            metadata={
                "approval_id": approval_id,
                "workflow_run_id": workflow_run_id,
                "step_id": step_id,
                "requester_name": requester_name,
                **(metadata or {})
            }
        )
        results.append(result)
    
    # Return success if at least one channel succeeded
    sent = any(r.get("sent") for r in results)
    
    return {
        "sent": sent,
        "approval_id": approval_id,
        "channels_attempted": channels,
        "results": results
    }


@activity.defn
async def send_workflow_status_activity(
    user_id: str,
    workflow_run_id: str,
    workflow_name: str,
    status: str,
    message: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Send workflow status update notification.
    
    Args:
        user_id: User to notify
        workflow_run_id: Workflow run ID
        workflow_name: Human-readable workflow name
        status: Workflow status (started, completed, failed, etc.)
        message: Optional custom message
        metadata: Additional context
        
    Returns:
        Notification result
    """
    logger.info(
        f"[Notifications] Sending workflow {status} notification for {workflow_run_id} to {user_id}"
    )
    
    # Determine notification type and format based on status
    status_config = {
        "started": {
            "type": "workflow_started",
            "subject": f"Workflow Started: {workflow_name}",
            "emoji": "🚀"
        },
        "completed": {
            "type": "workflow_completed",
            "subject": f"Workflow Completed: {workflow_name}",
            "emoji": "✅"
        },
        "failed": {
            "type": "workflow_failed",
            "subject": f"Workflow Failed: {workflow_name}",
            "emoji": "❌"
        },
        "cancelled": {
            "type": "info",
            "subject": f"Workflow Cancelled: {workflow_name}",
            "emoji": "⚠️"
        }
    }.get(status.lower(), {
        "type": "info",
        "subject": f"Workflow Update: {workflow_name}",
        "emoji": "ℹ️"
    })
    
    # Format message
    if not message:
        message = f"""
{status_config['emoji']} Your workflow "{workflow_name}" has {status.lower()}.

Workflow ID: {workflow_run_id}
Status: {status}
Time: {datetime.utcnow().isoformat()}
"""
    
    # Send notification (email when in-app disabled)
    from core_platform.config import settings
    _ch = "in_app" if settings.NOTIFICATION_IN_APP_ENABLED else "email"
    return await send_notification_activity(
        channel=_ch,
        recipient=user_id,
        subject=status_config["subject"],
        message=message,
        notification_type=status_config["type"],
        metadata={
            "workflow_run_id": workflow_run_id,
            "workflow_name": workflow_name,
            "status": status,
            **(metadata or {})
        }
    )


@activity.defn
async def send_approval_timeout_notification_activity(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Notify submitter when an approval step times out.

    Detailed logging lives in ``dispatch_approval_timeout_submitter_notification``.
    """
    from uuid import UUID

    from core_platform.db.async_session import get_async_session_context
    from core_platform.services.workflow.approval_outcome_notification import (
        dispatch_approval_timeout_submitter_notification,
    )

    workflow_run_id = UUID(str(data["workflow_run_id"]))
    step_id = str(data.get("step_id") or "")

    try:
        async with get_async_session_context() as session:
            return await dispatch_approval_timeout_submitter_notification(
                session,
                workflow_run_id=workflow_run_id,
                step_id=step_id,
                log_extra=_temporal_correlation_ids(),
            )
    except Exception as e:
        logger.error(
            "send_approval_timeout_notification_activity failed workflow_run_id=%s step_id=%s: %s",
            workflow_run_id,
            step_id,
            e,
            exc_info=True,
        )
        return {"success": False, "error": str(e)}