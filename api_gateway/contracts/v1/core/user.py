"""
User MVP contracts - Phase 1 only.
"""

from __future__ import annotations
from typing import Optional, List
from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, EmailStr, Field

from ..base import BaseRequest, BaseResponse, PaginationRequest, PaginatedResponse


class UserResponse(BaseModel):
    """Simple user info."""
    id: UUID
    email: EmailStr
    first_name: str
    last_name: str
    is_active: bool = True
    created_at: datetime
    updated_at: datetime
    
    # Basic relationships
    account_id: UUID
    role: str  # admin, member, viewer


class CreateUserRequest(BaseRequest):
    """Create user in account."""
    email: EmailStr
    first_name: str = Field(..., min_length=1, max_length=100)
    last_name: str = Field(..., min_length=1, max_length=100)
    password: str = Field(..., min_length=8)
    role: str = Field("member", pattern="^(admin|member|viewer)$")


class CreateUserResponse(BaseResponse):
    """User created."""
    user: UserResponse


class UpdateUserRequest(BaseRequest):
    """Update user basics."""
    first_name: Optional[str] = Field(None, min_length=1, max_length=100)
    last_name: Optional[str] = Field(None, min_length=1, max_length=100)
    is_active: Optional[bool] = None


class UpdateUserResponse(BaseResponse):
    """User updated."""
    user: UserResponse


class GetUserResponse(BaseResponse):
    """Get user details."""
    user: UserResponse


class DeleteUserResponse(BaseResponse):
    """User deleted (soft delete)."""
    deleted: bool = True


class ListUsersRequest(PaginationRequest):
    """List users with basic filtering."""
    search: Optional[str] = Field(None, description="Search in name and email")
    is_active: Optional[bool] = None
    role: Optional[str] = Field(None, pattern="^(admin|member|viewer)$")


class ListUsersResponse(PaginatedResponse[UserResponse]):
    """Paginated users."""
    pass