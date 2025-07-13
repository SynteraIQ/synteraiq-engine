from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, EmailStr, validator
from uuid import UUID
import enum

from .enums import UserRole


class AccountStatus(str, enum.Enum):
    """Account status enumeration"""
    ACTIVE = "active"
    SUSPENDED = "suspended"
    PENDING = "pending"
    CANCELLED = "cancelled"


class SignupRequestStatus(str, enum.Enum):
    """Signup request status enumeration"""
    PENDING = "pending"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    PROVISIONED = "provisioned"
    CANCELLED = "cancelled"


# ============================================================================
# ACCOUNT SCHEMAS
# ============================================================================

class AccountBase(BaseModel):
    """Base account schema"""
    name: str
    slug: str
    description: Optional[str] = None
    email: EmailStr
    phone: Optional[str] = None
    website: Optional[str] = None
    address_line1: Optional[str] = None
    address_line2: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    postal_code: Optional[str] = None
    country: Optional[str] = None
    max_organizations: int = 1
    max_users_per_organization: int = 10
    subscription_plan: Optional[str] = None
    billing_email: Optional[EmailStr] = None


class AccountCreate(AccountBase):
    """Schema for creating an account"""
    status: Optional[AccountStatus] = None


class AccountUpdate(BaseModel):
    """Schema for updating an account"""
    name: Optional[str] = None
    description: Optional[str] = None
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    website: Optional[str] = None
    address_line1: Optional[str] = None
    address_line2: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    postal_code: Optional[str] = None
    country: Optional[str] = None
    status: Optional[AccountStatus] = None
    max_organizations: Optional[int] = None
    max_users_per_organization: Optional[int] = None
    subscription_plan: Optional[str] = None
    billing_email: Optional[EmailStr] = None


class AccountResponse(AccountBase):
    """Schema for account response"""
    id: UUID
    status: AccountStatus
    created_at: datetime
    updated_at: datetime
    created_by: Optional[UUID] = None

    class Config:
        from_attributes = True


# ============================================================================
# ACCOUNT SIGNUP REQUEST SCHEMAS
# ============================================================================

class AccountSignupRequestBase(BaseModel):
    """Base signup request schema"""
    organization_name: str
    contact_name: str
    contact_email: EmailStr
    contact_phone: Optional[str] = None
    intended_use: Optional[str] = None
    industry: Optional[str] = None
    company_size: Optional[str] = None


class AccountSignupRequestCreate(AccountSignupRequestBase):
    """Schema for creating a signup request"""
    pass


class AccountSignupRequestUpdate(BaseModel):
    """Schema for updating a signup request (admin only)"""
    status: Optional[SignupRequestStatus] = None
    review_notes: Optional[str] = None
    rejection_reason: Optional[str] = None


class AccountSignupRequestResponse(AccountSignupRequestBase):
    """Schema for signup request response"""
    id: UUID
    status: SignupRequestStatus
    submitted_at: datetime
    expires_at: Optional[datetime] = None
    reviewed_by: Optional[UUID] = None
    reviewed_at: Optional[datetime] = None
    review_notes: Optional[str] = None
    rejection_reason: Optional[str] = None
    provisioned_account_id: Optional[UUID] = None
    provisioned_at: Optional[datetime] = None
    extra_metadata: Optional[dict] = None

    class Config:
        from_attributes = True


# ============================================================================
# ACCOUNT ADMIN SCHEMAS
# ============================================================================

class AccountAdminBase(BaseModel):
    """Base account admin schema"""
    user_id: UUID
    can_manage_organizations: bool = True
    can_manage_billing: bool = True
    can_view_analytics: bool = True


class AccountAdminCreate(AccountAdminBase):
    """Schema for creating an account admin"""
    pass


class AccountAdminUpdate(BaseModel):
    """Schema for updating an account admin"""
    can_manage_organizations: Optional[bool] = None
    can_manage_billing: Optional[bool] = None
    can_view_analytics: Optional[bool] = None


class AccountAdminResponse(AccountAdminBase):
    """Schema for account admin response"""
    id: UUID
    account_id: UUID
    created_at: datetime
    updated_at: datetime
    created_by: Optional[UUID] = None

    class Config:
        from_attributes = True


# ============================================================================
# ACCOUNT INVITATION SCHEMAS
# ============================================================================

class AccountInvitationBase(BaseModel):
    """Base account invitation schema"""
    email: EmailStr
    role: UserRole
    message: Optional[str] = None


class AccountInvitationCreate(AccountInvitationBase):
    """Schema for creating an account invitation"""
    expires_at: datetime


class AccountInvitationUpdate(BaseModel):
    """Schema for updating an account invitation"""
    is_accepted: Optional[bool] = None
    message: Optional[str] = None


class AccountInvitationResponse(AccountInvitationBase):
    """Schema for account invitation response"""
    id: UUID
    account_id: UUID
    is_accepted: bool
    accepted_at: Optional[datetime] = None
    accepted_by: Optional[UUID] = None
    expires_at: datetime
    created_at: datetime
    updated_at: datetime
    created_by: Optional[UUID] = None

    class Config:
        from_attributes = True


# ============================================================================
# LIST RESPONSE SCHEMAS
# ============================================================================

class AccountListResponse(BaseModel):
    """Schema for account list response"""
    accounts: List[AccountResponse]
    total: int
    skip: int
    limit: int


class AccountSignupRequestListResponse(BaseModel):
    """Schema for signup request list response"""
    requests: List[AccountSignupRequestResponse]
    total: int
    skip: int
    limit: int


class AccountAdminListResponse(BaseModel):
    """Schema for account admin list response"""
    admins: List[AccountAdminResponse]
    total: int
    skip: int
    limit: int


class AccountInvitationListResponse(BaseModel):
    """Schema for account invitation list response"""
    invitations: List[AccountInvitationResponse]
    total: int
    skip: int
    limit: int 