"""
Notification Agent

Sends notifications via various channels (email, in-app, Slack, etc.)
"""

from typing import Dict, Any
import logging

from flow.agents.base_agent import BaseAgent
from flow.temporal.models import AgentExecutionInput, AgentExecutionResult

logger = logging.getLogger(__name__)


class NotificationAgent(BaseAgent):
    """
    General notification agent.
    
    Sends notifications via configured channels:
    - In-app notifications
    - Email (via email_agent)
    - Slack/Teams (if configured)
    """
    
    @property
    def agent_id(self) -> str:
        return "notification_agent"
    
    @property
    def name(self) -> str:
        return "Notification Agent"
    
    @property
    def description(self) -> str:
        return "Send notifications to users via multiple channels"
    
    @property
    def input_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "required": ["recipients", "message"],
            "properties": {
                "recipients": {
                    "type": "array",
                    "items": {"type": "string"},
                    "minItems": 1,
                    "description": "List of user IDs or emails"
                },
                "message": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": 5000,
                    "description": "Notification message"
                },
                "title": {
                    "type": "string",
                    "maxLength": 200,
                    "description": "Notification title"
                },
                "channels": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "enum": ["in_app", "email", "slack", "teams"]
                    },
                    "default": ["in_app"],
                    "description": "Channels to send notification"
                },
                "priority": {
                    "type": "string",
                    "enum": ["low", "normal", "high", "urgent"],
                    "default": "normal"
                }
            }
        }
    
    @property
    def output_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "sent": {
                    "type": "boolean",
                    "description": "Whether notification was sent successfully"
                },
                "channels_sent": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Channels successfully sent to"
                },
                "recipient_count": {
                    "type": "integer",
                    "description": "Number of recipients notified"
                },
                "sent_at": {
                    "type": "string",
                    "format": "date-time"
                }
            }
        }
    
    async def execute(self, input: AgentExecutionInput) -> AgentExecutionResult:
        """Send notification to recipients"""
        try:
            from datetime import datetime
            from core_platform.db.async_session import get_async_session
            
            recipients = input.inputs.get("recipients", [])
            message = input.inputs.get("message")
            title = input.inputs.get("title", "Workflow Notification")
            channels = input.inputs.get("channels", ["in_app"])
            
            logger.info(
                f"Sending notifications",
                extra={
                    "step_id": input.step_id,
                    "recipient_count": len(recipients),
                    "channels": channels
                }
            )
            
            channels_sent = []
            
            # TODO: Implement notification sending
            
            return AgentExecutionResult(
                success=True,
                outputs={
                    "sent": len(channels_sent) > 0,
                    "channels_sent": channels_sent,
                    "recipient_count": len(recipients),
                    "sent_at": datetime.now().isoformat()
                },
                error=None,
                metadata={
                    "channels": channels,
                    "priority": input.inputs.get("priority", "normal")
                }
            )
            
        except Exception as e:
            logger.error(
                f"Notification failed",
                extra={"step_id": input.step_id, "error": str(e)},
                exc_info=True
            )
            
            return AgentExecutionResult(
                success=False,
                outputs={},
                error=str(e),
                metadata={}
            )

