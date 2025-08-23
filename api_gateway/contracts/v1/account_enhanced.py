"""
Enhanced account management contracts.

Provides contracts for:
- Account CRUD operations
- Account settings and configuration
- Billing and subscription management
- Account analytics and usage
"""

from __future__ import annotations
from typing import Optional, List, Dict, Any, Literal
from datetime import datetime, date
from decimal import Decimal
from uuid import UUID
from pydantic import BaseModel, EmailStr, Field, field_validator, HttpUrl, ConfigDict

from .base import BaseRequest, BaseResponse, PaginationRequest, PaginatedResponse
from .enums import AccountStatus, AccountType, BillingPlan, Currency


# ========== Account Models ==========

class AccountBase(BaseModel):
    """Base account fields."""
    name: str = Field(..., min_length=1, max_length=255, description="Account name")
    slug: str = Field(..., min_length=2, max_length=50, pattern="^[a-z0-9-]+$", description="URL-friendly identifier")
    type: AccountType = Field(AccountType.ORGANIZATION, description="Account type")
    description: Optional[str] = Field(None, max_length=1000)
    website: Optional[HttpUrl] = None
    logo_url: Optional[HttpUrl] = None
    primary_color: Optional[str] = Field(None, pattern="^#[0-9A-Fa-f]{6}$", description="Brand color hex code")
    
    # Contact information
    contact_email: Optional[EmailStr] = None
    contact_phone: Optional[str] = Field(None, max_length=20)
    contact_name: Optional[str] = Field(None, max_length=255)
    
    # Address
    address_line1: Optional[str] = Field(None, max_length=255)
    address_line2: Optional[str] = Field(None, max_length=255)
    city: Optional[str] = Field(None, max_length=100)
    state: Optional[str] = Field(None, max_length=100)
    postal_code: Optional[str] = Field(None, max_length=20)
    country: Optional[str] = Field(None, max_length=2, description="ISO 3166-1 alpha-2 country code")
    
    # Business information
    tax_id: Optional[str] = Field(None, max_length=50, description="Tax/VAT ID")
    industry: Optional[str] = Field(None, max_length=100)
    employee_count: Optional[str] = Field(None, description="Employee range (e.g., '10-50')")
    annual_revenue: Optional[str] = Field(None, description="Revenue range")


class AccountRead(AccountBase):
    """Account response model."""
    id: UUID
    status: AccountStatus
    created_at: datetime
    updated_at: datetime
    created_by: Optional[UUID] = None
    
    # Settings
    settings: Dict[str, Any] = Field(default_factory=dict)
    features: Dict[str, bool] = Field(default_factory=dict)
    
    # Billing
    billing_plan: BillingPlan = BillingPlan.FREE
    billing_status: str = "active"
    trial_ends_at: Optional[datetime] = None
    
    # Usage
    user_count: int = 0
    workspace_count: int = 0
    storage_used_mb: int = 0
    api_calls_this_month: int = 0
    
    # Limits
    max_users: Optional[int] = None
    max_workspaces: Optional[int] = None
    max_storage_mb: Optional[int] = None
    max_api_calls_per_month: Optional[int] = None


class AccountCreate(AccountBase):
    """Create account request."""
    admin_email: EmailStr = Field(..., description="Initial admin user email")
    admin_password: str = Field(..., min_length=8, description="Initial admin password")
    admin_first_name: str = Field(..., min_length=1, max_length=100)
    admin_last_name: str = Field(..., min_length=1, max_length=100)
    
    # Optional setup
    timezone: str = Field("UTC", description="Account default timezone")
    locale: str = Field("en-US", description="Account default locale")
    currency: Currency = Field(Currency.USD, description="Default currency")
    
    # Initial configuration
    enable_mfa: bool = Field(False, description="Require MFA for all users")
    enable_sso: bool = Field(False, description="Enable SSO")
    allowed_email_domains: List[str] = Field(default_factory=list, description="Restrict signups to these domains")


class AccountUpdate(BaseRequest):
    """Update account request."""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=1000)
    website: Optional[HttpUrl] = None
    logo_url: Optional[HttpUrl] = None
    primary_color: Optional[str] = Field(None, pattern="^#[0-9A-Fa-f]{6}$")
    
    # Contact information
    contact_email: Optional[EmailStr] = None
    contact_phone: Optional[str] = Field(None, max_length=20)
    contact_name: Optional[str] = Field(None, max_length=255)
    
    # Address
    address_line1: Optional[str] = Field(None, max_length=255)
    address_line2: Optional[str] = Field(None, max_length=255)
    city: Optional[str] = Field(None, max_length=100)
    state: Optional[str] = Field(None, max_length=100)
    postal_code: Optional[str] = Field(None, max_length=20)
    country: Optional[str] = Field(None, max_length=2)
    
    # Business information
    tax_id: Optional[str] = Field(None, max_length=50)
    industry: Optional[str] = Field(None, max_length=100)
    employee_count: Optional[str] = None
    annual_revenue: Optional[str] = None


