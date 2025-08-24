"""
Authentication MVP contracts - Phase 1 only.
"""

from __future__ import annotations
from typing import Optional
from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, EmailStr, Field

from ..base import BaseRequest, BaseResponse


class LoginRequest(BaseRequest):
    """Simple login request."""
    email: EmailStr
    password: str
    account_slug: Optional[str] = None  # For multi-tenant


class LoginResponse(BaseResponse):
    """Login response with tokens."""
    access_token: str
    token_type: str = "bearer"
    user_id: str
    email: str
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    account_id: str
    account_slug: str
    account_name: Optional[str] = None
    workspace_id: str  # Mandatory - every user must have a workspace
    workspace_slug: str  # Mandatory - for workspace-scoped operations
    workspace_name: Optional[str] = None


class RefreshTokenRequest(BaseRequest):
    """Refresh access token."""
    refresh_token: str


class RefreshTokenResponse(BaseResponse):
    """New access token."""
    access_token: str
    expires_in: int = 3600


class LogoutRequest(BaseRequest):
    """Simple logout."""
    refresh_token: Optional[str] = None


class LogoutResponse(BaseResponse):
    """Logout confirmation."""
    logged_out: bool = True


class TokenResponse(BaseResponse):
    """Token response for refresh."""
    access_token: str
    token_type: str = "bearer"