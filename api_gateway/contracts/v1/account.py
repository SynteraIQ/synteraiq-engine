"""Account-related contracts for API v1"""

from __future__ import annotations
from uuid import UUID
from datetime import datetime
from typing import Optional, Dict
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator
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
    
    @field_validator('slug')
    @classmethod
    def validate_slug_not_reserved(cls, v: str) -> str:
        """Ensure slug isn't a reserved word and normalize it"""
        RESERVED_SLUGS = {
            'api', 'admin', 'www', 'mail', 'ftp', 'app', 'dashboard',
            'auth', 'login', 'signup', 'register', 'account', 'accounts',
            'workspace', 'workspaces', 'user', 'users', 'settings',
            'billing', 'subscription', 'help', 'support', 'docs', 'blog'
        }
        
        slug_lower = v.lower().strip()
        if slug_lower in RESERVED_SLUGS:
            raise ValueError(f"'{v}' is a reserved slug and cannot be used")
        
        # Additional validation: no double hyphens
        if '--' in slug_lower:
            raise ValueError("Slug cannot contain consecutive hyphens")
        
        # Ensure it doesn't start or end with hyphen
        if slug_lower.startswith('-') or slug_lower.endswith('-'):
            raise ValueError("Slug cannot start or end with a hyphen")
            
        return slug_lower
    
    @field_validator('admin_password')
    @classmethod
    def validate_password_strength(cls, v: Optional[str]) -> Optional[str]:
        """Ensure password meets security requirements"""
        if v is None:
            return v  # Optional, will be generated if not provided
            
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters long")
        
        # Check for complexity
        has_upper = any(c.isupper() for c in v)
        has_lower = any(c.islower() for c in v)
        has_digit = any(c.isdigit() for c in v)
        has_special = any(c in '!@#$%^&*()_+-=[]{}|;:,.<>?' for c in v)
        
        if not (has_upper and has_lower and has_digit):
            raise ValueError(
                "Password must contain at least one uppercase letter, "
                "one lowercase letter, and one digit"
            )
        
        # Warn if no special character (but don't enforce)
        if not has_special:
            # In production, you might want to enforce this
            pass
            
        return v
    
    @model_validator(mode='after')
    def validate_type_tier_compatibility(self) -> 'CreateAccountRequest':
        """Ensure account type and subscription tier are compatible"""
        # Demo accounts must use trial subscription
        if self.type == AccountType.DEMO and self.subscription_tier != SubscriptionTier.TRIAL:
            raise ValueError("Demo accounts must use trial subscription tier")
        
        # Internal accounts should use custom or enterprise tier
        if self.type == AccountType.INTERNAL and self.subscription_tier == SubscriptionTier.TRIAL:
            raise ValueError("Internal accounts should not use trial subscription tier")
        
        # Enterprise accounts should have higher limits
        if self.type == AccountType.ENTERPRISE:
            if self.max_users < 100:
                self.max_users = 100  # Minimum for enterprise
            if self.max_workspaces < 20:
                self.max_workspaces = 20  # Minimum for enterprise
        
        return self
    
    @model_validator(mode='after')
    def validate_localization_consistency(self) -> 'CreateAccountRequest':
        """Ensure country, currency, and timezone are consistent"""
        # Map expected combinations
        COUNTRY_DEFAULTS = {
            Country.IND: (Currency.INR, Timezone.ASIA_KOLKATA, Language.EN_IN),
            Country.USA: (Currency.USD, Timezone.AMERICA_NEW_YORK, Language.EN_US),
            Country.GBR: (Currency.GBP, Timezone.EUROPE_LONDON, Language.EN_GB),
        }
        
        if self.country in COUNTRY_DEFAULTS:
            expected_currency, expected_tz, expected_lang = COUNTRY_DEFAULTS[self.country]
            
            # Warn if currency doesn't match country (but allow it)
            if self.currency != expected_currency:
                # Log warning in production
                pass
        
        return self
    
    @field_validator('primary_phone')
    @classmethod
    def validate_phone_format(cls, v: Optional[str]) -> Optional[str]:
        """Basic phone number validation"""
        if v is None:
            return v
            
        # Remove common formatting characters
        cleaned = v.replace(' ', '').replace('-', '').replace('(', '').replace(')', '')
        
        # Must start with + or digit
        if not cleaned or (not cleaned[0].isdigit() and cleaned[0] != '+'):
            raise ValueError("Invalid phone number format")
        
        # Check if rest are digits
        rest = cleaned[1:] if cleaned[0] == '+' else cleaned
        if not rest.isdigit():
            raise ValueError("Phone number must contain only digits")
        
        # Length check (international numbers can vary, but set reasonable limits)
        if len(rest) < 7 or len(rest) > 15:
            raise ValueError("Phone number must be between 7 and 15 digits")
            
        return cleaned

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
    
    @field_validator('primary_phone')
    @classmethod
    def validate_phone_format(cls, v: Optional[str]) -> Optional[str]:
        """Reuse phone validation from CreateAccountRequest"""
        if v is None:
            return v
            
        cleaned = v.replace(' ', '').replace('-', '').replace('(', '').replace(')', '')
        
        if not cleaned or (not cleaned[0].isdigit() and cleaned[0] != '+'):
            raise ValueError("Invalid phone number format")
        
        rest = cleaned[1:] if cleaned[0] == '+' else cleaned
        if not rest.isdigit():
            raise ValueError("Phone number must contain only digits")
        
        if len(rest) < 7 or len(rest) > 15:
            raise ValueError("Phone number must be between 7 and 15 digits")
            
        return cleaned
    
    @model_validator(mode='after')
    def validate_at_least_one_field(self) -> 'UpdateAccountRequest':
        """Ensure at least one field is being updated"""
        update_fields = [
            self.name, self.display_name, self.description,
            self.primary_email, self.primary_phone,
            self.tax_id, self.industry, self.company_size,
            self.regulatory_region, self.timezone, self.language,
            self.ui_labels, self.settings
        ]
        
        if not any(field is not None for field in update_fields):
            raise ValueError("At least one field must be provided for update")
        
        return self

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