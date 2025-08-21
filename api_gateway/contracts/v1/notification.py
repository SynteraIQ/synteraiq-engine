"""Notification contracts for API v1"""

from __future__ import annotations
from uuid import UUID
from datetime import datetime
from typing import Optional, List, Dict, Literal, Any
from pydantic import BaseModel, Field, field_validator, EmailStr
from .base import BaseRequest, BaseResponse, PaginatedResponse

# ---------- Notification Enums ----------

NotificationType = Literal[
    "info", "success", "warning", "error", "alert",
    "task", "mention", "approval", "system", "announcement"
]

NotificationChannel = Literal[
    "in_app", "email", "sms", "push", "webhook", "slack", "teams"
]

NotificationPriority = Literal["low", "normal", "high", "urgent"]

NotificationStatus = Literal["pending", "sent", "delivered", "read", "failed", "expired"]

NotificationCategory = Literal[
    "account", "workspace", "workflow", "finance", 
    "security", "system", "marketing", "general"
]

# ---------- Notification Models ----------

class NotificationRead(BaseModel):
    """Notification response model"""
    id: UUID
    type: NotificationType
    category: NotificationCategory
    priority: NotificationPriority
    status: NotificationStatus
    
    # Content
    title: str
    message: str
    detailed_message: Optional[str] = None
    
    # Actions
    action_url: Optional[str] = None
    action_label: Optional[str] = None
    actions: List[NotificationAction] = Field(default_factory=list)
    
    # Metadata
    metadata: Dict[str, Any] = Field(default_factory=dict)
    tags: List[str] = Field(default_factory=list)
    
    # Relations
    user_id: UUID
    workspace_id: Optional[UUID] = None
    entity_type: Optional[str] = None
    entity_id: Optional[UUID] = None
    
    # Tracking
    sent_at: Optional[datetime] = None
    delivered_at: Optional[datetime] = None
    read_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    
    # Timestamps
    created_at: datetime
    updated_at: datetime

class NotificationAction(BaseModel):
    """Action button for notifications"""
    label: str = Field(..., max_length=50)
    url: Optional[str] = None
    action_type: Literal["link", "api_call", "dismiss"] = "link"
    style: Literal["primary", "secondary", "danger", "success"] = "secondary"
    api_endpoint: Optional[str] = None
    api_method: Optional[str] = None
    api_payload: Optional[Dict] = None

# ---------- Send Notification Contracts ----------

class SendNotificationRequest(BaseRequest):
    """Request to send a notification"""
    # Recipients
    user_ids: Optional[List[UUID]] = Field(None, max_items=1000)
    user_emails: Optional[List[EmailStr]] = Field(None, max_items=1000)
    workspace_id: Optional[UUID] = None  # Send to all workspace members
    broadcast: bool = Field(False)  # Send to all users (admin only)
    
    # Content
    type: NotificationType = Field(NotificationType.INFO)
    category: NotificationCategory = Field(NotificationCategory.GENERAL)
    priority: NotificationPriority = Field(NotificationPriority.NORMAL)
    
    title: str = Field(..., min_length=1, max_length=200)
    message: str = Field(..., min_length=1, max_length=1000)
    detailed_message: Optional[str] = Field(None, max_length=5000)
    
    # Channels
    channels: List[NotificationChannel] = Field(
        default_factory=lambda: ["in_app"],
        min_items=1
    )
    
    # Actions
    action_url: Optional[str] = Field(None, max_length=500)
    action_label: Optional[str] = Field(None, max_length=50)
    actions: List[NotificationAction] = Field(default_factory=list, max_items=3)
    
    # Options
    schedule_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    deduplication_key: Optional[str] = Field(None, max_length=128)
    
    # Context
    entity_type: Optional[str] = Field(None, max_length=50)
    entity_id: Optional[UUID] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    tags: List[str] = Field(default_factory=list, max_items=10)
    
    @field_validator('user_ids', 'user_emails', 'workspace_id', 'broadcast')
    @classmethod
    def validate_recipients(cls, v, info):
        """Ensure at least one recipient is specified"""
        values = info.data
        has_recipients = (
            values.get('user_ids') or 
            values.get('user_emails') or 
            values.get('workspace_id') or 
            values.get('broadcast')
        )
        if not has_recipients and v is None:
            raise ValueError("At least one recipient must be specified")
        return v
    
    @field_validator('expires_at')
    @classmethod
    def validate_expiry(cls, v: Optional[datetime], info) -> Optional[datetime]:
        """Validate expiry is after schedule time"""
        if v and 'schedule_at' in info.data:
            schedule_at = info.data['schedule_at']
            if schedule_at and v <= schedule_at:
                raise ValueError("Expiry must be after scheduled time")
        return v

