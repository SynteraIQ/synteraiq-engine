"""
Account contracts - All account-related operations.

Includes:
- Account CRUD operations
- Account signup with RBAC
- Account management
"""

from __future__ import annotations
from typing import Optional, List, Dict, Any
from datetime import datetime
from uuid import UUID
import re
from pydantic import BaseModel, Field, field_validator

from ..base import BaseRequest, BaseResponse


class AccountResponse(BaseModel):
    """Complete account info with regional settings."""
    id: UUID
    name: str
    slug: str
    display_name: Optional[str] = None
    description: Optional[str] = None
    type: str
    status: str
    subscription_tier: str
    created_at: datetime
    updated_at: datetime
    
    # Regional settings
    country: str
    currency: str
    timezone: str
    language: str
    
    # Basic stats
    user_count: int = 0
    workspace_count: int = 0


class CreateAccountRequest(BaseRequest):
    """Create account with admin user."""
    # Account info
    account_name: str = Field(..., min_length=1, max_length=255)
    account_slug: str = Field(..., min_length=2, max_length=50, pattern="^[a-z0-9-]+$")

    # Admin user
    admin_email: str = Field(..., description="Admin user email")
    admin_password: str = Field(..., min_length=8)

    @field_validator('admin_email')
    @classmethod
    def validate_admin_email(cls, v: str) -> str:
        """Validate email format."""
        email_regex = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(email_regex, v):
            raise ValueError('Invalid email format')
        return v.lower()
    admin_first_name: str = Field(..., min_length=1, max_length=100)
    admin_last_name: str = Field(..., min_length=1, max_length=100)


class CreateAccountResponse(BaseResponse):
    """Account created with admin user."""
    account: AccountResponse
    admin_user_id: UUID
    workspace_id: UUID  # Default workspace
    access_token: str  # Auto-login admin
    refresh_token: str


class GetAccountResponse(BaseResponse):
    """Get account details."""
    account: AccountResponse


class UpdateAccountRequest(BaseRequest):
    """Update account basics."""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    # Keep it simple for MVP - just name change allowed


# ==================== Account Signup Contracts ====================

class AccountSignupRequest(BaseModel):
    """Request model for account signup with RBAC integration."""

    # Company Information
    company_name: str = Field(
        ...,
        min_length=2,
        max_length=100,
        description="Legal company name",
        example="GMR Group"
    )

    company_slug: Optional[str] = Field(
        None,
        min_length=2,
        max_length=50,
        pattern="^[a-z0-9-]+$",
        description="URL-friendly identifier (auto-generated if not provided)",
        example="gmr-group"
    )

    industry: Optional[str] = Field(
        "general",
        max_length=50,
        description="Industry vertical",
        example="infrastructure"
    )

    # Admin User Information
    admin_email: str = Field(
        ...,
        description="Admin user email address",
        example="admin@gmrgroup.in"
    )

    @field_validator('admin_email')
    @classmethod
    def validate_signup_email(cls, v: str) -> str:
        """Validate email format."""
        email_regex = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(email_regex, v):
            raise ValueError('Invalid email format')
        return v.lower()

    admin_first_name: str = Field(
        ...,
        min_length=1,
        max_length=50,
        description="Admin user first name",
        example="Rajesh"
    )

    admin_last_name: str = Field(
        ...,
        min_length=1,
        max_length=50,
        description="Admin user last name",
        example="Kumar"
    )

    admin_password: str = Field(
        ...,
        min_length=8,
        max_length=128,
        description="Admin user password (must meet security requirements)",
        example="SecurePass@123"
    )

    # Workspace Configuration
    workspace_name: Optional[str] = Field(
        None,
        min_length=2,
        max_length=100,
        description="Initial workspace name (defaults to 'Main Workspace')",
        example="Hyderabad Airports"
    )

    # Subscription Configuration
    subscription_tier: str = Field(
        "trial",
        description="Subscription tier: trial, professional, enterprise",
        example="enterprise"
    )
    
    # Regional settings (optional - auto-detected from email domain)
    # .in domains -> India defaults, others -> USA defaults
    country: Optional[str] = Field(None, description="Country code (ISO 3166-1 alpha-3). Auto-detected: .in->IND, others->USA", example="USA")
    currency: Optional[str] = Field(None, description="Currency code (ISO 4217). Auto-detected: .in->INR, others->USD", example="USD") 
    timezone: Optional[str] = Field(None, description="Timezone. Auto-detected: .in->Asia/Kolkata, others->America/New_York", example="America/New_York")
    language: Optional[str] = Field(None, description="Language code. Auto-detected: .in->en-IN, others->en-US", example="en-US")

    @field_validator('company_slug')
    @classmethod
    def validate_slug(cls, v: Optional[str]) -> Optional[str]:
        """Validate slug format if provided."""
        if v and not v.replace('-', '').replace('_', '').isalnum():
            raise ValueError("Slug must contain only letters, numbers, hyphens and underscores")
        return v

    @field_validator('admin_password')
    @classmethod
    def validate_password_strength(cls, v: str) -> str:
        """Validate password meets minimum security requirements."""
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters long")

        has_upper = any(c.isupper() for c in v)
        has_lower = any(c.islower() for c in v)
        has_digit = any(c.isdigit() for c in v)

        if not (has_upper and has_lower and has_digit):
            raise ValueError(
                "Password must contain at least one uppercase letter, "
                "one lowercase letter, and one digit"
            )

        return v

    @field_validator('subscription_tier')
    @classmethod
    def validate_subscription_tier(cls, v: str) -> str:
        """Validate subscription tier."""
        valid_tiers = ['trial', 'professional', 'enterprise']
        if v not in valid_tiers:
            raise ValueError(f"Subscription tier must be one of: {', '.join(valid_tiers)}")
        return v


