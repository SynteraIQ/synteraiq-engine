"""
Magic Link Authentication Contracts - API request/response models

Defines Pydantic models for passwordless authentication via magic links.
Professional alternative to OTP-based authentication.
"""

from typing import Optional, Dict, Any
import re
from pydantic import BaseModel, Field, field_validator

from ..base import BaseRequest, BaseResponse


class SendMagicLinkRequest(BaseRequest):
    """Request model for sending magic link via email."""
    
    email: str = Field(
        description="Email address to send magic link to",
        example="user@company.com"
    )
    
    user_name: Optional[str] = Field(
        default=None,
        max_length=100,
        description="User's display name for email personalization (optional, derived from email if not provided)",
        example="John Doe"
    )
    
    link_type: str = Field(
        default="email_login",
        description="Type of magic link: email_login, email_signup, email_verification",
        example="email_login"
    )
    
    redirect_path: Optional[str] = Field(
        default=None,
        description="Path to redirect to after verification",
        example="/dashboard"
    )
    
    context: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Additional context for magic link generation",
        example={"signup_source": "homepage"}
    )
    
    @field_validator('email')
    @classmethod
    def validate_email(cls, v: str) -> str:
        """Validate email format."""
        email_regex = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(email_regex, v):
            raise ValueError('Invalid email format')
        return v.lower()
    
    @field_validator('link_type')
    @classmethod
    def validate_link_type(cls, v: str) -> str:
        """Validate link type."""
        valid_types = ["email_login", "email_signup", "email_verification"]
        if v not in valid_types:
            raise ValueError(f"Invalid link type. Must be one of: {', '.join(valid_types)}")
        return v


class SendMagicLinkResponse(BaseResponse):
    """Response model for magic link send request."""
    
    message: str = Field(
        description="Success or error message",
        example="Magic link sent to user@company.com"
    )
    
    expires_in_minutes: int = Field(
        description="Magic link expiration time in minutes",
        example=15
    )
    
    link_type: str = Field(
        description="Type of magic link that was sent",
        example="email_login"
    )


class VerifyMagicLinkRequest(BaseRequest):
    """Request model for magic link verification."""
    
    token: str = Field(
        min_length=10,
        description="Magic link token from URL",
        example="abc123def456..."
    )
    
    @field_validator('token')
    @classmethod
    def validate_token(cls, v: str) -> str:
        """Validate token format."""
        if not v or len(v) < 10:
            raise ValueError('Invalid token format')
        return v.strip()


class VerifyMagicLinkResponse(BaseResponse):
    """Response model for magic link verification."""
    
    message: Optional[str] = Field(
        default=None,
        description="Verification result message",
        example="Magic link verified successfully"
    )
    
    email: Optional[str] = Field(
        default=None,
        description="Email associated with the magic link",
        example="user@company.com"
    )
    
    user_exists: Optional[bool] = Field(
        default=None,
        description="Whether the user already exists in the system",
        example=True
    )
    
    link_type: Optional[str] = Field(
        default=None,
        description="Type of magic link that was verified",
        example="email_login"
    )
    
    token_type: Optional[str] = Field(
        default=None,
        description="Token type (for existing users)",
        example="bearer"
    )
    
    expires_at: Optional[str] = Field(
        default=None,
        description="Token expiration timestamp"
    )
    
    account_status: Optional[str] = Field(
        default=None,
        description="Account status"
    )
    
    # Authentication tokens (if user exists and login successful)
    access_token: Optional[str] = Field(
        default=None,
        description="JWT access token (only for existing users)",
        example="eyJ0eXAiOiJKV1QiLCJhbGc..."
    )
    
    refresh_token: Optional[str] = Field(
        default=None,
        description="JWT refresh token (only for existing users)",
        example="eyJ0eXAiOiJKV1QiLCJhbGc..."
    )
    
    # User data (if authenticated)
    user: Optional[Dict[str, Any]] = Field(
        default=None,
        description="User data (only for existing users)"
    )
    
    account: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Account data (only for existing users)"
    )
    
    workspace: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Workspace data (only for existing users)"
    )
    
    iq_modules: Optional[Dict[str, Any]] = Field(
        default=None,
        description="IQ modules catalog (only for existing users)"
    )
    
    # Registration data (if user doesn't exist)
    registration_required: Optional[bool] = Field(
        default=None,
        description="Whether user needs to complete registration"
    )
    
    signup_token: Optional[str] = Field(
        default=None,
        description="Temporary signup session token (for new users only, expires in 10 minutes)"
    )
    
    expires_in_minutes: Optional[int] = Field(
        default=None,
        description="Signup token expiration time in minutes"
    )
    
    next_steps: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Next steps for registration flow"
    )
    
    context: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Additional context from magic link generation"
    )
    
    redirect_path: Optional[str] = Field(
        default=None,
        description="Path to redirect to after verification"
    )
    
    error_code: Optional[str] = Field(
        default=None,
        description="Error code for failed verification",
        example="TOKEN_EXPIRED"
    )


