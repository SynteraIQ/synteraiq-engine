"""
Workflow tools for core API functionality.

Tools that integrate with core API services like notifications.
"""
import logging
from typing import Optional, Dict, Any, List
from uuid import UUID
from datetime import datetime
from pydantic import BaseModel, Field

from flow.tools.base import BaseTool, ToolCategory
from flow.tools.registry import register_tool

from core_platform.services.notification_service import NotificationService
from core_platform.db.async_session import AsyncSessionLocal

logger = logging.getLogger(__name__)


@register_tool("send_notification")
class SendNotificationTool(BaseTool):
    """
    Send notification to a user.
    
    Integrates with the notification service to send real-time
    notifications to users.
    """
    
    name = "send_notification"
    description = "Send notification to a user"
    category = ToolCategory.NOTIFICATION
    
    class Input(BaseModel):
        user_id: str = Field(..., description="User ID to send notification to")
        type: str = Field(..., description="Notification type: info, success, warning, error")
        title: str = Field(..., description="Notification title")
        message: str = Field(..., description="Notification message")
        category: Optional[str] = Field(None, description="Category: workflow, approval, chat, etc.")
        priority: str = Field(default="normal", description="Priority: low, normal, high, urgent")
        extra_data: Optional[Dict[str, Any]] = Field(default=None, description="Additional metadata")
        
    class Output(BaseModel):
        notification_id: str = Field(..., description="Created notification ID")
        success: bool = Field(..., description="Whether notification was sent successfully")
        sent_at: str = Field(..., description="Timestamp when notification was sent")
        
    async def execute(self, inputs: Input) -> Output:
        """Send notification via notification service."""
        try:
            async with AsyncSessionLocal() as session:
                # Create notification service (no current_user_id needed for system notifications)
                service = NotificationService(session=session, current_user_id=None)
                
                # Convert user_id string to UUID
                user_uuid = UUID(inputs.user_id)
                
                # Create notification
                notification = await service.create_notification(
                    user_id=user_uuid,
                    notification_type=inputs.type,
                    title=inputs.title,
                    message=inputs.message,
                    category=inputs.category,
                    priority=inputs.priority,
                    metadata=inputs.extra_data,
                    send_realtime=True  # Send via WebSocket if user is connected
                )
                
                self.logger.info(
                    f"Sent notification '{inputs.title}' to user {inputs.user_id}"
                )
                
                return self.Output(
                    notification_id=str(notification.id),
                    success=True,
                    sent_at=notification.created_at.isoformat()
                )
                
        except Exception as e:
            self.logger.error(f"Failed to send notification: {e}")
            raise


@register_tool("send_bulk_notification")
class SendBulkNotificationTool(BaseTool):
    """
    Send notification to multiple users at once.
    
    Efficiently sends the same notification to multiple users.
    """
    
    name = "send_bulk_notification"
    description = "Send notification to multiple users"
    category = ToolCategory.NOTIFICATION
    
    class Input(BaseModel):
        user_ids: List[str] = Field(..., description="List of user IDs")
        type: str = Field(..., description="Notification type: info, success, warning, error")
        title: str = Field(..., description="Notification title")
        message: str = Field(..., description="Notification message")
        category: Optional[str] = Field(None, description="Category")
        priority: str = Field(default="normal", description="Priority level")
        extra_data: Optional[Dict[str, Any]] = Field(default=None, description="Additional metadata")
        
    class Output(BaseModel):
        notification_ids: List[str] = Field(..., description="Created notification IDs")
        success_count: int = Field(..., description="Number of successful sends")
        total_count: int = Field(..., description="Total users")
        
    async def execute(self, inputs: Input) -> Output:
        """Send bulk notifications."""
        notification_ids = []
        
        try:
            async with AsyncSessionLocal() as session:
                service = NotificationService(session=session, current_user_id=None)
                
                # Convert user_ids to UUIDs
                user_uuids = [UUID(uid) for uid in inputs.user_ids]
                
                # Create notification for each user
                for user_uuid in user_uuids:
                    try:
                        notification = await service.create_notification(
                            user_id=user_uuid,
                            notification_type=inputs.type,
                            title=inputs.title,
                            message=inputs.message,
                            category=inputs.category,
                            priority=inputs.priority,
                            metadata=inputs.extra_data,
                            send_realtime=True
                        )
                        notification_ids.append(str(notification.id))
                        
                    except Exception as e:
                        self.logger.warning(
                            f"Failed to send notification to user {user_uuid}: {e}"
                        )
                
                self.logger.info(
                    f"Sent bulk notification '{inputs.title}' to "
                    f"{len(notification_ids)}/{len(inputs.user_ids)} users"
                )
                
                return self.Output(
                    notification_ids=notification_ids,
                    success_count=len(notification_ids),
                    total_count=len(inputs.user_ids)
                )
                
        except Exception as e:
            self.logger.error(f"Failed to send bulk notifications: {e}")
            raise

