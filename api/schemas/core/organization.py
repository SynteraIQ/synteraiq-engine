from datetime import datetime
from enum import Enum
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, EmailStr, validator

from .enums import UserRole


class OrganizationStatus(str, Enum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    PENDING = "pending"
    CANCELLED = "cancelled"


# Base schemas
class OrganizationBase(BaseModel):
    name: str
    slug: str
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
    max_users: int = 10
    logo_url: Optional[str] = None
    primary_color: Optional[str] = None
    custom_domain: Optional[str] = None

    @validator("slug")
    def validate_slug(cls, v):
        if not v.replace("-", "").replace("_", "").isalnum():
            raise ValueError(
                "Slug must contain only alphanumeric characters, hyphens, and underscores"
            )
        return v.lower()

    @validator("primary_color")
    def validate_primary_color(cls, v):
        if v and not v.startswith("#") or len(v) != 7:
            raise ValueError(
                "Primary color must be a valid hex color code (e.g.  # FF0000)"
            )
        return v


# Create schemas
class OrganizationCreate(OrganizationBase):
    account_id: UUID


# Update schemas
class OrganizationUpdate(BaseModel):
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
    max_users: Optional[int] = None
    logo_url: Optional[str] = None
    primary_color: Optional[str] = None
    custom_domain: Optional[str] = None
    status: Optional[OrganizationStatus] = None

    @validator("primary_color")
    def validate_primary_color(cls, v):
        if v and not v.startswith("#") or len(v) != 7:
            raise ValueError(
                "Primary color must be a valid hex color code (e.g.  # FF0000)"
            )
        return v


# Response schemas
class OrganizationResponse(OrganizationBase):
    id: UUID
    account_id: UUID
    status: OrganizationStatus
    created_at: datetime
    updated_at: datetime
    created_by: Optional[UUID] = None

    class Config:
        from_attributes = True


# Detailed response schemas with relationships
class OrganizationWithUsers(OrganizationResponse):
    users: List["UserResponse"] = []


# Admin schemas
class OrganizationAdminCreate(BaseModel):
    account_id: UUID
    organization_id: UUID
    user_id: UUID
    can_manage_users: bool = True
    can_manage_settings: bool = True
    can_view_analytics: bool = True


class OrganizationAdminUpdate(BaseModel):
    can_manage_users: Optional[bool] = None
    can_manage_settings: Optional[bool] = None
    can_view_analytics: Optional[bool] = None


class OrganizationAdminResponse(BaseModel):
    id: UUID
    account_id: UUID
    organization_id: UUID
    user_id: UUID
    can_manage_users: bool
    can_manage_settings: bool
    can_view_analytics: bool
    created_at: datetime
    created_by: Optional[UUID] = None

    class Config:
        from_attributes = True


# Invitation schemas
class OrganizationInvitationCreate(BaseModel):
    account_id: UUID
    organization_id: UUID
    email: EmailStr
    role: UserRole
    message: Optional[str] = None


class OrganizationInvitationResponse(BaseModel):
    id: UUID
    account_id: UUID
    organization_id: UUID
    email: EmailStr
    role: UserRole
    message: Optional[str] = None
    is_accepted: bool
    expires_at: datetime
    accepted_at: Optional[datetime] = None
    accepted_by: Optional[UUID] = None
    created_at: datetime
    created_by: Optional[UUID] = None

    class Config:
        from_attributes = True
