"""Account-related contracts for API v1"""

from __future__ import annotations
from uuid import UUID
from datetime import datetime
from typing import Optional, Dict
from pydantic import BaseModel, EmailStr, Field
from .base import BaseRequest, BaseResponse, PaginationRequest, PaginatedResponse
from .enums import (
    AccountType, AccountStatus, SubscriptionTier,
    Country, Currency, Timezone, Language,
    CompanySize, Industry, MembershipStatus, UserRole
)

# ---------- Account Models ----------

class AccountRead(BaseModel):
    """Account response model"""
    id: UUID
    name: str
    slug: str
    display_name: str
    description: Optional[str] = None
    type: AccountType
    status: AccountStatus
    
    # Contact info
    primary_email: Optional[EmailStr] = None
    primary_phone: Optional[str] = None
    
    # Localization
    country: Country = Country.IND
    currency: Currency = Currency.INR
    timezone: Timezone = Timezone.ASIA_KOLKATA
    language: Language = Language.EN_IN
    
    # Subscription
    subscription_tier: SubscriptionTier
    max_workspaces: int
    max_users: int
    
    # Timestamps
    created_at: datetime
    updated_at: datetime

class AccountDetail(AccountRead):
    """Detailed account with additional info"""
    tax_id: Optional[str] = None
    industry: Optional[Industry] = None
    company_size: Optional[CompanySize] = None
    regulatory_region: Optional[str] = None
    
    # Statistics
    workspace_count: int = 0
    user_count: int = 0
    active_user_count: int = 0
    
    # Settings
    ui_labels: Dict = Field(default_factory=dict)
    settings: Dict = Field(default_factory=dict)
    metadata: Dict = Field(default_factory=dict)

# ---------- Account Request Models ----------

class CreateAccountRequest(BaseRequest):
    """Request to create a new account"""
    name: str = Field(..., min_length=2, max_length=255)
    slug: str = Field(..., min_length=2, max_length=100, pattern="^[a-z0-9-]+$")
    display_name: Optional[str] = Field(None, max_length=255)
    description: Optional[str] = Field(None, max_length=500)
    
    type: AccountType = Field(AccountType.BUSINESS)
    
    # Contact
    primary_email: Optional[EmailStr] = None
    primary_phone: Optional[str] = Field(None, max_length=50)
    
    # Localization (defaults)
    country: Country = Field(Country.IND)
    currency: Currency = Field(Currency.INR)
    timezone: Timezone = Field(Timezone.ASIA_KOLKATA)
    language: Language = Field(Language.EN_IN)
    
    # Subscription
    subscription_tier: SubscriptionTier = Field(SubscriptionTier.TRIAL)
    max_workspaces: int = Field(10, ge=1)
    max_users: int = Field(50, ge=1)
    
    # Admin user
    admin_email: EmailStr
    admin_first_name: str = Field(..., min_length=1, max_length=100)
    admin_last_name: str = Field(..., min_length=1, max_length=100)
    admin_password: Optional[str] = Field(None, min_length=8)

class UpdateAccountRequest(BaseRequest):
    """Request to update account details"""
    name: Optional[str] = Field(None, min_length=2, max_length=255)
    display_name: Optional[str] = Field(None, max_length=255)
    description: Optional[str] = Field(None, max_length=500)
    
    # Contact
    primary_email: Optional[EmailStr] = None
    primary_phone: Optional[str] = Field(None, max_length=50)
    
    # Business info
    tax_id: Optional[str] = Field(None, max_length=50)
    industry: Optional[Industry] = None
    company_size: Optional[CompanySize] = None
    regulatory_region: Optional[str] = Field(None, max_length=50)
    
    # Localization
    timezone: Optional[Timezone] = None
    language: Optional[Language] = None
    
    # Settings
    ui_labels: Optional[Dict] = None
    settings: Optional[Dict] = None

class AccountStatusUpdate(BaseRequest):
    """Update account status (admin only)"""
    status: AccountStatus
    reason: Optional[str] = Field(None, max_length=500)

class AccountSubscriptionUpdate(BaseRequest):
    """Update account subscription"""
    subscription_tier: SubscriptionTier
    max_workspaces: Optional[int] = Field(None, ge=1)
    max_users: Optional[int] = Field(None, ge=1)

# ---------- Account Query Models ----------

class AccountListRequest(PaginationRequest):
    """Request to list accounts with filters"""
    search: Optional[str] = Field(None, description="Search in name, slug, email")
    status: Optional[AccountStatus] = None
    type: Optional[AccountType] = None
    subscription_tier: Optional[SubscriptionTier] = None

# ---------- Account Response Models ----------

class AccountResponse(BaseResponse):
    """Single account response"""
    account: AccountRead

class AccountDetailResponse(BaseResponse):
    """Detailed account response"""
    account: AccountDetail

class AccountListResponse(PaginatedResponse[AccountRead]):
    """Paginated list of accounts"""
    pass

class AccountCreatedResponse(BaseResponse):
    """Response after creating an account"""
    account: AccountRead
    workspace_id: UUID
    admin_user_id: UUID
    temporary_password: Optional[str] = None

class AccountStatsResponse(BaseResponse):
    """Account statistics response"""
    account_id: UUID
    workspace_count: int
    user_count: int
    active_user_count: int
    storage_used_mb: float
    api_calls_month: int
    last_activity: datetime

# ---------- Account Member Models ----------

class AccountMember(BaseModel):
    """Member of an account"""
    user_id: UUID
    email: str
    first_name: str
    last_name: str
    role: UserRole
    status: MembershipStatus
    joined_at: datetime

class AccountMembersResponse(PaginatedResponse[AccountMember]):
    """Paginated list of account members"""
    pass

# ---------- Workspace Summary for Account ----------

class WorkspaceSummary(BaseModel):
    """Summary of workspace within account"""
    id: UUID
    name: str
    slug: str
    is_default: bool
    member_count: int
    created_at: datetime

class AccountWorkspacesResponse(PaginatedResponse[WorkspaceSummary]):
    """Paginated list of account workspaces"""
    pass