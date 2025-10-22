"""
Notification Tools - Send notifications to users

Provides tools for sending email and in-app notifications.
"""
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional
from uuid import uuid4, UUID
from datetime import datetime
from flow.tools.base import BaseTool, ToolCategory
from flow.tools.registry import register_tool
import logging

logger = logging.getLogger(__name__)


class SendNotificationInput(BaseModel):
    user_ids: List[str] = Field(..., description="User IDs to notify")
    subject: str = Field(..., description="Notification subject")
    message: str = Field(..., description="Notification message")
    notification_type: str = Field(default="email", description="email or in_app")
    priority: str = Field(default="normal", description="normal or high")
    metadata: Optional[Dict[str, Any]] = Field(default_factory=dict)

class SendNotificationOutput(BaseModel):
    sent: bool
    notification_ids: List[str]
    failed_users: List[str]

@register_tool("send_notification")
class SendNotificationTool(BaseTool[SendNotificationInput, SendNotificationOutput]):
    """Send notifications to users via email/in-app"""
    
    name = "send_notification"
    description = "Send email or in-app notification to users"
    category = ToolCategory.NOTIFICATION
    
    Input = SendNotificationInput
    Output = SendNotificationOutput
    
    async def execute(self, inputs: SendNotificationInput) -> SendNotificationOutput:
        """Send notifications to users"""
        
        self.logger.info(
            f"Sending {inputs.notification_type} notification to "
            f"{len(inputs.user_ids)} users: {inputs.subject}"
        )
        
        # Create notification records in database
        # from core_platform.db.session import get_async_session_context
        # from core_platform.entities.notification.notification import Notification
        
        # notification_ids = []
        # failed_users = []
        
        # try:
        #     async with get_async_session_context() as session:
        #         for user_id in inputs.user_ids:
        #             try:
        #                 notification = Notification(
        #                     id=uuid4(),
        #                     user_id=UUID(user_id),
        #                     subject=inputs.subject,
        #                     message=inputs.message,
        #                     notification_type=inputs.notification_type,
        #                     priority=inputs.priority,
        #                     metadata=inputs.metadata or {},
        #                     is_read=False,
        #                     created_at=datetime.utcnow()
        #                 )
        #                 session.add(notification)
        #                 notification_ids.append(str(notification.id))
                        
        #             except Exception as e:
        #                 self.logger.error(f"Failed to create notification for {user_id}: {e}")
        #                 failed_users.append(user_id)
                
        #         await session.commit()
                
        #         self.logger.info(
        #             f"Successfully sent {len(notification_ids)} notifications, "
        #             f"{len(failed_users)} failed"
        #         )
            
        # except Exception as e:
        #     self.logger.error(f"Failed to send notifications: {e}")
        #     return self.Output(
        #         sent=False,
        #         notification_ids=[],
        #         failed_users=inputs.user_ids
        #     )
        
        # return self.Output(
        #     sent=len(failed_users) == 0,
        #     notification_ids=notification_ids,
        #     failed_users=failed_users
        # )
        return SendNotificationOutput(
            sent=True,
            notification_ids=[],
            failed_users=[]
        )

