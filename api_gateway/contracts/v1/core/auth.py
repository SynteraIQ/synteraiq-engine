"""
Authentication MVP contracts - Phase 1 only.
"""

from __future__ import annotations
from typing import Optional
from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, Field, field_validator
import re

from ..base import BaseRequest, BaseResponse


class LoginRequest(BaseRequest):
    """Simple login request."""
    email: str = Field(..., description="User email address")
    
    @field_validator('email')
    @classmethod
    def validate_email(cls, v: str) -> str:
        """Validate email format."""
        email_regex = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(email_regex, v):
            raise ValueError('Invalid email format')
        return v.lower()
    password: str
    account_slug: Optional[str] = None  # For multi-tenant


class LoginResponse(BaseResponse):
    """Login response with tokens."""
    access_token: str
    token_type: str = "bearer"
    user_id: str
    email: str
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    account_id: str
    account_slug: str
    account_name: Optional[str] = None
    workspace_id: str  # Mandatory - every user must have a workspace
    workspace_slug: str  # Mandatory - for workspace-scoped operations
    workspace_name: Optional[str] = None


class RefreshTokenRequest(BaseRequest):
    """Refresh access token."""
    refresh_token: str


class RefreshTokenResponse(BaseResponse):
    """New access token."""
    access_token: str
    expires_in: int = 3600


class LogoutRequest(BaseRequest):
    """Simple logout."""
    refresh_token: Optional[str] = None


class LogoutResponse(BaseResponse):
    """Logout confirmation."""
    logged_out: bool = True


class TokenResponse(BaseResponse):
    """Token response for refresh."""
    access_token: str
    token_type: str = "bearer"


class PasswordResetRequest(BaseRequest):
    """Request password reset with email."""
    email: str = Field(..., description="Email address to send reset link")
    
    @field_validator('email')
    @classmethod
    def validate_email(cls, v: str) -> str:
        """Validate email format."""
        email_regex = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(email_regex, v):
            raise ValueError('Invalid email format')
        return v.lower()


class PasswordResetResponse(BaseResponse):
    """Password reset request confirmation."""
    message: str = "If the email exists, a password reset link has been sent"
    request_id: Optional[str] = None


class PasswordResetConfirmRequest(BaseRequest):
    """Confirm password reset with token and new password."""
    token: str = Field(..., description="Password reset token from email")
    new_password: str = Field(..., min_length=8, description="New password (minimum 8 characters)")
    
    @field_validator('new_password')
    @classmethod
    def validate_password(cls, v: str) -> str:
        """Validate password strength."""
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters long")
        return v


class PasswordResetConfirmResponse(BaseResponse):
    """Password reset confirmation."""
    message: str = "Password has been reset successfully"
    login_required: bool = True


class DirectPasswordResetRequest(BaseRequest):
    """Direct password reset with email and new password."""
    email: str = Field(..., description="Email address of account to reset")
    new_password: str = Field(..., min_length=8, description="New password (minimum 8 characters)")
    
    @field_validator('email')
    @classmethod
    def validate_email(cls, v: str) -> str:
        """Validate email format."""
        email_regex = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(email_regex, v):
            raise ValueError('Invalid email format')
        return v.lower()
    
    @field_validator('new_password')
    @classmethod
    def validate_password(cls, v: str) -> str:
        """Validate password strength."""
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters long")
        return v


class DirectPasswordResetResponse(BaseResponse):
    """Direct password reset response."""
    message: str = "Password has been reset successfully"
    reset_successful: bool = True