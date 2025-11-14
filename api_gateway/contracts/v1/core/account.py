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
from pydantic import BaseModel, Field, field_validator, model_validator, ConfigDict

from ..base import BaseRequest, BaseResponse
from api_gateway.contracts.v1.common.settings import AccountSettings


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
    
    # Account Settings
    settings: Optional[AccountSettings] = Field(
        default_factory=AccountSettings,
        description="Account settings including features and IQ modules"
    )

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
    """Update account details."""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=500)
    settings: Optional[AccountSettings] = Field(None, description="Updated account settings")

    # Regional settings (direct update)
    currency: Optional[str] = Field(None, description="Currency code (INR, USD, EUR, GBP)")
    timezone: Optional[str] = Field(None, description="Timezone (e.g., Asia/Kolkata, America/New_York)")
    language: Optional[str] = Field(None, description="Language locale (e.g., en-IN, en-US)")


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
    
    # Account Settings - comprehensive configuration
    settings: Optional[AccountSettings] = Field(
        default_factory=AccountSettings,
        description="Account settings including features, IQ modules, and regional configuration"
    )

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


# ==================== Signup Contracts ====================

class SignupRequest(BaseRequest):
    # User details (required)
    email: str = Field(..., description="Admin email", examples=["user@company.com"])
    password: Optional[str] = Field(None, min_length=8, description="Password (minimum 8 characters, not required for Azure SSO users)", examples=["MyPassword123"])
    
    # Azure SSO fields (optional)
    azure_token: Optional[str] = Field(None, description="Azure JWT token for SSO users")
    azure_id: Optional[str] = Field(None, description="Azure user ID (oid)")
    tenant_id: Optional[str] = Field(None, description="Azure tenant ID")
    first_name: Optional[str] = Field(None, description="First name", examples=["John"])
    last_name: Optional[str] = Field(None, description="Last name", examples=["Doe"])

    # Company details (optional - auto-generated if not provided)
    company_name: Optional[str] = Field(
        None,
        min_length=2,
        max_length=100,
        description="Company name (auto-generated from email if not provided)",
        examples=["Acme Corp"]
    )
    slug: Optional[str] = Field(
        None,
        min_length=2,
        max_length=100,
        pattern="^[a-z0-9-]+$",
        description="URL slug (auto-generated from company name if not provided)",
        examples=["acme-corp"]
    )

    # Regional settings (optional - auto-detected from email domain)
    country: Optional[str] = Field(
        None,
        description="Country code (ISO 3166-1 alpha-3). Auto-detected: .in->IND, others->USA",
        examples=["USA"]
    )
    currency: Optional[str] = Field(
        None,
        description="Currency code (ISO 4217). Auto-detected: .in->INR, others->USD",
        examples=["USD"]
    )
    timezone: Optional[str] = Field(
        None,
        description="Timezone. Auto-detected: .in->Asia/Kolkata, others->America/New_York",
        examples=["America/New_York"]
    )
    language: Optional[str] = Field(
        None,
        description="Language code. Auto-detected: .in->en-IN, others->en-US",
        examples=["en-US"]
    )

    # Override BaseRequest fields to hide them from primary examples
    idempotency_key: Optional[str] = Field(
        None,
        min_length=8,
        max_length=128,
        description="Optional idempotency key for safe retries"
    )
    client_version: Optional[str] = Field(
        None,
        description="Optional client version for analytics"
    )

    @field_validator('password')
    @classmethod
    def validate_password_strength(cls, v: Optional[str]) -> Optional[str]:
        """Validate password strength if provided."""
        if v is not None and len(v) < 8:
            raise ValueError("Password must be at least 8 characters long")
        return v

    @model_validator(mode='after')
    def validate_password_or_azure(self) -> 'SignupRequest':
        """Validate that either password or Azure SSO fields are provided."""
        if self.password is None:
            # If no password, all Azure SSO fields must be provided
            if not self.azure_token or not self.azure_id or not self.tenant_id:
                raise ValueError(
                    'Either password or all Azure SSO fields (azure_token, azure_id, tenant_id) must be provided'
                )
        return self

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "title": "Regular Signup",
                    "description": "Standard email/password registration",
                    "value": {
                        "email": "user@company.com",
                        "password": "MyPassword123",
                        "first_name": "John",
                        "last_name": "Doe",
                        "company_name": "Acme Corp"
                    }
                },
                {
                    "title": "Azure SSO Signup",
                    "description": "Registration with Azure SSO",
                    "value": {
                        "email": "john@beezops.ai",
                        "first_name": "Joe",
                        "last_name": "C",
                        "company_name": "BeezOps AI",
                        "azure_token": "eyJ0eXAiOiJKV1QiLCJhbGciOiJSUzI1NiIs...",
                        "azure_id": "df5b6673-ce72-4c27-bcfb-11454a5b5628",
                        "tenant_id": "4560f567-bd87-4ab4-9122-16a16b37f210"
                    }
                }
            ]
        }
    )


