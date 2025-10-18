"""
Workspace Contracts - API request/response models

Defines Pydantic models for workspace-related API operations.
"""

from typing import Optional, Dict, Any, List
from uuid import UUID
from decimal import Decimal
from pydantic import BaseModel, Field, validator
import re

# Import common settings
from api_gateway.contracts.v1.common.settings import WorkspaceSettings


class WorkspaceCreateRequest(BaseModel):
    """Request model for creating a workspace"""
    name: str = Field(..., min_length=1, max_length=100, description="Workspace name")
    slug: str = Field(..., min_length=1, max_length=100, description="URL-friendly identifier")
    description: Optional[str] = Field(None, max_length=500, description="Workspace description")
    is_default: bool = Field(default=False, description="Set as default workspace")
    settings: Optional[WorkspaceSettings] = Field(default_factory=WorkspaceSettings, description="Workspace settings")
    type: Optional[str] = Field(None, max_length=50, description="Workspace type: location | division | business_unit | department | team | function | cost_center")

    # Hierarchy fields (optional for backward compatibility)
    parent_id: Optional[UUID] = Field(None, description="Parent workspace ID for hierarchical organization")
    manager_id: Optional[UUID] = Field(None, description="Manager/owner user ID for this workspace")
    annual_budget: Optional[Decimal] = Field(None, description="Annual budget allocation for this workspace")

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


class WorkspaceSetupRequest(BaseModel):
    """Request model for workspace setup - enables domains and creates templates"""
    domain: str = Field(..., description="Domain to enable (e.g., 'finance', 'hr', 'it')")
    settings: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Domain-specific settings")

    @validator('domain')
    def validate_domain(cls, v) -> Any:
        """Ensure domain is valid"""
        valid_domains = ['finance', 'hr', 'it', 'sales', 'operations']
        if v.lower() not in valid_domains:
            raise ValueError(f"Domain must be one of: {', '.join(valid_domains)}")
        return v.lower()


class WorkspaceUpdateRequest(BaseModel):
    """Request model for updating a workspace"""
    name: Optional[str] = Field(None, min_length=1, max_length=100, description="Workspace name")
    description: Optional[str] = Field(None, max_length=500, description="Workspace description")
    is_active: Optional[bool] = Field(None, description="Whether workspace is active")
    is_default: Optional[bool] = Field(None, description="Whether workspace is the default for the account")
    settings: Optional[Dict[str, Any]] = Field(None, description="Workspace settings")
    type: Optional[str] = Field(None, max_length=50, description="Workspace type: location | division | business_unit | department | team | function | cost_center")

    # Hierarchy fields (optional for backward compatibility)
    parent_id: Optional[UUID] = Field(None, description="Parent workspace ID for hierarchical organization")
    manager_id: Optional[UUID] = Field(None, description="Manager/owner user ID for this workspace")
    annual_budget: Optional[Decimal] = Field(None, description="Annual budget allocation for this workspace")

    @validator('name')
    def validate_name(cls, v) -> Any:
        """Ensure name is not empty after stripping"""
        if v is not None and not v.strip():
            raise ValueError("Workspace name cannot be empty")
        return v.strip() if v else v


class WorkspaceMemberAddRequest(BaseModel):
    """Request model for adding a member to workspace"""
    user_id: UUID = Field(..., description="User ID to add")
    role: str = Field(..., description="Role in workspace")
    permissions: Optional[list[str]] = Field(default_factory=list, description="Additional permissions")

    @validator('role')
    def validate_role(cls, v) -> Any:
        """Validate role value"""
        valid_roles = ['owner', 'admin', 'member', 'viewer']
        if v.lower() not in valid_roles:
            raise ValueError(f"Role must be one of: {', '.join(valid_roles)}")
        return v.lower()


class WorkspaceMemberUpdateRequest(BaseModel):
    """Request model for updating a workspace member"""
    role: Optional[str] = Field(None, description="New role")
    permissions: Optional[list[str]] = Field(None, description="Updated permissions")
    is_active: Optional[bool] = Field(None, description="Member active status")

    @validator('role')
    def validate_role(cls, v) -> Any:
        """Validate role value"""
        if v is not None:
            valid_roles = ['owner', 'admin', 'member', 'viewer']
            if v.lower() not in valid_roles:
                raise ValueError(f"Role must be one of: {', '.join(valid_roles)}")
            return v.lower()
        return v


class IQModuleMetadata(BaseModel):
    """Metadata for an IQ module"""
    id: str = Field(..., description="Module identifier")
    name: str = Field(..., description="Display name")
    description: str = Field(..., description="Module description")
    category: str = Field(..., description="Module category")
    is_foundation: bool = Field(default=False, description="Whether this is a foundation module")
    dependencies: List[str] = Field(default_factory=list, description="Required modules")
    features: List[str] = Field(default_factory=list, description="Key features")
    pricing_tier: str = Field(..., description="Pricing tier")
    monthly_price: Optional[int] = Field(None, description="Monthly price in USD")
    status: str = Field(default="available", description="Module availability status")


class WorkspaceResponse(BaseModel):
    """Response model for workspace"""
    id: UUID = Field(..., description="Workspace unique identifier")
    name: str = Field(..., description="Workspace name")
    slug: str = Field(..., description="URL-friendly identifier")
    description: Optional[str] = Field(None, description="Workspace description")
    account_id: UUID = Field(..., description="Account ID")
    is_default: bool = Field(default=False, description="Whether this is the default workspace")
    is_active: bool = Field(default=True, description="Whether workspace is active")
    settings: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Workspace settings")
    member_count: int = Field(default=0, description="Number of members in workspace")
    created_at: str = Field(..., description="ISO format creation timestamp")
    updated_at: str = Field(..., description="ISO format last update timestamp")
    created_by: Optional[UUID] = Field(None, description="User who created the workspace")
    type: Optional[str] = Field(None, description="Workspace type")

    # Hierarchy fields (optional for backward compatibility)
    parent_id: Optional[UUID] = Field(None, description="Parent workspace ID")
    manager_id: Optional[UUID] = Field(None, description="Manager/owner user ID")
    annual_budget: Optional[Decimal] = Field(None, description="Annual budget allocation")

    # Computed hierarchy fields (read-only)
    depth: Optional[int] = Field(None, description="Depth in hierarchy (0 = root)")
    path: Optional[List[str]] = Field(None, description="Path from root to this workspace")
    has_children: Optional[bool] = Field(None, description="Whether this workspace has children")


class WorkspaceDetailResponse(WorkspaceResponse):
    """Detailed response model for workspace including additional data"""
    members: Optional[List[Dict[str, Any]]] = Field(default=None, description="Workspace members")
    owner: Optional[Dict[str, Any]] = Field(default=None, description="Workspace owner details")
    stats: Optional[Dict[str, Any]] = Field(default=None, description="Workspace statistics")


class WorkspaceListResponse(BaseModel):
    """Response model for workspace list"""
    items: List[WorkspaceResponse] = Field(..., description="List of workspaces")
    total: int = Field(..., description="Total number of workspaces")
    count: int = Field(..., description="Number of workspaces in this response")


class WorkspaceSettingsInfoResponse(BaseModel):
    """Response model for workspace settings info"""
    available_iq_modules: List[IQModuleMetadata] = Field(..., description="Available IQ modules")
    workspace_types: List[Dict[str, Any]] = Field(..., description="Available workspace types")
    settings_schema: Dict[str, Any] = Field(..., description="Workspace settings schema")
    limits: Dict[str, Any] = Field(..., description="Workspace limits and quotas")
    statistics: Dict[str, Any] = Field(..., description="Workspace statistics")