class SendNotificationResponse(BaseResponse):
    """Response after sending notification"""
    notification_ids: List[UUID] = Field(default_factory=list)
    sent_count: int
    failed_count: int = 0
    failed_recipients: List[str] = Field(default_factory=list)
    scheduled: bool = False
    schedule_at: Optional[datetime] = None

# ---------- Notification Templates ----------

class NotificationTemplate(BaseModel):
    """Reusable notification template"""
    id: UUID
    name: str
    description: Optional[str] = None
    type: NotificationType
    category: NotificationCategory
    
    # Template content with variables
    title_template: str  # e.g., "{{user_name}} assigned you a task"
    message_template: str
    detailed_message_template: Optional[str] = None
    
    # Default settings
    default_priority: NotificationPriority
    default_channels: List[NotificationChannel]
    
    # Variables schema
    variables: Dict[str, str] = Field(
        default_factory=dict,
        description="Variable name to description mapping"
    )
    
    created_at: datetime
    updated_at: datetime

class SendTemplatedNotificationRequest(BaseRequest):
    """Send notification using template"""
    template_id: UUID
    
    # Recipients
    user_ids: Optional[List[UUID]] = None
    workspace_id: Optional[UUID] = None
    
    # Template variables
    variables: Dict[str, Any] = Field(default_factory=dict)
    
    # Override template settings
    priority: Optional[NotificationPriority] = None
    channels: Optional[List[NotificationChannel]] = None
    schedule_at: Optional[datetime] = None

# ---------- Notification Preferences ----------

class NotificationPreferences(BaseModel):
    """User notification preferences"""
    user_id: UUID
    
    # Global settings
    enabled: bool = True
    quiet_hours_enabled: bool = False
    quiet_hours_start: Optional[str] = None  # e.g., "22:00"
    quiet_hours_end: Optional[str] = None  # e.g., "08:00"
    timezone: str = "UTC"
    
    # Channel preferences
    channels: Dict[NotificationChannel, bool] = Field(
        default_factory=lambda: {
            "in_app": True,
            "email": True,
            "sms": False,
            "push": True
        }
    )
    
    # Category preferences
    categories: Dict[NotificationCategory, NotificationCategoryPreference] = Field(
        default_factory=dict
    )
    
    # Type preferences
    types: Dict[NotificationType, bool] = Field(default_factory=dict)
    
    # Frequency settings
    digest_enabled: bool = False
    digest_frequency: Literal["daily", "weekly"] = "daily"
    digest_time: str = "09:00"  # HH:MM format
    
    updated_at: datetime

class NotificationCategoryPreference(BaseModel):
    """Preferences for a notification category"""
    enabled: bool = True
    channels: List[NotificationChannel] = Field(default_factory=list)
    priority_threshold: NotificationPriority = NotificationPriority.NORMAL

class UpdateNotificationPreferencesRequest(BaseRequest):
    """Update notification preferences"""
    enabled: Optional[bool] = None
    quiet_hours_enabled: Optional[bool] = None
    quiet_hours_start: Optional[str] = None
    quiet_hours_end: Optional[str] = None
    
    channels: Optional[Dict[NotificationChannel, bool]] = None
    categories: Optional[Dict[NotificationCategory, NotificationCategoryPreference]] = None
    types: Optional[Dict[NotificationType, bool]] = None
    
    digest_enabled: Optional[bool] = None
    digest_frequency: Optional[Literal["daily", "weekly"]] = None
    digest_time: Optional[str] = None
    
    @field_validator('quiet_hours_start', 'quiet_hours_end', 'digest_time')
    @classmethod
    def validate_time_format(cls, v: Optional[str]) -> Optional[str]:
        """Validate time format HH:MM"""
        if v is None:
            return v
        
        import re
        if not re.match(r'^([0-1]?[0-9]|2[0-3]):[0-5][0-9]$', v):
            raise ValueError("Time must be in HH:MM format")
        
        return v