class UserResponse(BaseModel):
    """User info in responses."""
    id: UUID
    email: str
    first_name: Optional[str] = None
    last_name: Optional[str] = None

class TokenResponse(BaseModel):
    """Token info in responses."""
    access: str

class SignupResponse(BaseResponse):
    account: AccountResponse
    user: UserResponse
    tokens: TokenResponse


# ==================== Setup Contracts ====================

class SetupRequest(BaseRequest):
    """Complete account setup - only account-specific information, no workspace creation"""
    company_name: str = Field(..., min_length=2, max_length=100, description="Company name", example="Acme Corp")
    slug: str = Field(..., min_length=2, max_length=100, pattern="^[a-z0-9-]+$", description="URL slug (lowercase letters, numbers, hyphens only)", example="acme-corp")


class SetupResponse(BaseResponse):
    """Account setup completion response"""
    account: Dict[str, Any]
    tokens: Optional[Dict[str, str]] = None


# ==================== Account List & Get Contracts ====================

class AccountListRequest(BaseRequest):
    """Contract for listing accounts with filters and pagination"""
    
    # Pagination
    page: int = Field(
        1,
        ge=1,
        description="Page number"
    )
    
    page_size: int = Field(
        20,
        ge=1,
        le=100,
        description="Items per page"
    )
    
    # Search
    search: Optional[str] = Field(
        None,
        max_length=255,
        description="Search in account name, slug, or email"
    )
    
    # Filters
    status: Optional[str] = Field(
        None,
        description="Filter by account status (trial, active, inactive, suspended)"
    )
    
    type: Optional[str] = Field(
        None,
        description="Filter by account type (business, personal, enterprise)"
    )
    
    subscription_tier: Optional[str] = Field(
        None,
        description="Filter by subscription tier (trial, professional, enterprise)"
    )
    
    country: Optional[str] = Field(
        None,
        description="Filter by country code"
    )
    
    # Date filters
    created_after: Optional[datetime] = Field(
        None,
        description="Filter accounts created after this date"
    )
    
    created_before: Optional[datetime] = Field(
        None,
        description="Filter accounts created before this date"
    )
    
    # Sorting
    sort_by: str = Field(
        "created_at",
        description="Sort field: created_at, updated_at, name, user_count"
    )
    
    sort_order: str = Field(
        "desc",
        description="Sort order: asc or desc"
    )
    
    class Config:
        title = "Account List Request"
        description = "Contract for listing accounts with filters and pagination"


class AccountListItemResponse(BaseModel):
    """Streamlined account response for list views"""
    
    # Core Fields
    id: str  # String for UI consistency
    name: str
    slug: str
    display_name: Optional[str] = None
    description: Optional[str] = None
    
    # Status & Type
    status: str
    status_label: str = Field(..., description="Human-readable status")
    status_semantic: str = Field(..., description="Semantic status for UI styling")
    type: str
    subscription_tier: str
    subscription_tier_label: str = Field(..., description="Human-readable subscription tier")
    
    # Regional Info
    country: str
    country_label: str = Field(..., description="Human-readable country name")
    currency: str
    timezone: str
    language: str
    
    # Stats
    user_count: int = 0
    workspace_count: int = 0
    
    # Dates
    created_at: datetime
    updated_at: datetime
    created_at_display: str = Field(..., description="Formatted creation date")
    created_at_relative: str = Field(..., description="Relative time")
    updated_at_display: str = Field(..., description="Formatted update date")
    updated_at_relative: str = Field(..., description="Relative update time")
    
    # Admin User Info
    admin_user_name: Optional[str] = None
    admin_user_email: Optional[str] = None
    
    # Flags
    is_active: bool
    has_workspaces: bool
    
    class Config:
        title = "Account List Item"
        description = "Lightweight account info for list views"


class AccountListResponse(BaseModel):
    """Contract for paginated account list"""
    
    success: bool = True
    
    data: Dict[str, Any] = Field(
        ...,
        description="Response data containing items and pagination"
    )
    
    # Will contain:
    # - items: List[AccountListItemResponse] 
    # - total: int
    # - page: int
    # - page_size: int  
    # - total_pages: int
    # - has_next: bool
    # - has_prev: bool
    
    class Config:
        title = "Account List Response"
        description = "Paginated list of accounts"


class AccountDetailResponse(BaseModel):
    """Complete account details response"""
    
    success: bool = True
    data: AccountResponse
    
    class Config:
        title = "Account Detail Response"
        description = "Complete account details"


