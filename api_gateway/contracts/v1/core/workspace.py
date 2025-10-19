"""
Workspace Contracts - API request/response models

Defines Pydantic models for workspace-related API operations.
"""

from typing import Optional, List, Any, Literal
from uuid import UUID
from pydantic import BaseModel, Field, validator
import re

# Workspace type enum
WorkspaceType = Literal["department", "business_unit", "other"]


class WorkspaceCreateRequest(BaseModel):
    """Request model for creating a workspace"""
    name: str = Field(..., min_length=1, max_length=100, description="Workspace name")
    slug: str = Field(..., min_length=1, max_length=100, description="URL-friendly identifier")
    description: Optional[str] = Field(None, max_length=500, description="Workspace description")
    is_default: bool = Field(default=False, description="Set as default workspace")
    type: WorkspaceType = Field(default="department", description="Workspace type: department, business_unit, or other")
    parent_id: Optional[UUID] = Field(None, description="Parent workspace ID for hierarchy")

    @validator('slug')
    def validate_slug(cls, v) -> Any:
        """Ensure slug is URL-friendly"""
        if not re.match(r'^[a-z0-9-]+$', v):
            raise ValueError("Slug must contain only lowercase letters, numbers, and hyphens")
        if v.startswith('-') or v.endswith('-'):
            raise ValueError("Slug cannot start or end with a hyphen")
        if '--' in v:
            raise ValueError("Slug cannot contain consecutive hyphens")
        return v

    @validator('name')
    def validate_name(cls, v) -> Any:
        """Ensure name is not empty after stripping"""
        if not v.strip():
            raise ValueError("Workspace name cannot be empty")
        return v.strip()



class WorkspaceUpdateRequest(BaseModel):
    """Request model for updating a workspace"""
    name: Optional[str] = Field(None, min_length=1, max_length=100, description="Workspace name")
    description: Optional[str] = Field(None, max_length=500, description="Workspace description")
    is_active: Optional[bool] = Field(None, description="Whether workspace is active")
    is_default: Optional[bool] = Field(None, description="Whether workspace is the default for the account")
    type: Optional[WorkspaceType] = Field(None, description="Workspace type: department, business_unit, or other")

    @validator('name')
    def validate_name(cls, v) -> Any:
        """Ensure name is not empty after stripping"""
        if v is not None and not v.strip():
            raise ValueError("Workspace name cannot be empty")
        return v.strip() if v else v





class WorkspaceResponse(BaseModel):
    """Response model for workspace"""
    id: UUID = Field(..., description="Workspace unique identifier")
    name: str = Field(..., description="Workspace name")
    slug: str = Field(..., description="URL-friendly identifier")
    description: Optional[str] = Field(None, description="Workspace description")
    account_id: UUID = Field(..., description="Account ID")
    is_default: bool = Field(default=False, description="Whether this is the default workspace")
    is_active: bool = Field(default=True, description="Whether workspace is active")
    member_count: int = Field(default=0, description="Number of members in workspace")
    created_at: str = Field(..., description="ISO format creation timestamp")
    updated_at: str = Field(..., description="ISO format last update timestamp")
    created_by: Optional[UUID] = Field(None, description="User who created the workspace")
    type: str = Field(default="department", description="Workspace type: department, business_unit, or other")

    # Simple hierarchy support
    parent_id: Optional[UUID] = Field(None, description="Parent workspace ID for creating nested structures")