class SignupWithMagicLinkRequest(BaseRequest):
    """Request model for completing signup after magic link verification."""
    
    # Signup session token (from /verify endpoint response)
    token: str = Field(
        min_length=10,
        description="Signup session token from /verify endpoint (NOT the original magic link token)",
        example="abc123def456..."
    )
    
    # User details
    first_name: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=50,
        description="First name",
        example="John"
    )
    
    last_name: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=50,
        description="Last name",
        example="Doe"
    )
    
    password: Optional[str] = Field(
        default=None,
        min_length=8,
        description="Password (optional for passwordless accounts)",
        example="MySecurePassword123"
    )
    
    # Company details (optional - auto-generated if not provided)
    company_name: Optional[str] = Field(
        default=None,
        min_length=2,
        max_length=100,
        description="Company name (auto-generated from email if not provided)",
        example="Acme Corp"
    )
    
    slug: Optional[str] = Field(
        default=None,
        min_length=2,
        max_length=100,
        pattern="^[a-z0-9-]+$",
        description="URL slug (auto-generated from company name if not provided)",
        example="acme-corp"
    )
    
    # Regional settings (optional - auto-detected)
    country: Optional[str] = Field(
        default=None,
        description="Country code (ISO 3166-1 alpha-3)",
        example="USA"
    )
    
    currency: Optional[str] = Field(
        default=None,
        description="Currency code (ISO 4217)",
        example="USD"
    )
    
    timezone: Optional[str] = Field(
        default=None,
        description="Timezone",
        example="America/New_York"
    )
    
    language: Optional[str] = Field(
        default=None,
        description="Language code",
        example="en-US"
    )
    
    @field_validator('token')
    @classmethod
    def validate_token(cls, v: str) -> str:
        """Validate token format."""
        if not v or len(v) < 10:
            raise ValueError('Invalid token format')
        return v.strip()


class MagicLinkStatusResponse(BaseResponse):
    """Response model for magic link status check (admin/debugging)."""
    
    has_active_link: bool = Field(
        description="Whether there is an active magic link",
        example=True
    )
    
    created_at: Optional[str] = Field(
        default=None,
        description="When the magic link was created",
        example="2025-01-15T10:30:00Z"
    )
    
    expires_at: Optional[str] = Field(
        default=None,
        description="When the magic link expires",
        example="2025-01-15T10:45:00Z"
    )
    
    used: Optional[bool] = Field(
        default=None,
        description="Whether the magic link has been used"
    )
    
    link_type: Optional[str] = Field(
        default=None,
        description="Type of magic link",
        example="email_login"
    )
    
    rate_limit_count: int = Field(
        description="Number of requests in current rate limit window",
        example=2
    )
    
    max_requests_per_hour: int = Field(
        description="Maximum requests allowed per hour",
        example=5
    )

