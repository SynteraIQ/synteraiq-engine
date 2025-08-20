"""User-related contracts for API v1"""

from __future__ import annotations
from uuid import UUID
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, EmailStr, Field
from .base import BaseRequest, BaseResponse
from .enums import UserStatus, UserRole, BulkAction

# ---------- User Read/Response Models ----------

class UserRead(BaseModel):
    """User response model for authentication and profile endpoints"""
    id: UUID
    email: EmailStr
    first_name: str
    last_name: str
    display_name: Optional[str] = None
    avatar_url: Optional[str] = None
    status: UserStatus
    email_verified: bool
    last_login_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

class UserProfile(UserRead):
    """Extended user profile with additional details"""
    metadata: Optional[dict] = None
    accounts: Optional[List[AccountSummary]] = None
    current_account_id: Optional[UUID] = None
    current_workspace_id: Optional[UUID] = None

class AccountSummary(BaseModel):
    """Summary of account for user profile"""
    id: UUID
    name: str
    slug: str
    role: UserRole  # User's role in this account

# ---------- User Request Models ----------

class CreateUserRequest(BaseRequest):
    """Request to create a new user (admin only)"""
    email: EmailStr
    first_name: str = Field(..., min_length=1, max_length=100)
    last_name: str = Field(..., min_length=1, max_length=100)
    password: Optional[str] = Field(None, min_length=8, max_length=128)
    send_invite: bool = Field(True, description="Send invitation email if true")
    account_id: Optional[UUID] = None
    workspace_ids: Optional[List[UUID]] = None

class UpdateUserRequest(BaseRequest):
    """Request to update user profile"""
    first_name: Optional[str] = Field(None, min_length=1, max_length=100)
    last_name: Optional[str] = Field(None, min_length=1, max_length=100)
    display_name: Optional[str] = Field(None, max_length=255)
    avatar_url: Optional[str] = Field(None, max_length=500)

class ChangePasswordRequest(BaseRequest):
    """Request to change password"""
    current_password: str
    new_password: str = Field(..., min_length=8, max_length=128)

class InviteUserRequest(BaseRequest):
    """Request to invite user to account/workspace"""
    email: EmailStr
    first_name: Optional[str] = Field(None, min_length=1, max_length=100)
    last_name: Optional[str] = Field(None, min_length=1, max_length=100)
    role: UserRole = Field(UserRole.MEMBER, description="Role to assign")
    workspace_ids: List[UUID] = Field(default_factory=list)
    send_email: bool = Field(True, description="Send invitation email")
    message: Optional[str] = Field(None, description="Custom invitation message")

# ---------- User Response Models ----------

class UserResponse(BaseResponse):
    """Standard user response"""
    user: UserRead

class UserListResponse(BaseResponse):
    """List of users response"""
    users: List[UserRead]
    total: int
    page: int = 1
    page_size: int = 20

class UserCreatedResponse(BaseResponse):
    """Response after creating a user"""
    user: UserRead
    invite_sent: bool = False
    temporary_password: Optional[str] = None  # Only if generated

class UserInviteResponse(BaseResponse):
    """Response after inviting a user"""
    user_id: UUID
    email: str
    invite_sent: bool
    invite_url: Optional[str] = None  # For admin preview

# ---------- User Status Models ----------

class UserStatusUpdate(BaseRequest):
    """Update user status (admin only)"""
    status: UserStatus
    reason: Optional[str] = Field(None, max_length=500)

class UserBulkAction(BaseRequest):
    """Bulk action on users"""
    user_ids: List[UUID]
    action: BulkAction
    reason: Optional[str] = Field(None, max_length=500)