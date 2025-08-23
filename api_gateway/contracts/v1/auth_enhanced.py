"""
Enhanced authentication contracts with comprehensive security features.

Provides contracts for:
- Multi-factor authentication
- Session management
- Security policies
- OAuth integration
"""

from __future__ import annotations
from typing import Optional, List, Dict, Any, Literal
from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, EmailStr, Field, field_validator, ConfigDict

from .base import BaseRequest, BaseResponse, ErrorResponse
from .user import UserRead
from .enums import UserStatus, AuthProvider


# ========== Login & Authentication ==========

class LoginRequest(BaseRequest):
    """Standard login request with MFA support."""
    email: EmailStr = Field(..., description="User's email address")
    password: str = Field(..., min_length=8, description="User's password")
    account_slug: Optional[str] = Field(None, description="Account identifier for multi-tenant login")
    mfa_code: Optional[str] = Field(None, description="MFA code if enabled")
    remember_me: bool = Field(False, description="Extended session duration")
    device_info: Optional[Dict[str, Any]] = Field(None, description="Device fingerprint for security")


class LoginResponse(BaseResponse):
    """Enhanced login response with session details."""
    access_token: str
    refresh_token: str
    token_type: str = "Bearer"
    expires_in: int = Field(..., description="Access token expiry in seconds")
    refresh_expires_in: int = Field(..., description="Refresh token expiry in seconds")
    user: UserRead
    account_id: UUID
    workspace_id: Optional[UUID] = Field(None, description="Default workspace if applicable")
    mfa_required: bool = Field(False, description="Whether MFA verification is pending")
    session_id: str = Field(..., description="Session identifier for tracking")
    permissions: List[str] = Field(default_factory=list, description="User's permissions")
    features: Dict[str, bool] = Field(default_factory=dict, description="Feature flags")


class MFAVerificationRequest(BaseRequest):
    """Multi-factor authentication verification."""
    session_token: str = Field(..., description="Temporary session token from login")
    mfa_code: str = Field(..., description="6-digit MFA code")
    trust_device: bool = Field(False, description="Remember this device")


class MFAVerificationResponse(BaseResponse):
    """MFA verification response with full session."""
    verified: bool
    login_response: Optional[LoginResponse] = None
    backup_codes_remaining: Optional[int] = None


# ========== Token Management ==========

class TokenValidationRequest(BaseRequest):
    """Validate an access token."""
    token: str = Field(..., description="Access token to validate")
    required_permissions: Optional[List[str]] = Field(None, description="Check specific permissions")


class TokenValidationResponse(BaseResponse):
    """Token validation results."""
    valid: bool
    user_id: Optional[UUID] = None
    account_id: Optional[UUID] = None
    expires_at: Optional[datetime] = None
    permissions: List[str] = Field(default_factory=list)
    token_type: Optional[str] = None
    session_id: Optional[str] = None


class RefreshTokenRequest(BaseRequest):
    """Refresh access token."""
    refresh_token: str = Field(..., description="Valid refresh token")
    scope: Optional[str] = Field(None, description="Request specific scope")


class RefreshTokenResponse(BaseResponse):
    """New token pair after refresh."""
    access_token: str
    refresh_token: Optional[str] = Field(None, description="New refresh token if rotation enabled")
    token_type: str = "Bearer"
    expires_in: int
    scope: Optional[str] = None


class RevokeTokenRequest(BaseRequest):
    """Revoke a token."""
    token: str = Field(..., description="Token to revoke")
    token_type_hint: Optional[Literal["access_token", "refresh_token"]] = None


class RevokeTokenResponse(BaseResponse):
    """Token revocation confirmation."""
    revoked: bool
    revoked_at: datetime


# ========== Password Management ==========

class PasswordChangeRequest(BaseRequest):
    """Change password for authenticated user."""
    current_password: str = Field(..., description="Current password for verification")
    new_password: str = Field(..., min_length=8, description="New password")
    confirm_password: str = Field(..., description="Password confirmation")
    logout_other_sessions: bool = Field(True, description="Logout from other devices")
    
    @field_validator('confirm_password')
    @classmethod
    def passwords_match(cls, v, info):
        if 'new_password' in info.data and v != info.data['new_password']:
            raise ValueError('Passwords do not match')
        return v


class PasswordChangeResponse(BaseResponse):
    """Password change confirmation."""
    changed: bool
    sessions_terminated: int = Field(0, description="Number of sessions logged out")
    next_steps: List[str] = Field(default_factory=list)


class PasswordResetRequest(BaseRequest):
    """Initiate password reset."""
    email: EmailStr = Field(..., description="Account email address")
    account_slug: Optional[str] = Field(None, description="Account identifier")
    redirect_url: Optional[str] = Field(None, description="Custom redirect after reset")


class PasswordResetResponse(BaseResponse):
    """Password reset initiation confirmation."""
    email_sent: bool
    expires_in_minutes: int = Field(30, description="Reset link expiry time")
    support_url: Optional[str] = None


class PasswordResetConfirmRequest(BaseRequest):
    """Complete password reset with token."""
    reset_token: str = Field(..., description="Reset token from email")
    new_password: str = Field(..., min_length=8)
    confirm_password: str = Field(...)
    
    @field_validator('confirm_password')
    @classmethod
    def passwords_match(cls, v, info):
        if 'new_password' in info.data and v != info.data['new_password']:
            raise ValueError('Passwords do not match')
        return v


