"""
Playbook Contracts - API request/response models

Defines Pydantic models for playbook-related API operations.
"""

from typing import Optional, Dict, Any
from uuid import UUID
from datetime import datetime
from pydantic import BaseModel, Field, validator
import re


class PlaybookCreateRequest(BaseModel):
    """Request model for creating a playbook"""
    code: str = Field(..., min_length=2, max_length=50, description="Unique playbook code")
    name: str = Field(..., min_length=3, max_length=100, description="Playbook name")
    version: str = Field(default="1.0.0", max_length=20, description="Semantic version")
    domain: Optional[str] = Field(None, max_length=50, description="Domain (finance, operations, etc.)")
    description: Optional[str] = Field(None, description="Playbook description")
    manifest: Dict[str, Any] = Field(..., description="Playbook configuration (forms, workflows, etc.)")
    workspace_id: Optional[UUID] = Field(None, description="Optional workspace scoping")
    department_id: Optional[UUID] = Field(None, description="Optional department scoping")
    status: str = Field(default="draft", description="Playbook status")

    @validator('code')
    def validate_code(cls, v):
        """Ensure code is lowercase, alphanumeric with hyphens"""
        if not re.match(r'^[a-z0-9-]+$', v):
            raise ValueError("Code must contain only lowercase letters, numbers, and hyphens")
        if v.startswith('-') or v.endswith('-'):
            raise ValueError("Code cannot start or end with a hyphen")
        return v

    @validator('name')
    def validate_name(cls, v):
        """Ensure name is not empty"""
        if not v.strip():
            raise ValueError("Name cannot be empty")
        return v.strip()

    @validator('status')
    def validate_status(cls, v):
        """Validate status values"""
        allowed = ['draft', 'active', 'inactive', 'archived']
        if v not in allowed:
            raise ValueError(f"Status must be one of: {', '.join(allowed)}")
        return v

    @validator('version')
    def validate_version(cls, v):
        """Validate semantic version format"""
        if not re.match(r'^\d+\.\d+\.\d+$', v):
            raise ValueError("Version must follow semantic versioning (e.g., 1.0.0)")
        return v


class PlaybookUpdateRequest(BaseModel):
    """Request model for updating a playbook"""
    name: Optional[str] = Field(None, min_length=3, max_length=100)
    version: Optional[str] = Field(None, max_length=20)
    domain: Optional[str] = Field(None, max_length=50)
    description: Optional[str] = None
    manifest: Optional[Dict[str, Any]] = None
    status: Optional[str] = None

    @validator('name')
    def validate_name(cls, v):
        if v is not None and not v.strip():
            raise ValueError("Name cannot be empty")
        return v.strip() if v else v

    @validator('status')
    def validate_status(cls, v):
        if v is not None:
            allowed = ['draft', 'active', 'inactive', 'archived']
            if v not in allowed:
                raise ValueError(f"Status must be one of: {', '.join(allowed)}")
        return v

    @validator('version')
    def validate_version(cls, v):
        if v is not None and not re.match(r'^\d+\.\d+\.\d+$', v):
            raise ValueError("Version must follow semantic versioning (e.g., 1.0.0)")
        return v


class PlaybookResponse(BaseModel):
    """Response model for a single playbook (detailed view)"""
    id: UUID
    code: str
    slug: str
    name: str
    version: str
    domain: Optional[str]
    description: Optional[str]
    is_custom: bool
    status: str
    workspace_id: Optional[UUID]
    department_id: Optional[UUID]
    manifest: Dict[str, Any]
    current_fiscal_year: int = Field(..., description="Current fiscal year (e.g., 2026)")
    current_fiscal_year_display: str = Field(..., description="Formatted fiscal year (e.g., 'FY2026')")
    fiscal_years: list[int] = Field(..., description="List of fiscal years (e.g., [2024, 2025, 2026, 2027, 2028])")
    created_at: datetime
    updated_at: datetime
    created_by: Optional[UUID]
    updated_by: Optional[UUID]

    class Config:
        from_attributes = True


class PlaybookListItem(BaseModel):
    """Response model for playbook in list view"""
    id: UUID
    code: str
    slug: str
    name: str
    version: str
    domain: Optional[str]
    description: Optional[str]
    is_custom: bool
    status: str
    workspace_id: Optional[UUID]
    department_id: Optional[UUID]
    manifest: Optional[dict] = None  # NEW: Include manifest for navigation/routing
    current_fiscal_year: int = Field(..., description="Current fiscal year (e.g., 2026)")
    current_fiscal_year_display: str = Field(..., description="Formatted fiscal year (e.g., 'FY2026')")
    fiscal_years: list[int] = Field(..., description="List of fiscal years (e.g., [2024, 2025, 2026, 2027, 2028])")
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class PlaybookListResponse(BaseModel):
    """Response model for list of playbooks"""
    success: bool = True
    data: list[PlaybookListItem]


class PlaybookDetailResponse(BaseModel):
    """Response model for single playbook detail"""
    success: bool = True
    data: PlaybookResponse


class PlaybookCreateResponse(BaseModel):
    """Response model for playbook creation"""
    success: bool = True
    message: str
    data: Dict[str, Any]  # Contains id, code, name, version


class PlaybookSeedResponse(BaseModel):
    """Response model for seed operation"""
    success: bool = True
    message: str
    data: Dict[str, Any]  # Contains created, updated, skipped, summary


class PlaybookDeleteRequest(BaseModel):
    """Request model for deleting a playbook"""
    reason: Optional[str] = Field(None, max_length=500, description="Deletion reason")