# ========== Account Operations ==========

class CreateAccountRequest(AccountCreate):
    """Complete account creation request."""
    accept_terms: bool = Field(..., description="User accepts terms of service")
    accept_privacy: bool = Field(..., description="User accepts privacy policy")
    marketing_consent: bool = Field(False, description="Consent to marketing communications")
    
    @field_validator('accept_terms', 'accept_privacy')
    @classmethod
    def must_accept(cls, v):
        if not v:
            raise ValueError('Must accept terms and privacy policy')
        return v


class CreateAccountResponse(BaseResponse):
    """Account creation response."""
    account: AccountRead
    admin_user_id: UUID
    workspace_id: UUID = Field(..., description="Default workspace created")
    access_token: str = Field(..., description="Admin user access token")
    refresh_token: str = Field(..., description="Admin user refresh token")
    next_steps: List[str] = Field(default_factory=list, description="Suggested onboarding steps")


class GetAccountResponse(BaseResponse):
    """Single account response."""
    account: AccountRead


class UpdateAccountResponse(BaseResponse):
    """Account update response."""
    account: AccountRead
    changes_applied: List[str] = Field(default_factory=list, description="Fields that were updated")


class DeleteAccountRequest(BaseRequest):
    """Delete account request (soft delete)."""
    confirmation_text: str = Field(..., description="User must type account name to confirm")
    reason: Optional[str] = Field(None, max_length=500, description="Deletion reason")
    feedback: Optional[str] = Field(None, max_length=1000, description="Additional feedback")
    
    # Data handling
    export_data: bool = Field(True, description="Export data before deletion")
    delete_immediately: bool = Field(False, description="Skip grace period")


class DeleteAccountResponse(BaseResponse):
    """Account deletion response."""
    deleted: bool
    deletion_date: datetime = Field(..., description="When account will be permanently deleted")
    grace_period_days: int = Field(30, description="Days before permanent deletion")
    export_url: Optional[str] = Field(None, description="Data export download URL")


# ========== Account Settings ==========

class AccountSettings(BaseModel):
    """Account-wide settings."""
    # Security
    require_mfa: bool = False
    allowed_email_domains: List[str] = Field(default_factory=list)
    password_policy: Dict[str, Any] = Field(default_factory=dict)
    session_timeout_minutes: int = 30
    max_login_attempts: int = 5
    
    # Defaults
    default_timezone: str = "UTC"
    default_locale: str = "en-US"
    default_currency: Currency = Currency.USD
    default_date_format: str = "YYYY-MM-DD"
    default_time_format: str = "24h"
    
    # Features
    enable_api_access: bool = True
    enable_webhooks: bool = False
    enable_audit_logs: bool = True
    enable_data_export: bool = True
    
    # Notifications
    notification_email: Optional[EmailStr] = None
    send_daily_digest: bool = False
    send_weekly_report: bool = True
    send_billing_alerts: bool = True
    
    # Integrations
    slack_webhook_url: Optional[HttpUrl] = None
    teams_webhook_url: Optional[HttpUrl] = None
    custom_webhook_url: Optional[HttpUrl] = None


class UpdateAccountSettingsRequest(BaseRequest):
    """Update account settings."""
    settings: AccountSettings


class UpdateAccountSettingsResponse(BaseResponse):
    """Settings update response."""
    settings: AccountSettings
    changes_applied: List[str]
    requires_restart: bool = False


# ========== Billing & Subscription ==========

class BillingInfo(BaseModel):
    """Billing information."""
    # Payment method
    payment_method_type: Optional[Literal["card", "bank", "invoice"]] = None
    payment_method_last4: Optional[str] = None
    payment_method_brand: Optional[str] = None
    
    # Billing address
    billing_email: Optional[EmailStr] = None
    billing_name: Optional[str] = None
    billing_address: Optional[Dict[str, str]] = None
    tax_id: Optional[str] = None
    
    # Subscription
    current_plan: BillingPlan
    billing_cycle: Literal["monthly", "yearly"] = "monthly"
    next_billing_date: Optional[date] = None
    amount_due: Optional[Decimal] = None
    currency: Currency = Currency.USD
    
    # Usage
    current_usage: Dict[str, int] = Field(default_factory=dict)
    usage_limits: Dict[str, int] = Field(default_factory=dict)
    overage_charges: Optional[Decimal] = None