class PasswordResetConfirmResponse(BaseResponse):
    """Password reset completion."""
    reset_successful: bool
    auto_login: bool = Field(False, description="Whether user is automatically logged in")
    login_response: Optional[LoginResponse] = None


# ========== Session Management ==========

class SessionInfo(BaseModel):
    """Information about an active session."""
    session_id: str
    device_name: Optional[str] = None
    device_type: Optional[str] = None
    ip_address: Optional[str] = None
    location: Optional[str] = None
    browser: Optional[str] = None
    os: Optional[str] = None
    created_at: datetime
    last_active: datetime
    is_current: bool = Field(False, description="Is this the current session")


class ListSessionsRequest(BaseRequest):
    """List active sessions for user."""
    include_expired: bool = Field(False, description="Include recently expired sessions")


class ListSessionsResponse(BaseResponse):
    """Active sessions list."""
    sessions: List[SessionInfo]
    total_active: int
    max_sessions: int = Field(10, description="Maximum allowed concurrent sessions")


class TerminateSessionRequest(BaseRequest):
    """Terminate a specific session."""
    session_id: str = Field(..., description="Session to terminate")
    reason: Optional[str] = Field(None, description="Termination reason")


class TerminateSessionResponse(BaseResponse):
    """Session termination confirmation."""
    terminated: bool
    terminated_at: datetime


class TerminateAllSessionsRequest(BaseRequest):
    """Terminate all sessions except current."""
    keep_current: bool = Field(True, description="Keep the current session active")
    reason: Optional[str] = Field(None, description="Termination reason")


class TerminateAllSessionsResponse(BaseResponse):
    """Bulk session termination results."""
    sessions_terminated: int
    current_session_kept: bool


# ========== OAuth & SSO ==========

class OAuthLoginRequest(BaseRequest):
    """Initiate OAuth login."""
    provider: AuthProvider = Field(..., description="OAuth provider")
    redirect_uri: str = Field(..., description="Redirect after authentication")
    state: Optional[str] = Field(None, description="State parameter for security")
    scope: Optional[str] = Field(None, description="Requested OAuth scope")
    account_slug: Optional[str] = Field(None, description="Pre-select account")


class OAuthLoginResponse(BaseResponse):
    """OAuth login initiation."""
    authorization_url: str = Field(..., description="URL to redirect user to")
    state: str = Field(..., description="State parameter to validate on callback")
    provider: AuthProvider


class OAuthCallbackRequest(BaseRequest):
    """OAuth callback processing."""
    code: str = Field(..., description="Authorization code from provider")
    state: str = Field(..., description="State parameter for validation")
    provider: AuthProvider


class OAuthCallbackResponse(LoginResponse):
    """OAuth login completion."""
    is_new_user: bool = Field(False, description="Whether a new user was created")
    linked_accounts: List[str] = Field(default_factory=list, description="Linked OAuth providers")


# ========== Security Policies ==========

class SecurityPolicyResponse(BaseResponse):
    """Current security policies."""
    password_min_length: int = 8
    password_require_uppercase: bool = True
    password_require_lowercase: bool = True
    password_require_numbers: bool = True
    password_require_special: bool = True
    password_history_count: int = 5
    password_expiry_days: Optional[int] = None
    
    mfa_available: bool = True
    mfa_required: bool = False
    mfa_methods: List[str] = Field(default_factory=lambda: ["totp", "sms", "email"])
    
    session_timeout_minutes: int = 30
    session_max_concurrent: int = 10
    session_remember_me_days: int = 30
    
    login_max_attempts: int = 5
    login_lockout_minutes: int = 30
    login_captcha_required: bool = False
    
    oauth_providers: List[str] = Field(default_factory=list)
    allowed_email_domains: List[str] = Field(default_factory=list)


# ========== Account Verification ==========

class EmailVerificationRequest(BaseRequest):
    """Verify email address."""
    verification_token: str = Field(..., description="Token from verification email")


class EmailVerificationResponse(BaseResponse):
    """Email verification result."""
    verified: bool
    email: Optional[EmailStr] = None
    auto_login: bool = False
    login_response: Optional[LoginResponse] = None


class ResendVerificationRequest(BaseRequest):
    """Resend verification email."""
    email: EmailStr = Field(..., description="Email to verify")
    account_slug: Optional[str] = None


class ResendVerificationResponse(BaseResponse):
    """Verification email resend confirmation."""
    email_sent: bool
    cooldown_seconds: Optional[int] = Field(None, description="Wait time before next resend")


# ========== Logout ==========

class LogoutRequest(BaseRequest):
    """Logout from current session."""
    refresh_token: Optional[str] = Field(None, description="Refresh token to revoke")
    logout_all_devices: bool = Field(False, description="Logout from all devices")


class LogoutResponse(BaseResponse):
    """Logout confirmation."""
    logged_out: bool
    sessions_terminated: int = Field(1, description="Number of sessions terminated")
    redirect_url: Optional[str] = Field(None, description="Suggested redirect URL")