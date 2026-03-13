"""
Authentication MVP contracts - Phase 1 only.
"""

from __future__ import annotations
from typing import Optional, List, Dict, Any
from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, Field, field_validator
import re

from ..base import BaseRequest, BaseResponse


class LoginRequest(BaseRequest):
    """Simple login request."""
    email: str = Field(..., description="User email address")
    password: str = Field(..., description="User password")

    @field_validator('email')
    @classmethod
    def validate_email(cls, v: str) -> str:
        """Validate email format."""
        email_regex = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(email_regex, v):
            raise ValueError('Invalid email format')
        return v.lower()


class UserInfo(BaseModel):
    """User information in responses."""
    id: str
    email: str
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    roles: List[str] = []
    permissions: List[str] = []


class AccountInfo(BaseModel):
    """Account information in responses."""
    id: str
    slug: str
    name: Optional[str] = None
    status: Optional[str] = None


class WorkspaceInfo(BaseModel):
    """Workspace information in responses."""
    id: str
    slug: str
    name: Optional[str] = None


class LoginResponse(BaseResponse):
    """Login response with tokens and structured user/account/workspace info."""
    access_token: str
    refresh_token: Optional[str] = None
    token_type: str = "bearer"
    user: UserInfo
    account: AccountInfo
    workspace: Optional[WorkspaceInfo] = None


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


class VerifyCredentialsRequest(BaseRequest):
    """Request to verify identifier/password only (no token issued). Used when LDAP_VERIFY_CREDENTIALS_ENABLED."""
    identifier: str = Field(..., description="User email or employee ID")
    password: str = Field(..., description="User password")


class VerifyCredentialsResponse(BaseResponse):
    """Response for verify-credentials: valid flag and optional normalized email."""
    valid: bool = Field(..., description="True if credentials are valid")
    email: Optional[str] = Field(None, description="Normalized email from directory when valid")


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
    message: Optional[str] = "If the email exists, a password reset link has been sent"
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
    message: Optional[str] = "Password has been reset successfully" 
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
    message: Optional[str] = "Password has been reset successfully" 
    reset_successful: bool = True


class UserInfoResponse(BaseResponse):
    """User info response for /me endpoint."""
    id: str
    email: str
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    account: Optional[AccountInfo] = None
    current_workspace_id: Optional[str] = None  # Current workspace in JWT context
    default_workspace_id: Optional[str] = None  # User's default workspace
    roles: List[str] = []
    permissions: List[str] = []


# Azure SSO Models
class AzureUserInfo(BaseModel):
    """Azure user information from frontend."""
    id: str = Field(..., description="Azure user ID (oid)")
    email: str = Field(..., description="User email address")
    name: str = Field(..., description="User display name")
    tenantId: str = Field(..., description="Azure tenant ID")

    @field_validator('email')
    @classmethod
    def validate_email(cls, v: str) -> str:
        """Validate email format."""
        email_regex = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(email_regex, v):
            raise ValueError('Invalid email format')
        return v.lower()


class AzureCallbackRequest(BaseRequest):
    """Azure SSO callback request."""
    azure_token: str = Field(..., description="JWT token from Azure AD")
    user_info: AzureUserInfo = Field(..., description="User information from Azure")

    @field_validator('azure_token')
    @classmethod
    def validate_token(cls, v: str) -> str:
        """Basic token format validation."""
        if not v or not v.startswith('eyJ'):
            raise ValueError('Invalid JWT token format')
        return v


class AzureCallbackResponse(BaseResponse):
    """Azure SSO callback response."""
    user_exists: bool
    
    # Fields for existing users (when user_exists=True)
    access_token: Optional[str] = None
    refresh_token: Optional[str] = None
    token_type: str = "bearer"
    user: Optional[UserInfo] = None
    account: Optional[AccountInfo] = None
    workspace: Optional[WorkspaceInfo] = None
    
    # Fields for new users (when user_exists=False)
    registration_required: Optional[bool] = None
    user_details: Optional[Dict[str, Any]] = None
    azure_verified: Optional[bool] = None
