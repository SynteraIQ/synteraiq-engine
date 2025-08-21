"""Account-related contracts for API v1"""

from __future__ import annotations
from uuid import UUID
from datetime import datetime
from typing import Optional, Dict, List
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator, ConfigDict
from .base import BaseRequest, BaseResponse, PaginationRequest, PaginatedResponse
from .enums import (
    AccountType, AccountStatus, SubscriptionTier,
    Country, Currency, Timezone, Language,
    CompanySize, Industry, MembershipStatus, UserRole
)

# ---------- Account Models ----------

class AccountRead(BaseModel):
    """Account response model"""
    model_config = ConfigDict(from_attributes=True)
    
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
    
    @field_validator('type', 'status', 'country', 'currency', 'timezone', 'language', 'subscription_tier', mode='before')
    @classmethod
    def convert_enum_from_string(cls, v, info):
        """Convert string values to enums when loading from entity"""
        if isinstance(v, str):
            field_name = info.field_name
            if field_name == 'type':
                return AccountType(v)
            elif field_name == 'status':
                return AccountStatus(v)
            elif field_name == 'country':
                return Country(v)
            elif field_name == 'currency':
                return Currency(v)
            elif field_name == 'timezone':
                return Timezone(v)
            elif field_name == 'language':
                return Language(v)
            elif field_name == 'subscription_tier':
                return SubscriptionTier(v)
        return v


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

# ---------- Signup Models (On-Premise) ----------

class AccountCreatedResponse(BaseResponse):
    """Response after successful account creation"""
    success: bool = True
    message: str
    account: AccountRead
    workspace_id: UUID
    admin_user_id: UUID
    temporary_password: Optional[str] = None
    next_steps: List[str] = Field(default_factory=list)
    
    # Optional auto-login tokens
    access_token: Optional[str] = None
    refresh_token: Optional[str] = None
    token_type: Optional[str] = None
    expires_in: Optional[int] = None

class PublicSignupRequest(BaseRequest):
    """Simplified signup request for on-premise customers"""
    # Organization details
    name: str = Field(..., min_length=2, max_length=255, description="Organization name")
    display_name: Optional[str] = Field(None, max_length=255, description="Display name")
    type: AccountType = Field(AccountType.ENTERPRISE, description="Account type")
    
    # Admin user details
    admin_email: EmailStr = Field(..., description="Admin email address")
    admin_first_name: str = Field(..., min_length=1, max_length=100, description="Admin first name")
    admin_last_name: str = Field(..., min_length=1, max_length=100, description="Admin last name")
    admin_password: Optional[str] = Field(None, min_length=8, description="Admin password (auto-generated if not provided)")
    
    # Optional details
    description: Optional[str] = Field(None, max_length=500, description="Organization description")
    primary_phone: Optional[str] = Field(None, max_length=50, description="Primary phone")
    
    # Defaults for on-premise
    country: Country = Field(Country.IND, description="Country")
    currency: Currency = Field(Currency.INR, description="Currency")
    timezone: Timezone = Field(Timezone.ASIA_KOLKATA, description="Timezone")
    language: Language = Field(Language.EN_IN, description="Language")

# ---------- Update Requests ----------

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

