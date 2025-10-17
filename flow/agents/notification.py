"""
Notification agent for sending notifications in workflows.
"""
from typing import Dict, Any, Optional, List
from datetime import datetime, timezone
import asyncio

from .base import BaseStepAgent, StepConfig, StepResult, ExecutionContext, StepStatus
from .registry import AgentRegistry


@AgentRegistry.register("notification")
@AgentRegistry.register("notification_agent")  # Alias
@AgentRegistry.register("email_notification")  # Email alias
class NotificationAgent(BaseStepAgent):
    """
    Agent that handles sending notifications.
    
    Supports multiple channels: email, SMS, webhook, in-app.
    """
    
    async def execute(
        self,
        config: StepConfig,
        context: ExecutionContext
    ) -> StepResult:
        """
        Send notifications based on configuration.
        
        Args:
            config: Step configuration with notification details
            context: Execution context
            
        Returns:
            StepResult with notification status
        """
        # Get notification configuration
        template = config.inputs.get("template", "default")
        recipients = config.inputs.get("recipients", [])
        channel = config.inputs.get("channel", "email")
        subject = config.inputs.get("subject", "Workflow Notification")
        
        # If no recipients specified, try to get from context
        if not recipients:
            recipients = context.get("notification_recipients", [])
        
        self.logger.info(
            f"Sending {channel} notification to {len(recipients)} recipients",
            extra={
                "template": template,
                "channel": channel,
                "recipients_count": len(recipients)
            }
        )
        
        # Build notification content from context
        notification_data = self._build_notification_data(config, context)
        
        # Send notifications (simulated for now)
        sent_notifications = []
        failed_notifications = []
        
        for recipient in recipients:
            try:
                await self._send_notification(
                    recipient,
                    channel,
                    template,
                    subject,
                    notification_data
                )
                sent_notifications.append({
                    "recipient": recipient,
                    "channel": channel,
                    "status": "sent",
                    "timestamp": datetime.now(timezone.utc).isoformat()
                })
            except Exception as e:
                self.logger.error(f"Failed to send notification to {recipient}: {e}")
                failed_notifications.append({
                    "recipient": recipient,
                    "channel": channel,
                    "status": "failed",
                    "error": str(e)
                })
        
        # Return result
        if failed_notifications:
            return StepResult.error(
                config.id,
                f"Failed to send {len(failed_notifications)} notifications",
                {
                    "sent": sent_notifications,
                    "failed": failed_notifications,
                    "total_recipients": len(recipients)
                }
            )
        
        return StepResult.success(
            config.id,
            {
                "notifications_sent": len(sent_notifications),
                "channel": channel,
                "template": template,
                "details": sent_notifications
            }
        )
    
    def _build_notification_data(
        self,
        config: StepConfig,
        context: ExecutionContext
    ) -> Dict[str, Any]:
        """
        Build notification data from context.
        
        Args:
            config: Step configuration
            context: Execution context
            
        Returns:
            Dictionary of notification data
        """
        # Start with basic context data
        data = {
            "workflow_run_id": context.workflow_run_id,
            "account_id": context.account_id,
            "user_id": context.user_id,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        
        # Add specific fields based on template
        template = config.inputs.get("template", "default")
        
        if template == "approval_request":
            data.update({
                "amount": context.get("amount", 0),
                "currency": context.get("currency", "INR"),
                "department": context.get("department", "Unknown"),
                "project_name": context.get("project_name", "Unnamed Project"),
                "requester": context.get("requester_name", "Unknown")
            })
        elif template == "approval_complete":
            data.update({
                "approval_status": context.get("approval_status", "pending"),
                "approved_by": context.get("approved_by", []),
                "completion_date": datetime.now(timezone.utc).isoformat()
            })
        
        # Add any custom data from config
        if "notification_data" in config.inputs:
            data.update(config.inputs["notification_data"])
        
        return data
    
    async def _send_notification(
        self,
        recipient: str,
        channel: str,
        template: str,
        subject: str,
        data: Dict[str, Any]
    ):
        """
        Send a single notification.
        
        Args:
            recipient: Recipient identifier (email, phone, user_id)
            channel: Notification channel
            template: Template name
            subject: Notification subject
            data: Notification data
        """
        # Simulate sending delay
        await asyncio.sleep(0.05)
        
        # In production, this would integrate with notification services:
        # - Email: SendGrid, AWS SES
        # - SMS: Twilio, AWS SNS
        # - Webhook: HTTP POST
        # - In-app: Push to message queue
        
        self.logger.debug(
            f"Sent {channel} notification to {recipient}",
            extra={
                "template": template,
                "subject": subject
            }
        )