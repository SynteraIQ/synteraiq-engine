"""
Notification Agent - Minimal Autonomous Agent

Handles all notification operations:
- send_notification: Create in-app notification
- send_email: Send email notification
- send_escalation: Send escalation/reminder
- notify_users: Notify multiple users

Self-configuring based on operation type.
Works with NotificationService.
"""

from uuid import UUID
from typing import Optional, Dict, Any, List
import logging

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
        return "Generic Notification Agent"

    @property
    def description(self) -> str:
        return "Minimal autonomous agent for notifications (in-app, email, escalation)"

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
                    "description": "Recipient user ID"
                },
                "recipients": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Multiple recipient IDs"
                },
                "title": {
                    "type": "string",
                    "description": "Notification title"
                },
                "message": {
                    "type": "string",
                    "description": "Notification message"
                },
                "notification_type": {
                    "type": "string",
                    "description": "Type: approval_request, system_alert, etc."
                },
                "priority": {
                    "type": "string",
                    "enum": ["low", "medium", "high", "urgent"],
                    "description": "Notification priority"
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
                "count": {"type": "integer"}
            }
        }

    async def execute(self, input: AgentExecutionInput) -> AgentExecutionResult:
        """
        Execute notification operation autonomously.
        """
        try:
            operation = input.inputs.get("operation", "send_notification")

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
        from core_platform.services.core.notification_service import NotificationService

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
            title = self._resolve_template(title, input.context)
            message = self._resolve_template(message, input.context)

            if not recipient_id_str:
                raise ValueError("recipient_id is required")

            # Create notification
            await service.create_notification(
                user_id=UUID(recipient_id_str),
                title=title,
                message=message,
                notification_type=notification_type,
                entity_type=input.entity_type,
                entity_id=input.entity_id,
                priority=priority
            )

            logger.info(f"📧 Notification sent to {recipient_id_str}")

            return {
                "sent": True,
                "recipient_id": recipient_id_str,
                "notification_type": notification_type
            }

    async def _send_email(self, input: AgentExecutionInput) -> dict:
        """Send email notification"""
        # TODO: Implement email service integration
        # For now, create in-app notification

        logger.info("Email notifications not yet implemented, creating in-app notification instead")

        return await self._send_notification(input)

    async def _send_escalation(self, input: AgentExecutionInput) -> dict:
        """Send escalation/reminder notification"""
        # Escalation is a high-priority notification
        async with get_async_session_context() as session:
            from core_platform.services.core.notification_service import NotificationService
            service = NotificationService(session)

            recipient_id_str = input.inputs.get("recipient_id")
            title = input.inputs.get("title", "⚠️ Escalation")
            message = input.inputs.get("message", "Action required")

            # Resolve templates
            recipient_id_str = self._resolve_template(recipient_id_str, input.context)
            title = self._resolve_template(title, input.context)
            message = self._resolve_template(message, input.context)

            await service.create_notification(
                user_id=UUID(recipient_id_str),
                title=title,
                message=message,
                notification_type="escalation",
                entity_type=input.entity_type,
                entity_id=input.entity_id,
                priority="high"
            )

            logger.info(f"⚠️ Escalation sent to {recipient_id_str}")

            return {
                "sent": True,
                "recipient_id": recipient_id_str,
                "notification_type": "escalation"
            }

    async def _notify_users(self, input: AgentExecutionInput) -> dict:
        """Notify multiple users"""
        from core_platform.services.core.notification_service import NotificationService

        async with get_async_session_context() as session:
            service = NotificationService(session)

            recipients = input.inputs.get("recipients", [])
            title = input.inputs.get("title", "Notification")
            message = input.inputs.get("message", "")
            notification_type = input.inputs.get("notification_type", "system_alert")

            # Resolve templates
            title = self._resolve_template(title, input.context)
            message = self._resolve_template(message, input.context)

            sent_count = 0
            for recipient_id in recipients:
                try:
                    await service.create_notification(
                        user_id=UUID(recipient_id),
                        title=title,
                        message=message,
                        notification_type=notification_type,
                        entity_type=input.entity_type,
                        entity_id=input.entity_id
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

