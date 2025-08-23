"""
Enhanced user management contracts.

Provides contracts for:
- User CRUD operations
- User profiles and preferences
- User activity and sessions
- User notifications and settings
"""

from __future__ import annotations
from typing import Optional, List, Dict, Any, Literal
from datetime import datetime, date
from uuid import UUID
from pydantic import BaseModel, EmailStr, Field, field_validator, HttpUrl, ConfigDict

from .base import BaseRequest, BaseResponse, PaginationRequest, PaginatedResponse
from .enums import UserStatus, UserRole, NotificationChannel, ActivityType


# ========== User Models ==========

class UserBase(BaseModel):
    """Base user fields."""
    email: EmailStr = Field(..., description="User's email address")
    username: Optional[str] = Field(None, min_length=3, max_length=50, pattern="^[a-zA-Z0-9_-]+$")
    first_name: str = Field(..., min_length=1, max_length=100)
    last_name: str = Field(..., min_length=1, max_length=100)
    display_name: Optional[str] = Field(None, max_length=100)
    
    # Profile
    avatar_url: Optional[HttpUrl] = None
    bio: Optional[str] = Field(None, max_length=500)
    title: Optional[str] = Field(None, max_length=100, description="Job title")
    department: Optional[str] = Field(None, max_length=100)
    location: Optional[str] = Field(None, max_length=100)
    phone: Optional[str] = Field(None, max_length=20)
    
    # Preferences
    timezone: str = Field("UTC", description="User's timezone")
    locale: str = Field("en-US", description="User's locale")
    date_format: str = Field("YYYY-MM-DD")
    time_format: Literal["12h", "24h"] = "24h"
    
    # Settings
    notification_preferences: Dict[str, bool] = Field(default_factory=dict)
    privacy_settings: Dict[str, str] = Field(default_factory=dict)


class UserRead(UserBase):
    """User response model."""
    id: UUID
    account_id: UUID
    status: UserStatus
    created_at: datetime
    updated_at: datetime
    last_login_at: Optional[datetime] = None
    email_verified: bool = False
    phone_verified: bool = False
    
    # Security
    mfa_enabled: bool = False
    mfa_methods: List[str] = Field(default_factory=list)
    password_changed_at: Optional[datetime] = None
    requires_password_change: bool = False
    
    # Roles and permissions
    roles: List[str] = Field(default_factory=list)
    permissions: List[str] = Field(default_factory=list)
    workspace_access: List[UUID] = Field(default_factory=list)
    
    # Activity
    login_count: int = 0
    failed_login_count: int = 0
    last_activity_at: Optional[datetime] = None
    is_online: bool = False


class UserCreate(UserBase):
    """Create user request."""
    password: Optional[str] = Field(None, min_length=8, description="Set password (or generate temporary)")
    send_welcome_email: bool = Field(True, description="Send welcome email with credentials")
    require_password_change: bool = Field(False, description="Force password change on first login")
    
    # Role assignment
    role_ids: List[UUID] = Field(default_factory=list, description="Initial roles")
    workspace_ids: List[UUID] = Field(default_factory=list, description="Initial workspace access")
    
    # Options
    skip_email_verification: bool = Field(False, description="Mark email as verified")
    generate_temp_password: bool = Field(False, description="Generate temporary password")


class UserUpdate(BaseRequest):
    """Update user request."""
    email: Optional[EmailStr] = None
    username: Optional[str] = Field(None, min_length=3, max_length=50, pattern="^[a-zA-Z0-9_-]+$")
    first_name: Optional[str] = Field(None, min_length=1, max_length=100)
    last_name: Optional[str] = Field(None, min_length=1, max_length=100)
    display_name: Optional[str] = Field(None, max_length=100)
    
    # Profile
    avatar_url: Optional[HttpUrl] = None
    bio: Optional[str] = Field(None, max_length=500)
    title: Optional[str] = Field(None, max_length=100)
    department: Optional[str] = Field(None, max_length=100)
    location: Optional[str] = Field(None, max_length=100)
    phone: Optional[str] = Field(None, max_length=20)
    
    # Preferences
    timezone: Optional[str] = None
    locale: Optional[str] = None
    date_format: Optional[str] = None
    time_format: Optional[Literal["12h", "24h"]] = None