# ---------- Notification Operations ----------

class MarkNotificationReadRequest(BaseRequest):
    """Mark notifications as read"""
    notification_ids: List[UUID] = Field(..., min_items=1, max_items=100)

class MarkAllNotificationsReadRequest(BaseRequest):
    """Mark all notifications as read"""
    category: Optional[NotificationCategory] = None
    type: Optional[NotificationType] = None
    before_date: Optional[datetime] = None

class DeleteNotificationRequest(BaseRequest):
    """Delete notifications"""
    notification_ids: List[UUID] = Field(..., min_items=1, max_items=100)

class SnoozeNotificationRequest(BaseRequest):
    """Snooze a notification"""
    notification_id: UUID
    snooze_until: datetime

# ---------- Notification Query ----------

class NotificationListRequest(PaginatedResponse):
    """List notifications with filters"""
    user_id: Optional[UUID] = None  # For admin views
    status: Optional[NotificationStatus] = None
    type: Optional[NotificationType] = None
    category: Optional[NotificationCategory] = None
    priority: Optional[NotificationPriority] = None
    unread_only: bool = False
    
    # Date filters
    created_after: Optional[datetime] = None
    created_before: Optional[datetime] = None
    
    # Search
    search: Optional[str] = Field(None, description="Search in title and message")
    
    # Sorting
    sort_by: Literal["created_at", "priority", "status"] = "created_at"

# ---------- Response Models ----------

class NotificationResponse(BaseResponse):
    """Single notification response"""
    notification: NotificationRead

class NotificationListResponse(PaginatedResponse[NotificationRead]):
    """Paginated list of notifications"""
    unread_count: int = 0

class NotificationStatsResponse(BaseResponse):
    """Notification statistics"""
    total_count: int
    unread_count: int
    by_type: Dict[NotificationType, int]
    by_category: Dict[NotificationCategory, int]
    by_priority: Dict[NotificationPriority, int]
    by_status: Dict[NotificationStatus, int]

class NotificationPreferencesResponse(BaseResponse):
    """User preferences response"""
    preferences: NotificationPreferences

# ---------- Push Notification ----------

class RegisterPushTokenRequest(BaseRequest):
    """Register device for push notifications"""
    token: str = Field(..., min_length=10, max_length=500)
    platform: Literal["ios", "android", "web"] = Field(...)
    device_id: Optional[str] = Field(None, max_length=128)
    device_name: Optional[str] = Field(None, max_length=100)
    app_version: Optional[str] = Field(None, max_length=50)

class UnregisterPushTokenRequest(BaseRequest):
    """Unregister device from push notifications"""
    token: str
    platform: Literal["ios", "android", "web"]

# ---------- Webhook Notification ----------

class WebhookEndpoint(BaseModel):
    """Webhook endpoint configuration"""
    id: UUID
    url: str
    secret: Optional[str] = None  # For HMAC verification
    events: List[str] = Field(default_factory=list)  # Event types to subscribe
    enabled: bool = True
    headers: Dict[str, str] = Field(default_factory=dict)
    
    # Stats
    success_count: int = 0
    failure_count: int = 0
    last_success_at: Optional[datetime] = None
    last_failure_at: Optional[datetime] = None
    
    created_at: datetime
    updated_at: datetime

class RegisterWebhookRequest(BaseRequest):
    """Register webhook endpoint"""
    url: str = Field(..., max_length=500)
    events: List[str] = Field(..., min_items=1)
    secret: Optional[str] = Field(None, min_length=16, max_length=128)
    headers: Dict[str, str] = Field(default_factory=dict)
    enabled: bool = True

class WebhookDeliveryAttempt(BaseModel):
    """Webhook delivery attempt log"""
    id: UUID
    endpoint_id: UUID
    event_type: str
    payload: Dict[str, Any]
    
    # Delivery status
    status: Literal["pending", "success", "failed"]
    status_code: Optional[int] = None
    response_body: Optional[str] = None
    error_message: Optional[str] = None
    
    # Timing
    attempted_at: datetime
    response_time_ms: Optional[int] = None
    retry_count: int = 0
    next_retry_at: Optional[datetime] = None