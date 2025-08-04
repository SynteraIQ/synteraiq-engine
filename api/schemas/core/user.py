from datetime import datetime
from enum import Enum
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, EmailStr, validator

from .enums import UserRole


# Base schemas
class UserBase(BaseModel):
    first_name: str
    last_name: str
    email: EmailStr
    phone: Optional[str] = None
    avatar_url: Optional[str] = None
    job_title: Optional[str] = None
    department: Optional[str] = None
    timezone: str = "UTC"
    language: str = "en"


class UserRoleBase(BaseModel):
    role: UserRole
    scope: Optional[str] = None


# Create schemas
class UserCreate(UserBase):
    account_id: UUID
    organization_id: UUID
    password: str

    @validator("password")
    def validate_password(cls, v):
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters long")
        return v


class UserRoleCreate(UserRoleBase):
    account_id: UUID
    organization_id: UUID
    user_id: UUID


# Update schemas
class UserUpdate(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    avatar_url: Optional[str] = None
    job_title: Optional[str] = None
    department: Optional[str] = None
    timezone: Optional[str] = None
    language: Optional[str] = None
    is_active: Optional[bool] = None


# Response schemas
class UserResponse(UserBase):
    id: UUID
    account_id: UUID
    organization_id: UUID
    is_active: bool
    is_verified: bool
    last_login_at: Optional[datetime] = None
    password_changed_at: Optional[datetime] = None
    failed_login_attempts: int
    locked_until: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    created_by: Optional[UUID] = None

    class Config:
        from_attributes = True


class UserRoleResponse(UserRoleBase):
    id: UUID
    account_id: UUID
    organization_id: UUID
    user_id: UUID
    created_at: datetime
    created_by: Optional[UUID] = None

    class Config:
        from_attributes = True


# Detailed response schemas with relationships
class UserWithRoles(UserResponse):
    user_roles: List[UserRoleResponse] = []