class UserProfile(BaseModel):
    """Extended user profile."""
    user: UserRead
    
    # Statistics
    total_logins: int = 0
    total_api_calls: int = 0
    storage_used_mb: int = 0
    
    # Connections
    manager_id: Optional[UUID] = None
    team_ids: List[UUID] = Field(default_factory=list)
    direct_reports: List[UUID] = Field(default_factory=list)
    
    # Custom fields
    custom_fields: Dict[str, Any] = Field(default_factory=dict)
    
    # External IDs
    external_ids: Dict[str, str] = Field(default_factory=dict, description="IDs from external systems")


# ========== User Operations ==========

class CreateUserRequest(UserCreate):
    """Complete user creation request."""
    pass


class CreateUserResponse(BaseResponse):
    """User creation response."""
    user: UserRead
    temporary_password: Optional[str] = Field(None, description="Generated password if requested")
    verification_url: Optional[str] = Field(None, description="Email verification URL")
    welcome_email_sent: bool


class GetUserResponse(BaseResponse):
    """Single user response."""
    user: UserRead


class UpdateUserRequest(UserUpdate):
    """User update request."""
    pass


class UpdateUserResponse(BaseResponse):
    """User update response."""
    user: UserRead
    changes_applied: List[str] = Field(default_factory=list)


class DeleteUserRequest(BaseRequest):
    """Delete user request."""
    transfer_to_user_id: Optional[UUID] = Field(None, description="Transfer ownership to another user")
    delete_mode: Literal["soft", "hard"] = Field("soft", description="Deletion type")
    reason: Optional[str] = Field(None, max_length=500)


class DeleteUserResponse(BaseResponse):
    """User deletion response."""
    deleted: bool
    transferred_items: Dict[str, int] = Field(default_factory=dict, description="Items transferred")
    deletion_date: Optional[datetime] = Field(None, description="When user will be permanently deleted")


# ========== User Lists ==========

class ListUsersRequest(PaginationRequest):
    """List users request."""
    search: Optional[str] = Field(None, description="Search in name, email, username")
    status: Optional[UserStatus] = None
    role_id: Optional[UUID] = None
    workspace_id: Optional[UUID] = None
    department: Optional[str] = None
    
    # Filters
    is_online: Optional[bool] = None
    has_mfa: Optional[bool] = None
    email_verified: Optional[bool] = None
    created_after: Optional[datetime] = None
    created_before: Optional[datetime] = None
    last_login_after: Optional[datetime] = None
    last_login_before: Optional[datetime] = None
    
    # Include options
    include_deleted: bool = Field(False, description="Include soft-deleted users")
    include_permissions: bool = Field(False, description="Include permission details")


class ListUsersResponse(PaginatedResponse[UserRead]):
    """Paginated user list."""
    summary: Dict[str, Any] = Field(default_factory=dict, description="Summary statistics")


# ========== User Status Management ==========

class UpdateUserStatusRequest(BaseRequest):
    """Update user status."""
    status: UserStatus
    reason: Optional[str] = Field(None, max_length=500)
    suspension_end_date: Optional[datetime] = Field(None, description="For temporary suspension")
    notify_user: bool = Field(True, description="Send notification to user")


class UpdateUserStatusResponse(BaseResponse):
    """Status update response."""
    old_status: UserStatus
    new_status: UserStatus
    effective_immediately: bool
    sessions_terminated: int = Field(0, description="Number of active sessions terminated")


class ReactivateUserRequest(BaseRequest):
    """Reactivate suspended/inactive user."""
    reset_password: bool = Field(False, description="Force password reset")
    clear_failed_attempts: bool = Field(True, description="Clear login failure count")
    reason: Optional[str] = Field(None, max_length=500)


class ReactivateUserResponse(BaseResponse):
    """Reactivation response."""
    user: UserRead
    temporary_password: Optional[str] = None
    requires_verification: bool


# ========== User Preferences ==========

class UserPreferences(BaseModel):
    """User preferences and settings."""
    # UI Preferences
    theme: Literal["light", "dark", "auto"] = "light"
    sidebar_collapsed: bool = False
    compact_mode: bool = False
    animations_enabled: bool = True
    
    # Notifications
    email_notifications: bool = True
    push_notifications: bool = False
    sms_notifications: bool = False
    notification_channels: List[NotificationChannel] = Field(default_factory=list)
    quiet_hours_start: Optional[str] = None
    quiet_hours_end: Optional[str] = None
    
    # Privacy
    profile_visibility: Literal["public", "team", "private"] = "team"
    show_email: bool = False
    show_phone: bool = False
    activity_status_visible: bool = True
    
    # Accessibility
    high_contrast: bool = False
    reduce_motion: bool = False
    screen_reader_mode: bool = False
    keyboard_shortcuts: bool = True
    
    # Advanced
    developer_mode: bool = False
    beta_features: bool = False
    telemetry_enabled: bool = True


