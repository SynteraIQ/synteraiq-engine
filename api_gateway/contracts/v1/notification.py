"""
Notification API contracts (request/response DTOs).
"""
from datetime import datetime
from typing import Optional, Dict, Any, List
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict


class NotificationCreate(BaseModel):
    """Request model for creating a notification."""
    
    user_id: UUID = Field(..., description="User ID to send notification to")
    type: str = Field(..., description="Notification type: info, success, warning, error, etc.")
    title: str = Field(..., min_length=1, max_length=255, description="Notification title")
    message: str = Field(..., min_length=1, description="Notification message")
    category: Optional[str] = Field(None, max_length=50, description="Category: workflow, approval, chat, etc.")
    priority: str = Field("normal", description="Priority: low, normal, high, urgent")
    extra_data: Optional[Dict[str, Any]] = Field(None, description="Additional metadata")
    expires_at: Optional[datetime] = Field(None, description="Expiration datetime")


class NotificationBulkCreate(BaseModel):
    """Request model for creating notifications for multiple users."""
    
    user_ids: List[UUID] = Field(..., min_items=1, description="List of user IDs")
    type: str = Field(..., description="Notification type")
    title: str = Field(..., min_length=1, max_length=255, description="Notification title")
    message: str = Field(..., min_length=1, description="Notification message")
    category: Optional[str] = Field(None, max_length=50, description="Category")
    priority: str = Field("normal", description="Priority level")
    extra_data: Optional[Dict[str, Any]] = Field(None, description="Additional metadata")


class NotificationResponse(BaseModel):
    """Response model for a notification."""
    
    model_config = ConfigDict(from_attributes=True)
    
    id: UUID = Field(..., description="Notification ID")
    user_id: UUID = Field(..., description="User ID")
    type: str = Field(..., description="Notification type")
    title: str = Field(..., description="Notification title")
    message: str = Field(..., description="Notification message")
    category: Optional[str] = Field(None, description="Category")
    priority: str = Field(..., description="Priority level")
    extra_data: Optional[Dict[str, Any]] = Field(None, description="Additional metadata")
    read: bool = Field(..., description="Whether notification is read")
    read_at: Optional[datetime] = Field(None, description="When notification was read")
    expires_at: Optional[datetime] = Field(None, description="Expiration datetime")
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")


class NotificationListResponse(BaseModel):
    """Response model for list of notifications."""
    
    notifications: List[NotificationResponse] = Field(..., description="List of notifications")
    total: int = Field(..., description="Total count")
    unread_count: int = Field(..., description="Count of unread notifications")
    page: int = Field(..., description="Current page")
    page_size: int = Field(..., description="Page size")


class NotificationMarkReadRequest(BaseModel):
    """Request model for marking notification as read."""
    
    notification_ids: Optional[List[UUID]] = Field(None, description="List of notification IDs to mark as read")
    mark_all: bool = Field(False, description="Mark all notifications as read")


class NotificationMarkReadResponse(BaseModel):
    """Response model for mark as read operation."""
    
    success: bool = Field(..., description="Whether operation was successful")
    count: int = Field(..., description="Number of notifications marked as read")


class NotificationDeleteRequest(BaseModel):
    """Request model for deleting notifications."""
    
    notification_ids: Optional[List[UUID]] = Field(None, description="List of notification IDs to delete")
    delete_all_read: bool = Field(False, description="Delete all read notifications")


class NotificationDeleteResponse(BaseModel):
    """Response model for delete operation."""
    
    success: bool = Field(..., description="Whether operation was successful")
    count: int = Field(..., description="Number of notifications deleted")


class NotificationStatsResponse(BaseModel):
    """Response model for notification statistics."""
    
    total: int = Field(..., description="Total notifications")
    unread: int = Field(..., description="Unread notifications")
    by_type: Dict[str, int] = Field(..., description="Count by notification type")
    by_category: Dict[str, int] = Field(..., description="Count by category")
    by_priority: Dict[str, int] = Field(..., description="Count by priority")


class WebSocketMessage(BaseModel):
    """WebSocket message format."""

    type: str = Field(..., description="Message type: notification, connection, heartbeat, etc.")
    notification: Optional[Dict[str, Any]] = Field(None, description="Notification payload")
    timestamp: str = Field(..., description="Timestamp")
    user_id: Optional[str] = Field(None, description="User ID")
    status: Optional[str] = Field(None, description="Status for connection messages")
    extra_data: Optional[Dict[str, Any]] = Field(None, description="Additional metadata")


# ============================================================================
# User Notification Preferences
# ============================================================================

class NotificationPreferencesResponse(BaseModel):
    """Response model for user notification preferences."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID = Field(..., description="Preferences ID")
    user_id: UUID = Field(..., description="User ID")
    notifications_enabled: bool = Field(..., description="Master toggle for all notifications")
    email_enabled: bool = Field(..., description="Email notifications enabled")
    in_app_enabled: bool = Field(..., description="In-app notifications enabled")
    teams_enabled: bool = Field(..., description="Teams notifications enabled")
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")


class NotificationPreferencesUpdate(BaseModel):
    """Request model for updating notification preferences."""

    notifications_enabled: Optional[bool] = Field(None, description="Master toggle for all notifications")
    email_enabled: Optional[bool] = Field(None, description="Email notifications enabled")
    in_app_enabled: Optional[bool] = Field(None, description="In-app notifications enabled")
    teams_enabled: Optional[bool] = Field(None, description="Teams notifications enabled")

