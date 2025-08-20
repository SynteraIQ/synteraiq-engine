from __future__ import annotations
from typing import Optional, Literal
from pydantic import BaseModel, EmailStr, Field, field_validator

SignupStatus = Literal["pending_verification", "pending_approval", "active"]

class PublicSignupRequest(BaseModel):
    account_name: str = Field(..., min_length=2, max_length=255)
    workspace_name: Optional[str] = Field("Default", min_length=1, max_length=255)
    admin_email: EmailStr
    admin_first_name: str = Field(..., min_length=1, max_length=100)
    admin_last_name: str = Field(..., min_length=1, max_length=100)
    password: Optional[str] = None
    captcha_token: Optional[str] = None
    idempotency_key: Optional[str] = Field(None, min_length=8, max_length=128)

    @field_validator("account_name", "workspace_name", mode="before")
    @classmethod
    def _trim(cls, v): return v.strip() if isinstance(v, str) else v

    @field_validator("admin_first_name", "admin_last_name", mode="before")
    @classmethod
    def _trim_names(cls, v: str) -> str: return v.strip()

class PublicSignupResponse(BaseModel):
    account_id: str
    workspace_id: str
    user_id: str
    status: SignupStatus
