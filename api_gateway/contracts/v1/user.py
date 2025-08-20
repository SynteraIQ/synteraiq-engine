"""User-related contracts for API v1"""

from __future__ import annotations
from uuid import UUID
from datetime import datetime
from typing import Optional, List
import re
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator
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
    
    @field_validator('first_name', 'last_name')
    @classmethod
    def validate_name_format(cls, v: str) -> str:
        """Validate name format"""
        # Remove extra spaces
        v = ' '.join(v.split())
        
        # Check for invalid characters (allow letters, spaces, hyphens, apostrophes)
        if not re.match(r"^[a-zA-Z\s\-']+$", v):
            raise ValueError("Name can only contain letters, spaces, hyphens, and apostrophes")
        
        # Capitalize properly (handle names like O'Brien, Mary-Jane)
        parts = v.split()
        formatted = []
        for part in parts:
            if '-' in part:
                formatted.append('-'.join(word.capitalize() for word in part.split('-')))
            elif "'" in part:
                formatted.append("'".join(word.capitalize() for word in part.split("'")))
            else:
                formatted.append(part.capitalize())
        
        return ' '.join(formatted)
    
    @field_validator('password')
    @classmethod
    def validate_password_requirements(cls, v: Optional[str]) -> Optional[str]:
        """Validate password meets security requirements"""
        if v is None:
            return v  # Will be generated if not provided
        
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters")
        
        # Check complexity
        if not any(c.isupper() for c in v):
            raise ValueError("Password must contain at least one uppercase letter")
        if not any(c.islower() for c in v):
            raise ValueError("Password must contain at least one lowercase letter")
        if not any(c.isdigit() for c in v):
            raise ValueError("Password must contain at least one digit")
        
        # Check for common weak passwords
        weak_passwords = {
            'password', 'password123', '12345678', 'qwerty123',
            'admin123', 'letmein', 'welcome123'
        }
        if v.lower() in weak_passwords:
            raise ValueError("Password is too common, please choose a stronger password")
        
        return v
    
    @field_validator('workspace_ids')
    @classmethod
    def validate_workspace_list(cls, v: Optional[List[UUID]]) -> Optional[List[UUID]]:
        """Validate workspace IDs list"""
        if v is None:
            return v
        
        # Remove duplicates
        unique_ids = list(set(v))
        if len(unique_ids) != len(v):
            return unique_ids  # Silently deduplicate
        
        # Limit workspaces
        if len(v) > 10:
            raise ValueError("User cannot be added to more than 10 workspaces at once")
        
        return v
    
    @model_validator(mode='after')
    def validate_invite_logic(self) -> 'CreateUserRequest':
        """Validate invitation logic"""
        if self.send_invite and not self.password:
            # OK - will send invite with temp password
            pass
        elif not self.send_invite and not self.password:
            raise ValueError("Password must be provided if not sending invite")
        
        return self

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
    
    @field_validator('new_password')
    @classmethod
    def validate_new_password(cls, v: str, info) -> str:
        """Validate new password requirements"""
        # Get current password from values
        current = info.data.get('current_password')
        
        if current and v == current:
            raise ValueError("New password must be different from current password")
        
        # Apply same validation as CreateUserRequest
        if not any(c.isupper() for c in v):
            raise ValueError("Password must contain at least one uppercase letter")
        if not any(c.islower() for c in v):
            raise ValueError("Password must contain at least one lowercase letter")
        if not any(c.isdigit() for c in v):
            raise ValueError("Password must contain at least one digit")
        
        return v

class InviteUserRequest(BaseRequest):
    """Request to invite user to account/workspace"""
    email: EmailStr
    first_name: Optional[str] = Field(None, min_length=1, max_length=100)
    last_name: Optional[str] = Field(None, min_length=1, max_length=100)
    role: UserRole = Field(UserRole.MEMBER, description="Role to assign")
    workspace_ids: List[UUID] = Field(default_factory=list)
    send_email: bool = Field(True, description="Send invitation email")
    message: Optional[str] = Field(None, description="Custom invitation message")
    
    @field_validator('message')
    @classmethod
    def validate_invitation_message(cls, v: Optional[str]) -> Optional[str]:
        """Validate custom invitation message"""
        if v is None:
            return v
        
        # Limit message length
        if len(v) > 500:
            raise ValueError("Invitation message cannot exceed 500 characters")
        
        # Check for potential spam/phishing patterns
        spam_patterns = [
            'click here immediately',
            'verify your account now',
            'suspended',
            'urgent action required'
        ]
        
        v_lower = v.lower()
        for pattern in spam_patterns:
            if pattern in v_lower:
                raise ValueError(f"Message contains suspicious content: '{pattern}'")
        
        return v
    
    @model_validator(mode='after')
    def validate_invite_requirements(self) -> 'InviteUserRequest':
        """Validate invitation requirements"""
        # If providing name, provide both parts
        if self.first_name and not self.last_name:
            raise ValueError("If providing first name, last name is also required")
        if self.last_name and not self.first_name:
            raise ValueError("If providing last name, first name is also required")
        
        # Workspace IDs validation
        if self.workspace_ids:
            # Remove duplicates
            self.workspace_ids = list(set(self.workspace_ids))
            
            # Limit workspaces
            if len(self.workspace_ids) > 5:
                raise ValueError("Cannot invite user to more than 5 workspaces at once")
        
        return self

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