from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, Field, field_validator


class FamilyInvitationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    email: str = Field(min_length=3, max_length=255)
    member_name: str = Field(min_length=1, max_length=100)
    relationship: str = Field(min_length=1, max_length=60)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        normalized = value.lower()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", normalized):
            raise ValueError("Enter a valid email address.")
        return normalized