class UpdateUserPreferencesRequest(BaseRequest):
    """Update user preferences."""
    preferences: UserPreferences


class UpdateUserPreferencesResponse(BaseResponse):
    """Preferences update response."""
    preferences: UserPreferences
    changes_applied: List[str]


# ========== User Activity ==========

class UserActivity(BaseModel):
    """User activity record."""
    id: UUID
    user_id: UUID
    activity_type: ActivityType
    description: str
    metadata: Dict[str, Any] = Field(default_factory=dict)
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    created_at: datetime


class ListUserActivityRequest(PaginationRequest):
    """List user activity."""
    user_id: Optional[UUID] = Field(None, description="Filter by specific user")
    activity_type: Optional[ActivityType] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    ip_address: Optional[str] = None


class ListUserActivityResponse(PaginatedResponse[UserActivity]):
    """Paginated activity list."""
    activity_summary: Dict[str, int] = Field(default_factory=dict)


# ========== User Sessions ==========

class UserSession(BaseModel):
    """User session information."""
    id: str
    user_id: UUID
    created_at: datetime
    last_active: datetime
    expires_at: datetime
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    device_name: Optional[str] = None
    location: Optional[str] = None
    is_current: bool = False


class ListUserSessionsRequest(PaginationRequest):
    """List user sessions."""
    user_id: Optional[UUID] = Field(None, description="Filter by user (admin) or current user")
    active_only: bool = Field(True, description="Only show active sessions")


class ListUserSessionsResponse(PaginatedResponse[UserSession]):
    """Paginated session list."""
    active_count: int
    expired_count: int


class TerminateUserSessionRequest(BaseRequest):
    """Terminate user session."""
    session_id: str
    reason: Optional[str] = None


class TerminateUserSessionResponse(BaseResponse):
    """Session termination response."""
    terminated: bool
    terminated_at: datetime


# ========== User Impersonation (Admin) ==========

class ImpersonateUserRequest(BaseRequest):
    """Admin impersonation request."""
    user_id: UUID = Field(..., description="User to impersonate")
    reason: str = Field(..., min_length=10, max_length=500, description="Reason for impersonation")
    duration_minutes: int = Field(30, ge=5, le=120, description="Impersonation duration")


class ImpersonateUserResponse(BaseResponse):
    """Impersonation response."""
    impersonation_token: str
    expires_at: datetime
    target_user: UserRead
    audit_logged: bool = True


class EndImpersonationRequest(BaseRequest):
    """End impersonation session."""
    confirm: bool = Field(..., description="Confirm ending impersonation")


class EndImpersonationResponse(BaseResponse):
    """End impersonation response."""
    ended: bool
    duration_minutes: int


# ========== Bulk Operations ==========

class BulkUserOperation(BaseModel):
    """Bulk operation specification."""
    user_ids: List[UUID] = Field(..., min_items=1, max_items=100)
    operation: Literal["activate", "deactivate", "delete", "reset_password", "assign_role", "remove_role"]
    parameters: Dict[str, Any] = Field(default_factory=dict)


class BulkUserOperationRequest(BaseRequest):
    """Bulk user operation request."""
    operations: List[BulkUserOperation] = Field(..., min_items=1, max_items=10)
    continue_on_error: bool = Field(False, description="Continue if individual operations fail")


class BulkUserOperationResponse(BaseResponse):
    """Bulk operation response."""
    total_operations: int
    successful: int
    failed: int
    results: List[Dict[str, Any]] = Field(default_factory=list)
    errors: List[Dict[str, Any]] = Field(default_factory=list)


# ========== User Search ==========

class SearchUsersRequest(BaseRequest):
    """Advanced user search."""
    query: str = Field(..., min_length=2, description="Search query")
    search_fields: List[str] = Field(
        default_factory=lambda: ["email", "first_name", "last_name", "username"],
        description="Fields to search"
    )
    filters: Dict[str, Any] = Field(default_factory=dict, description="Additional filters")
    limit: int = Field(10, ge=1, le=50, description="Maximum results")
    include_scores: bool = Field(False, description="Include relevance scores")


class SearchUsersResponse(BaseResponse):
    """Search results."""
    users: List[UserRead]
    total_matches: int
    search_time_ms: int
    scores: Optional[List[float]] = None