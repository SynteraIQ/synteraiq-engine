import enum
from datetime import datetime
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, EmailStr, validator

from .enums import UserRole


class AccountStatus(str, enum.Enum):
    """Account status enumeration"""

    ACTIVE = "active"
    SUSPENDED = "suspended"
    PENDING = "pending"
    CANCELLED = "cancelled"


# ============================================================================
# ACCOUNT SCHEMAS
# ============================================================================
class AccountBase(BaseModel):
    """Base account schema"""

    name: str
    slug: Optional[str] = None
    email: EmailStr
    description: Optional[str] = None

    # Multi-tenant features
    max_organizations: int = 1
    max_users_per_organization: int = 5

    # Admin contact information
    admin_name: Optional[str] = None
    admin_email: Optional[EmailStr] = None
    admin_phone: Optional[str] = None

    # Additional fields
    website: Optional[str] = None
    company_size: Optional[str] = None
    industry: Optional[str] = None

    @validator("slug")
    def validate_slug(cls, v, values):
        if v is None and "name" in values:
            # Generate slug from name if not provided
            import re

            slug = re.sub(r"[^a-zA-Z0-9\s-]", "", values["name"].lower())
            slug = re.sub(r"\s+", "-", slug)
            slug = re.sub(r"-+", "-", slug)
            return slug.strip("-")
        return v


class AccountCreate(AccountBase):
    """Schema for creating an account"""

    status: AccountStatus = AccountStatus.ACTIVE


class AccountUpdate(BaseModel):
    """Schema for updating an account"""

    name: Optional[str] = None
    description: Optional[str] = None
    email: Optional[EmailStr] = None
    status: Optional[AccountStatus] = None
    max_organizations: Optional[int] = None
    max_users_per_organization: Optional[int] = None

    # Admin contact information
    admin_name: Optional[str] = None
    admin_email: Optional[EmailStr] = None
    admin_phone: Optional[str] = None

    # Additional fields
    website: Optional[str] = None
    company_size: Optional[str] = None
    industry: Optional[str] = None


class AccountResponse(AccountBase):
    """Schema for account response"""

    id: UUID
    status: AccountStatus
    created_at: datetime
    updated_at: datetime
    created_by: Optional[UUID] = None

    class Config:
        orm_mode = True
        from_attributes = True


# ============================================================================
# ACCOUNT ADMIN SCHEMAS
# ============================================================================
class AccountAdminBase(BaseModel):
    """Base account admin schema"""

    user_id: UUID
    can_manage_organizations: bool = False
    can_manage_billing: bool = False
    can_view_analytics: bool = False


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
        orm_mode = True
        from_attributes = True


# ============================================================================
# LIST RESPONSE SCHEMAS
# ============================================================================
class AccountListResponse(BaseModel):
    """Response schema for listing accounts"""

    accounts: List[AccountResponse]
    total: int
    skip: int
    limit: int


class AccountAdminListResponse(BaseModel):
    """Response schema for listing account admins"""

    admins: List[AccountAdminResponse]
    total: int
    skip: int
    limit: int
