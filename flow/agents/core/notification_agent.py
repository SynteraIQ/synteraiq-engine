"""
Notification Agent - Enhanced with Outlook Email Integration

Handles all notification operations:
- send_notification: Create in-app notification
- send_email: Send email via Outlook (ConnectIQ) or SendGrid (fallback)
- send_escalation: Send escalation/reminder (multi-channel)
- notify_users: Notify multiple users

Features:
- ✅ Send emails via Microsoft Outlook (ConnectIQ)
- ✅ Automatic fallback to SendGrid if Outlook fails
- ✅ Ultimate fallback to in-app notification
- ✅ Beautiful error handling with comprehensive logging
- ✅ Template variable resolution
"""

from uuid import UUID
from typing import Optional, Dict, Any, List
import logging
import re

from flow.agents.base_agent import BaseAgent
from flow.temporal.models import AgentExecutionInput, AgentExecutionResult
from core_platform.db.async_session import get_async_session_context

logger = logging.getLogger(__name__)


class NotificationAgent(BaseAgent):
    """
    Minimal autonomous notification agent.

    Handles all notification types:
    - In-app notifications
    - Email notifications
    - Escalations
    - Bulk notifications

    Self-configuring based on inputs.
    """

    @property
    def agent_id(self) -> str:
        return "notification_agent"

    @property
    def name(self) -> str:
        return "Enhanced Notification Agent (Outlook-Enabled)"

    @property
    def description(self) -> str:
        return "Notification agent with Outlook email integration, SendGrid fallback, and graceful error handling"

    @property
    def domain(self) -> str:
        return "core"

    @property
    def input_schema(self):
        return {
            "type": "object",
            "properties": {
                "operation": {
                    "type": "string",
                    "enum": ["send_notification", "send_email", "send_escalation", "notify_users"],
                    "description": "Notification operation"
                },
                "recipient_id": {
                    "type": "string",
                    "description": "Recipient user ID (for in-app notifications)"
                },
                "recipient_email": {
                    "type": "string",
                    "format": "email",
                    "description": "Recipient email address (for email notifications)"
                },
                "recipients": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Multiple recipient IDs/emails"
                },
                "title": {
                    "type": "string",
                    "description": "Notification title"
                },
                "subject": {
                    "type": "string",
                    "description": "Email subject (alias for title)"
                },
                "message": {
                    "type": "string",
                    "description": "Notification message"
                },
                "body": {
                    "type": "string",
                    "description": "Email body (alias for message)"
                },
                "body_type": {
                    "type": "string",
                    "enum": ["text", "html"],
                    "description": "Email body type (default: html)"
                },
                "notification_type": {
                    "type": "string",
                    "description": "Type: approval_request, system_alert, etc."
                },
                "priority": {
                    "type": "string",
                    "enum": ["low", "medium", "high", "urgent"],
                    "description": "Notification priority"
                },
                "from_user_id": {
                    "type": "string",
                    "format": "uuid",
                    "description": "User ID to send email on behalf of (uses their Outlook integration). If not provided, sends via system account."
                }
            },
            "required": ["operation"]
        }

    @property
    def output_schema(self):
        return {
            "type": "object",
            "properties": {
                "operation": {"type": "string"},
                "sent": {"type": "boolean"},
                "channel": {"type": "string"},
                "provider": {"type": "string"},
                "count": {"type": "integer"},
                "fallback_used": {"type": "boolean"},
                "error": {"type": "string"}
            }
        }

    async def execute(self, input: AgentExecutionInput) -> AgentExecutionResult:
        """
        Execute notification operation autonomously.
        """
        operation = input.inputs.get("operation", "send_notification")
        
        try:

            logger.info(f"NotificationAgent | operation={operation}")

            if operation == "send_notification":
                result = await self._send_notification(input)

            elif operation == "send_email":
                result = await self._send_email(input)

            elif operation == "send_escalation":
                result = await self._send_escalation(input)

            elif operation == "notify_users":
                result = await self._notify_users(input)

            else:
                return AgentExecutionResult(
                    success=False,
                    error=f"Unknown operation: {operation}"
                )

            logger.info(f"✅ NotificationAgent completed | operation={operation}")

            return AgentExecutionResult(
                success=True,
                outputs={
                    "operation": operation,
                    **result
                }
            )

        except Exception as e:
            logger.error(
                f"NotificationAgent failed | operation={operation} | error={str(e)}",
                exc_info=True
            )
            return AgentExecutionResult(
                success=False,
                error=f"Notification operation failed: {str(e)}"
            )

    async def _send_notification(self, input: AgentExecutionInput) -> dict:
        """Send in-app notification"""
        from core_platform.services.notification_service import NotificationService

        async with get_async_session_context() as session:
            service = NotificationService(session)

            # Extract parameters (with template variable support)
            recipient_id_str = input.inputs.get("recipient_id")
            title = input.inputs.get("title", "Notification")
            message = input.inputs.get("message", "")
            notification_type = input.inputs.get("notification_type", "system_alert")
            priority = input.inputs.get("priority", "medium")

            # Handle template variables (e.g., "{{entity.submitted_by}}")
            recipient_id_str = self._resolve_template(recipient_id_str, input.context)
            title = self._resolve_template(title, input.context) or "Notification"
            message = self._resolve_template(message, input.context) or ""

            if not recipient_id_str:
                raise ValueError("recipient_id is required for in-app notifications")

            # Create notification
            await service.create_notification(
                user_id=UUID(recipient_id_str),
                notification_type=notification_type,
                title=title,
                message=message,
                priority=priority,
                metadata={
                    "entity_type": input.entity_type,
                    "entity_id": str(input.entity_id) if input.entity_id else None,
                    "workflow_step": input.step_id
                }
            )

            logger.info(f"📧 Notification sent to {recipient_id_str}")

            return {
                "sent": True,
                "recipient_id": recipient_id_str,
                "notification_type": notification_type
            }

    async def _send_email(self, input: AgentExecutionInput) -> dict:
        """
        Send email notification via Outlook (ConnectIQ) with beautiful error handling.
        
        Flow:
        1. Try to send via Outlook (ConnectIQ) 
        2. If fails, try SendGrid (if configured)
        3. If all fails, create in-app notification as last resort
        """
        from core_platform.services.email_service import EmailService
        from core_platform.exceptions.business import ValidationException

        # Extract email parameters
        recipient_email = input.inputs.get("recipient_email")
        subject = input.inputs.get("subject") or input.inputs.get("title", "Notification")
        body = input.inputs.get("body") or input.inputs.get("message", "")
        body_type = input.inputs.get("body_type", "html")
        from_user_id_str = input.inputs.get("from_user_id")

        # Resolve template variables
        recipient_email = self._resolve_template(recipient_email, input.context)
        subject = self._resolve_template(subject, input.context)
        body = self._resolve_template(body, input.context)
        from_user_id_str = self._resolve_template(from_user_id_str, input.context)
        
        # Convert from_user_id to UUID if provided
        from_user_id = UUID(from_user_id_str) if from_user_id_str else None

        if not recipient_email:
            raise ValueError("recipient_email is required for email notifications")

        if not subject or not body:
            raise ValueError("subject and body are required for email notifications")

        send_mode = "user" if from_user_id else "system"
        
        logger.info(
            f"📧 Attempting to send email | to={recipient_email} | mode={send_mode}",
            extra={
                "recipient": recipient_email,
                "subject": subject,
                "body_type": body_type,
                "send_mode": send_mode,
                "from_user_id": str(from_user_id) if from_user_id else None
            }
        )

        # Prepare email content
        html_content = body if body_type == "html" else f"<p>{self._escape_html(body)}</p>"
        text_content = self._strip_html(body) if body_type == "html" else body

        # Try sending email with fallback chain
        errors = []
        
        try:
            async with get_async_session_context() as session:
                email_service = EmailService(session)

                # EmailService automatically routes to Outlook or SendGrid based on config
                try:
                    result = await email_service.send_email(
                        to_email=recipient_email,
                        subject=subject,
                        html_content=html_content,
                        text_content=text_content,
                        template_type="workflow_notification",
                        attachments=[],
                        from_user_id=from_user_id  # Send on behalf of user if provided
                    )
                    
                    provider = "outlook" if email_service.azure_email_enabled else "sendgrid"
                    send_mode_result = result.get("send_mode", send_mode)
                    
                    logger.info(
                        f"✅ Email sent successfully | provider={provider} | mode={send_mode_result}",
                        extra={
                            "recipient": recipient_email,
                            "message_id": result.get("message_id"),
                            "provider": provider,
                            "send_mode": send_mode_result,
                            "from_user_id": str(from_user_id) if from_user_id else None
                        }
                    )
                    
                    return {
                        "sent": True,
                        "channel": "email",
                        "provider": provider,
                        "recipient": recipient_email,
                        "message_id": result.get("message_id"),
                        "fallback_used": False,
                        "send_mode": send_mode_result,
                        "from_user_id": str(from_user_id) if from_user_id else None
                    }
                    
                except Exception as email_error:
                    error_msg = str(email_error)
                    error_type = type(email_error).__name__
                    
                    logger.warning(
                        f"⚠️ Email sending failed: {error_msg}",
                        extra={
                            "error": error_msg,
                            "error_type": error_type,
                            "recipient": recipient_email
                        }
                    )
                    
                    errors.append({
                        "method": "email",
                        "error": error_msg,
                        "error_type": error_type
                    })
                    
                    # Try ultimate fallback: in-app notification
                    logger.info("📱 Falling back to in-app notification")
                    return await self._fallback_to_in_app_notification(
                        input, recipient_email, subject, body, error_msg
                    )

        except Exception as outer_error:
            logger.error(
                f"❌ Unexpected error in email sending: {str(outer_error)}",
                extra={"error": str(outer_error), "error_type": type(outer_error).__name__},
                exc_info=True
            )
            
            # Ultimate fallback: Create in-app notification
            return await self._fallback_to_in_app_notification(
                input, recipient_email, subject, body, str(outer_error)
            )

    async def _fallback_to_in_app_notification(
        self,
        input: AgentExecutionInput,
        recipient_email: str,
        subject: str,
        body: str,
        error_message: str
    ) -> dict:
        """
        Ultimate fallback: Create in-app notification when email fails.
        
        Tries to find user by email and create notification.
        """
        logger.warning(
            f"⚠️ Email sending failed, falling back to in-app notification",
            extra={
                "recipient_email": recipient_email,
                "error": error_message
            }
        )
        
        try:
            from core_platform.services.notification_service import NotificationService
            from core_platform.repositories import UserRepository

            async with get_async_session_context() as session:
                # Try to find user by email
                user_repo = UserRepository(session)
                user = await user_repo.get_by_email(recipient_email)
                
                if user:
                    # Create in-app notification
                    notification_service = NotificationService(session)
                    
                    # Strip HTML for in-app display
                    clean_body = self._strip_html(body)
                    
                    await notification_service.create_notification(
                        user_id=user.id,
                        notification_type="system_alert",
                        title=f"📧 {subject}",
                        message=f"{clean_body}\n\n(Note: Email delivery failed, showing as in-app notification)",
                        priority="high",
                        metadata={
                            "entity_type": input.entity_type,
                            "entity_id": str(input.entity_id) if input.entity_id else None,
                            "workflow_step": input.step_id,
                            "fallback_from": "email"
                        }
                    )
                    
                    logger.info(
                        f"✅ Fallback notification created for user",
                        extra={"user_id": str(user.id), "email": recipient_email}
                    )
                    
                    return {
                        "sent": True,
                        "channel": "in_app",
                        "recipient": recipient_email,
                        "user_id": str(user.id),
                        "fallback_used": True,
                        "primary_error": error_message,
                        "note": "Email failed, delivered as in-app notification"
                    }
                else:
                    logger.error(
                        f"❌ Cannot create fallback notification: user not found by email",
                        extra={"email": recipient_email}
                    )
                    
                    return {
                        "sent": False,
                        "channel": "none",
                        "recipient": recipient_email,
                        "error": f"Email failed and user not found for fallback: {error_message}",
                        "fallback_used": True
                    }
                    
        except Exception as fallback_error:
            logger.error(
                f"❌ Fallback notification also failed: {str(fallback_error)}",
                extra={"error": str(fallback_error)},
                exc_info=True
            )
            
            return {
                "sent": False,
                "channel": "none",
                "recipient": recipient_email,
                "error": f"Email and fallback notification both failed: {error_message}",
                "fallback_error": str(fallback_error),
                "fallback_used": True
            }

    def _strip_html(self, html: str) -> str:
        """Strip HTML tags for plain text version"""
        # Remove HTML tags
        text = re.sub(r'<[^>]+>', '', html)
        # Decode HTML entities
        text = text.replace('&nbsp;', ' ')
        text = text.replace('&lt;', '<')
        text = text.replace('&gt;', '>')
        text = text.replace('&amp;', '&')
        # Clean up whitespace
        text = ' '.join(text.split())
        return text

    def _escape_html(self, text: str) -> str:
        """Escape HTML special characters"""
        text = text.replace('&', '&amp;')
        text = text.replace('<', '&lt;')
        text = text.replace('>', '&gt;')
        text = text.replace('"', '&quot;')
        text = text.replace("'", '&#39;')
        return text

    async def _send_escalation(self, input: AgentExecutionInput) -> dict:
        """
        Send escalation/reminder notification.
        
        Escalations are high-priority and sent via multiple channels if possible:
        - Email (if recipient_email provided)
        - In-app notification (always)
        """
        recipient_id = input.inputs.get("recipient_id")
        recipient_email = input.inputs.get("recipient_email")
        title = input.inputs.get("title") or input.inputs.get("subject", "⚠️ Escalation")
        message = input.inputs.get("message") or input.inputs.get("body", "Action required")

        # Resolve templates
        recipient_id = self._resolve_template(recipient_id, input.context)
        recipient_email = self._resolve_template(recipient_email, input.context)
        title = self._resolve_template(title, input.context) or "⚠️ Escalation"
        message = self._resolve_template(message, input.context) or "Action required"

        channels_used = []
        
        # Try to send via email if email provided
        if recipient_email:
            logger.info(f"📧 Sending escalation email to {recipient_email}")
            email_input = AgentExecutionInput(
                step_type=input.step_type,
                agent_type=input.agent_type,
                step_id=input.step_id,
                inputs={
                    "operation": "send_email",
                    "recipient_email": recipient_email,
                    "subject": title,
                    "body": f"<div style='padding: 20px; border-left: 4px solid #ff6b6b;'>"
                           f"<h3 style='color: #ff6b6b; margin-top: 0;'>⚠️ {title}</h3>"
                           f"<p>{message}</p>"
                           f"<p style='color: #666; font-size: 12px;'>This is an escalation notification. Please take action promptly.</p>"
                           f"</div>",
                    "body_type": "html"
                },
                context=input.context,
                entity_type=input.entity_type,
                entity_id=input.entity_id,
                workspace_id=input.workspace_id,
                account_id=input.account_id
            )
            
            try:
                email_result = await self._send_email(email_input)
                if email_result.get("sent"):
                    channels_used.append(email_result.get("channel", "email"))
            except Exception as e:
                logger.warning(f"Failed to send escalation email: {str(e)}")
        
        # Always create in-app notification for escalations
        if recipient_id:
            logger.info(f"📱 Creating escalation in-app notification")
            async with get_async_session_context() as session:
                from core_platform.services.notification_service import NotificationService
                service = NotificationService(session)

                try:
                    await service.create_notification(
                        user_id=UUID(recipient_id),
                        notification_type="escalation",
                        title=title,
                        message=message,
                        priority="urgent",
                        metadata={
                            "entity_type": input.entity_type,
                            "entity_id": str(input.entity_id) if input.entity_id else None,
                            "workflow_step": input.step_id,
                            "escalation": True
                        }
                    )
                    channels_used.append("in_app")
                except Exception as e:
                    logger.error(f"Failed to create in-app escalation: {str(e)}")

        logger.info(f"✅ Escalation sent via {len(channels_used)} channel(s): {', '.join(channels_used)}")

        return {
            "sent": len(channels_used) > 0,
            "channels": channels_used,
            "count": len(channels_used),
            "notification_type": "escalation"
        }

    async def _notify_users(self, input: AgentExecutionInput) -> dict:
        """Notify multiple users"""
        from core_platform.services.notification_service import NotificationService

        async with get_async_session_context() as session:
            service = NotificationService(session)

            recipients = input.inputs.get("recipients", [])
            title = input.inputs.get("title", "Notification")
            message = input.inputs.get("message", "")
            notification_type = input.inputs.get("notification_type", "system_alert")

            # Resolve templates
            title = self._resolve_template(title, input.context) or "Notification"
            message = self._resolve_template(message, input.context) or ""

            sent_count = 0
            for recipient_id in recipients:
                try:
                    await service.create_notification(
                        user_id=UUID(recipient_id),
                        notification_type=notification_type,
                        title=title,
                        message=message,
                        metadata={
                            "entity_type": input.entity_type,
                            "entity_id": str(input.entity_id) if input.entity_id else None,
                            "workflow_step": input.step_id,
                            "bulk_notification": True
                        }
                    )
                    sent_count += 1
                except Exception as e:
                    logger.warning(f"Failed to notify {recipient_id}: {str(e)}")

            logger.info(f"📧 Notified {sent_count}/{len(recipients)} user(s)")

            return {
                "sent": True,
                "count": sent_count,
                "total_recipients": len(recipients)
            }

    def _resolve_template(self, value: Optional[str], context: dict) -> Optional[str]:
        """
        Resolve template variables in string.

        Example:
            "{{entity.submitted_by}}" → actual UUID
            "{{entity.name}}" → actual name
        """
        if not value or not isinstance(value, str):
            return value

        # Simple template resolution
        if "{{" not in value:
            return value

        # Replace {{entity.field}} with actual value
        import re

        def replacer(match):
            var_path = match.group(1).strip()
            parts = var_path.split(".")

            current = context
            for part in parts:
                if isinstance(current, dict):
                    current = current.get(part)
                else:
                    current = getattr(current, part, None)

                if current is None:
                    return match.group(0)  # Return original if not found

            return str(current)

        return re.sub(r'\{\{([^}]+)\}\}', replacer, value)