class AccountSignupResponse(BaseModel):
    """Response model for successful account signup."""

    success: bool = Field(True, description="Operation success status")
    message: str = Field(..., description="Success message")

    # Account Information
    account: Dict[str, Any] = Field(
        ...,
        description="Created account details"
    )

    # Admin User Information
    admin_user: Dict[str, Any] = Field(
        ...,
        description="Created admin user details"
    )

    # Workspace Information
    workspace: Dict[str, Any] = Field(
        ...,
        description="Created workspace details"
    )

    # RBAC Setup Summary
    rbac_setup: Dict[str, Any] = Field(
        ...,
        description="RBAC configuration summary"
    )

    # Next Steps
    next_steps: List[str] = Field(
        default_factory=list,
        description="Recommended next actions"
    )

    # Authentication Tokens (optional, for auto-login)
    access_token: Optional[str] = Field(
        None,
        description="JWT access token for immediate login"
    )

    refresh_token: Optional[str] = Field(
        None,
        description="JWT refresh token for session management"
    )


# ==================== Minimal Signup Contracts ====================

class SignupMinRequest(BaseRequest):
    email: str = Field(..., description="Admin email")
    password: str = Field(..., min_length=8)
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    
    # Regional settings (optional - auto-detected from email domain)
    # .in domains -> India defaults, others -> USA defaults
    country: Optional[str] = Field(None, description="Country code (ISO 3166-1 alpha-3). Auto-detected: .in->IND, others->USA", example="USA")
    currency: Optional[str] = Field(None, description="Currency code (ISO 4217). Auto-detected: .in->INR, others->USD", example="USD") 
    timezone: Optional[str] = Field(None, description="Timezone. Auto-detected: .in->Asia/Kolkata, others->America/New_York", example="America/New_York")
    language: Optional[str] = Field(None, description="Language code. Auto-detected: .in->en-IN, others->en-US", example="en-US")


class UserResponse(BaseModel):
    """User info in responses."""
    id: UUID
    email: str
    first_name: Optional[str] = None
    last_name: Optional[str] = None

class TokenResponse(BaseModel):
    """Token info in responses."""
    access: str

class SignupMinResponse(BaseResponse):
    account: AccountResponse
    user: UserResponse
    tokens: TokenResponse


# ==================== Setup Contracts ====================

class SetupRequest(BaseRequest):
    workspace_name: str = Field(..., min_length=2, max_length=100)
    company_name: Optional[str] = Field(None, min_length=2, max_length=100)
    company_slug: Optional[str] = Field(None, min_length=2, max_length=50, pattern="^[a-z0-9-]+$")
    workspace_admin_emails: Optional[List[str]] = Field(default=None)


class SetupResponse(BaseResponse):
    account: Dict[str, Any]
    workspace: Dict[str, Any]
    seeded: bool = True
    tokens: Optional[Dict[str, str]] = None


# ==================== Domain Enable/Disable ====================

class DomainEnableRequest(BaseRequest):
    domain: str = Field(..., description="Domain key, e.g., 'finance'")
    capex_admin_emails: Optional[List[str]] = None
    proposal_initiator_emails: Optional[List[str]] = None
    approver_emails: Optional[List[str]] = None


class DomainEnableResponse(BaseResponse):
    domain: str
    enabled: bool = True
    roles_seeded: List[str] = []
