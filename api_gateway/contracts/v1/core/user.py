"""
User Contracts - API request/response models

Defines Pydantic models for user-related API operations.
"""

from typing import Any, Optional, List
from uuid import UUID
import re
from pydantic import BaseModel, Field, validator, field_validator


class UserCreateRequest(BaseModel):
    """Request model for creating a user"""
    email: str = Field(
        ...,
        description=(
            "User's email address OR employee/user ID. "
            "If an employee ID is supplied (no '@'), the backend resolves the real email "
            "from the corporate directory (LDAP). Email must be resolvable for the user to log in."
        )
    )

    @field_validator('email')
    @classmethod
    def validate_identifier(cls, v: str) -> str:
        """Accept any non-empty identifier: email address OR employee/user ID."""
        v = (v or "").strip()
        if not v:
            raise ValueError('Email or user ID is required')
        if len(v) > 255:
            raise ValueError('Identifier is too long (max 255 characters)')
        return v.lower()
    first_name: str = Field(..., min_length=1, max_length=100, description="User's first name")
    last_name: str = Field(..., min_length=1, max_length=100, description="User's last name")
    password: str = Field(..., min_length=8, max_length=128, description="User's password")

    # Organizational assignments (all many-to-many relationships)
    role_ids: Optional[List[UUID]] = Field(None, description="List of role IDs to assign to the user")
    department_ids: Optional[List[UUID]] = Field(None, description="List of department IDs to assign to the user")
    workspace_ids: Optional[List[UUID]] = Field(None, description="List of workspace IDs to add the user to")

    # Additional optional fields
    phone: Optional[str] = Field(None, max_length=20, description="User's phone number")
    timezone: Optional[str] = Field(None, description="User's timezone")
    language: Optional[str] = Field(None, description="User's preferred language")

    @validator('password')
    def validate_password(cls, v) -> Any:
        """Ensure password meets requirements"""
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters")
        if not any(c.isupper() for c in v):
            raise ValueError("Password must contain at least one uppercase letter")
        if not any(c.islower() for c in v):
            raise ValueError("Password must contain at least one lowercase letter")
        if not any(c.isdigit() for c in v):
            raise ValueError("Password must contain at least one digit")
        return v


class UserUpdateRequest(BaseModel):
    """Request model for updating a user"""
    email: Optional[str] = Field(None, description="User's email address")

    @field_validator('email')
    @classmethod
    def validate_email_update(cls, v: Optional[str]) -> Optional[str]:
        """Validate email format if provided."""
        if v:
            email_regex = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
            if not re.match(email_regex, v):
                raise ValueError('Invalid email format')
            return v.lower()
        return v
    first_name: Optional[str] = Field(None, min_length=1, max_length=100, description="User's first name")
    last_name: Optional[str] = Field(None, min_length=1, max_length=100, description="User's last name")
    is_active: Optional[bool] = Field(None, description="Whether user is active")

    # Organizational assignment updates (all many-to-many relationships)
    role_ids: Optional[List[UUID]] = Field(None, description="Desired list of role IDs to assign (replaces existing)")
    department_ids: Optional[List[UUID]] = Field(None, description="Desired list of department IDs (replaces existing)")
    workspace_ids: Optional[List[UUID]] = Field(None, description="Desired list of workspace IDs (replaces existing)")

    # Preferences
    default_workspace_id: Optional[UUID] = Field(None, description="Preferred default workspace for the user")

    # Additional fields
    phone: Optional[str] = Field(None, max_length=20, description="User's phone number")
    timezone: Optional[str] = Field(None, description="User's timezone")
    language: Optional[str] = Field(None, description="User's preferred language")


class PasswordChangeRequest(BaseModel):
    """Request model for changing password"""
    current_password: str = Field(..., description="Current password")
    new_password: str = Field(..., min_length=8, max_length=128, description="New password")

    @validator('new_password')
    def validate_new_password(cls, v) -> Any:
        """Ensure new password meets requirements"""
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters")
        if not any(c.isupper() for c in v):
            raise ValueError("Password must contain at least one uppercase letter")
        if not any(c.islower() for c in v):
            raise ValueError("Password must contain at least one lowercase letter")
        if not any(c.isdigit() for c in v):
            raise ValueError("Password must contain at least one digit")
        return v


class AdminPasswordResetRequest(BaseModel):
    """Request model for admin password reset."""
    new_password: str = Field(..., min_length=8, max_length=128, description="New password for the user")

    @validator('new_password')
    def validate_admin_password(cls, v) -> Any:
        """Ensure new password meets requirements"""
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters")
        if not any(c.isupper() for c in v):
            raise ValueError("Password must contain at least one uppercase letter")
        if not any(c.islower() for c in v):
            raise ValueError("Password must contain at least one lowercase letter")
        if not any(c.isdigit() for c in v):
            raise ValueError("Password must contain at least one digit")
        return v


class UserRoleUpdateRequest(BaseModel):
    """Request model for updating user roles."""
    roles: List[str] = Field(..., min_items=1, description="List of role names to assign to the user")
