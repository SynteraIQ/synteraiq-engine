from __future__ import annotations
from typing import Optional
from pydantic import BaseModel, EmailStr, Field
from .user import UserRead

class LoginRequest(BaseModel):
    email: EmailStr
    password: str
    account_slug: Optional[str] = Field(None, description="Optional tenant hint")

class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "Bearer"
    expires_in: int
    user: UserRead

class RefreshRequest(BaseModel):
    refresh_token: str

class RefreshResponse(TokenResponse):
    pass

class VerificationRequest(BaseModel):
    token: str

class VerificationResponse(BaseModel):
    verified: bool

class PasswordResetRequest(BaseModel):
    email: EmailStr
    account_slug: Optional[str] = None

class PasswordResetCompleteRequest(BaseModel):
    token: str
    new_password: str = Field(min_length=8)

class PasswordResetInitResponse(BaseModel):
    sent: bool

class PasswordResetCompleteResponse(BaseModel):
    reset: bool

class LogoutRequest(BaseModel):
    refresh_token: str | None = None

class LogoutResponse(BaseModel):
    success: bool = True