class UpdateBillingRequest(BaseRequest):
    """Update billing information."""
    payment_token: Optional[str] = Field(None, description="Payment method token from payment processor")
    billing_email: Optional[EmailStr] = None
    billing_name: Optional[str] = None
    billing_address: Optional[Dict[str, str]] = None
    tax_id: Optional[str] = None


class UpdateBillingResponse(BaseResponse):
    """Billing update response."""
    billing_info: BillingInfo
    payment_method_updated: bool
    next_charge_amount: Optional[Decimal] = None


class ChangePlanRequest(BaseRequest):
    """Change subscription plan."""
    new_plan: BillingPlan
    billing_cycle: Literal["monthly", "yearly"]
    apply_immediately: bool = Field(False, description="Apply change now vs next billing cycle")
    promo_code: Optional[str] = None


class ChangePlanResponse(BaseResponse):
    """Plan change response."""
    old_plan: BillingPlan
    new_plan: BillingPlan
    effective_date: date
    prorated_amount: Optional[Decimal] = None
    next_charge_amount: Decimal
    features_gained: List[str] = Field(default_factory=list)
    features_lost: List[str] = Field(default_factory=list)


# ========== Usage & Analytics ==========

class AccountUsageStats(BaseModel):
    """Account usage statistics."""
    period_start: datetime
    period_end: datetime
    
    # Users
    total_users: int
    active_users: int
    new_users: int
    
    # Activity
    total_logins: int
    unique_logins: int
    api_calls: int
    
    # Storage
    storage_used_mb: int
    files_uploaded: int
    
    # Features
    workspaces_created: int
    projects_created: int
    workflows_executed: int
    
    # Trends
    growth_rate: float = Field(0.0, description="Percentage growth from previous period")
    most_active_day: Optional[str] = None
    most_active_hour: Optional[int] = None


class GetAccountUsageRequest(PaginationRequest):
    """Get account usage statistics."""
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    granularity: Literal["hourly", "daily", "weekly", "monthly"] = "daily"
    metrics: Optional[List[str]] = Field(None, description="Specific metrics to include")


class GetAccountUsageResponse(BaseResponse):
    """Usage statistics response."""
    stats: AccountUsageStats
    time_series: List[Dict[str, Any]] = Field(default_factory=list, description="Time series data")
    comparisons: Dict[str, float] = Field(default_factory=dict, description="Period-over-period comparisons")


# ========== Account Lists ==========

class ListAccountsRequest(PaginationRequest):
    """List accounts (admin only)."""
    search: Optional[str] = Field(None, description="Search term")
    status: Optional[AccountStatus] = None
    type: Optional[AccountType] = None
    plan: Optional[BillingPlan] = None
    created_after: Optional[datetime] = None
    created_before: Optional[datetime] = None


class ListAccountsResponse(PaginatedResponse[AccountRead]):
    """Paginated account list."""
    summary: Dict[str, Any] = Field(default_factory=dict, description="Summary statistics")


# ========== Account Invitations ==========

class AccountInvitation(BaseModel):
    """Account invitation model."""
    id: UUID
    email: EmailStr
    role: str
    invited_by: UUID
    invited_at: datetime
    expires_at: datetime
    status: Literal["pending", "accepted", "expired", "cancelled"]
    invitation_url: Optional[str] = None


class InviteToAccountRequest(BaseRequest):
    """Invite user to account."""
    email: EmailStr
    role: str = Field("member", description="Initial role")
    workspace_ids: Optional[List[UUID]] = Field(None, description="Workspaces to grant access to")
    personal_message: Optional[str] = Field(None, max_length=500)
    skip_email: bool = Field(False, description="Don't send invitation email")


class InviteToAccountResponse(BaseResponse):
    """Invitation response."""
    invitation: AccountInvitation
    email_sent: bool


class ListInvitationsRequest(PaginationRequest):
    """List account invitations."""
    status: Optional[Literal["pending", "accepted", "expired", "cancelled"]] = None
    email: Optional[EmailStr] = None


class ListInvitationsResponse(PaginatedResponse[AccountInvitation]):
    """Paginated invitation list."""
    pending_count: int
    expired_count: int


class ResendInvitationRequest(BaseRequest):
    """Resend an invitation."""
    invitation_id: UUID


class ResendInvitationResponse(BaseResponse):
    """Resend confirmation."""
    email_sent: bool
    expires_at: datetime


class CancelInvitationRequest(BaseRequest):
    """Cancel an invitation."""
    invitation_id: UUID
    reason: Optional[str] = None


class CancelInvitationResponse(BaseResponse):
    """Cancellation confirmation."""
    cancelled: bool