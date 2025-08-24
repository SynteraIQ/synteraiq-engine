"""
Account MVP contracts - Phase 1 only.
"""

from __future__ import annotations
from typing import Optional
from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, EmailStr, Field

from ..base import BaseRequest, BaseResponse


class AccountResponse(BaseModel):
    """Simple account info."""
    id: UUID
    name: str
    slug: str
    created_at: datetime
    updated_at: datetime
    is_active: bool = True
    
    # Basic stats
    user_count: int = 0
    workspace_count: int = 0


class CreateAccountRequest(BaseRequest):
    """Create account with admin user."""
    # Account info
    account_name: str = Field(..., min_length=1, max_length=255)
    account_slug: str = Field(..., min_length=2, max_length=50, pattern="^[a-z0-9-]+$")
    
    # Admin user
    admin_email: EmailStr
    admin_password: str = Field(..., min_length=8)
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
    """Update account basics."""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    # Keep it simple for MVP - just name change allowed