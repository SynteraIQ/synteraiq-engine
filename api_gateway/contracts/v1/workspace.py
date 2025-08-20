"""Workspace-related contracts for API v1"""

from __future__ import annotations
from uuid import UUID
from datetime import datetime
from typing import Optional, List, Dict
from pydantic import BaseModel, Field, field_validator, model_validator
from .base import BaseRequest, BaseResponse, PaginationRequest, PaginatedResponse
from .enums import MembershipStatus, UserRole, ActivityAction

# ---------- Workspace Models ----------

class WorkspaceRead(BaseModel):
    """Workspace response model"""
    id: UUID
    account_id: UUID
    name: str
    slug: str
    description: Optional[str] = None
    is_default: bool = False
    created_at: datetime
    updated_at: datetime

class WorkspaceDetail(WorkspaceRead):
    """Detailed workspace with additional info"""
    member_count: int = 0
    active_member_count: int = 0
    project_count: int = 0
    settings: Dict = Field(default_factory=dict)
    metadata: Dict = Field(default_factory=dict)

# ---------- Workspace Request Models ----------

class CreateWorkspaceRequest(BaseRequest):
    """Request to create a new workspace"""
    name: str = Field(..., min_length=1, max_length=255)
    slug: str = Field(..., min_length=1, max_length=100, pattern="^[a-z0-9-]+$")
    description: Optional[str] = Field(None, max_length=500)
    is_default: bool = Field(False, description="Set as default workspace")
    
    # Optional: Copy settings from another workspace
    copy_from_workspace_id: Optional[UUID] = None
    
    # Initial members to add
    member_user_ids: List[UUID] = Field(default_factory=list)
    
    @field_validator('slug')
    @classmethod
    def validate_workspace_slug(cls, v: str) -> str:
        """Validate and normalize workspace slug"""
        RESERVED_WORKSPACE_SLUGS = {
            'default', 'all', 'none', 'null', 'undefined',
            'personal', 'private', 'public', 'shared',
            'admin', 'system', 'root', 'super'
        }
        
        slug_lower = v.lower().strip()
        if slug_lower in RESERVED_WORKSPACE_SLUGS:
            raise ValueError(f"'{v}' is a reserved workspace slug")
        
        # No double hyphens
        if '--' in slug_lower:
            raise ValueError("Slug cannot contain consecutive hyphens")
        
        # No leading/trailing hyphens
        if slug_lower.startswith('-') or slug_lower.endswith('-'):
            raise ValueError("Slug cannot start or end with a hyphen")
            
        return slug_lower
    
    @field_validator('member_user_ids')
    @classmethod
    def validate_unique_members(cls, v: List[UUID]) -> List[UUID]:
        """Ensure no duplicate member IDs"""
        if len(v) != len(set(v)):
            raise ValueError("Duplicate user IDs in member list")
        
        # Limit initial members for performance
        if len(v) > 100:
            raise ValueError("Cannot add more than 100 members at once")
            
        return v
    
    @model_validator(mode='after')
    def validate_copy_settings(self) -> 'CreateWorkspaceRequest':
        """Validate copy from workspace logic"""
        if self.copy_from_workspace_id and self.is_default:
            raise ValueError("Cannot copy settings to a default workspace")
        
        return self

class UpdateWorkspaceRequest(BaseRequest):
    """Request to update workspace details"""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=500)
    is_default: Optional[bool] = None
    settings: Optional[Dict] = None
    metadata: Optional[Dict] = None

# ---------- Workspace Member Models ----------

class WorkspaceMember(BaseModel):
    """Member of a workspace"""
    user_id: UUID
    email: str
    first_name: str
    last_name: str
    display_name: Optional[str]
    status: MembershipStatus
    joined_at: datetime
    role: Optional[UserRole] = None  # Workspace-specific role if any

class AddWorkspaceMemberRequest(BaseRequest):
    """Request to add members to workspace"""
    user_ids: List[UUID] = Field(..., min_items=1)
    role: Optional[UserRole] = Field(None, description="Workspace-specific role")
    send_notification: bool = Field(True, description="Send notification to new members")
    
    @field_validator('user_ids')
    @classmethod
    def validate_user_ids(cls, v: List[UUID]) -> List[UUID]:
        """Validate user IDs for adding to workspace"""
        # Check for duplicates
        if len(v) != len(set(v)):
            raise ValueError("Duplicate user IDs provided")
        
        # Limit batch size
        if len(v) > 50:
            raise ValueError("Cannot add more than 50 members at once")
            
        return v
    
    @field_validator('role')
    @classmethod
    def validate_workspace_role(cls, v: Optional[UserRole]) -> Optional[UserRole]:
        """Validate role is appropriate for workspace level"""
        if v == UserRole.OWNER:
            raise ValueError("Owner role cannot be assigned at workspace level")
        
        return v

class RemoveWorkspaceMemberRequest(BaseRequest):
    """Request to remove members from workspace"""
    user_ids: List[UUID] = Field(..., min_items=1)
    reason: Optional[str] = Field(None, max_length=500)

class UpdateWorkspaceMemberRequest(BaseRequest):
    """Update workspace member status or role"""
    user_id: UUID
    status: Optional[MembershipStatus] = None
    role: Optional[UserRole] = None

# ---------- Workspace Query Models ----------

class WorkspaceListRequest(PaginationRequest):
    """Request to list workspaces with filters"""
    account_id: Optional[UUID] = None  # For admin views
    search: Optional[str] = Field(None, description="Search in name, description")
    is_default: Optional[bool] = None
    has_members: Optional[bool] = None

class WorkspaceMemberListRequest(PaginationRequest):
    """Request to list workspace members"""
    search: Optional[str] = Field(None, description="Search in name, email")
    status: Optional[MembershipStatus] = None
    role: Optional[UserRole] = None

# ---------- Workspace Response Models ----------

class WorkspaceResponse(BaseResponse):
    """Single workspace response"""
    workspace: WorkspaceRead

class WorkspaceDetailResponse(BaseResponse):
    """Detailed workspace response"""
    workspace: WorkspaceDetail

class WorkspaceListResponse(PaginatedResponse[WorkspaceRead]):
    """Paginated list of workspaces"""
    pass

class WorkspaceCreatedResponse(BaseResponse):
    """Response after creating a workspace"""
    workspace: WorkspaceRead
    members_added: int = 0

class WorkspaceMembersResponse(PaginatedResponse[WorkspaceMember]):
    """Paginated list of workspace members"""
    pass

class WorkspaceMemberAddedResponse(BaseResponse):
    """Response after adding members"""
    added_count: int
    failed_count: int = 0
    failed_user_ids: List[UUID] = Field(default_factory=list)
    notifications_sent: int = 0

class WorkspaceMemberRemovedResponse(BaseResponse):
    """Response after removing members"""
    removed_count: int
    failed_count: int = 0
    failed_user_ids: List[UUID] = Field(default_factory=list)

class WorkspaceStatsResponse(BaseResponse):
    """Workspace statistics"""
    workspace_id: UUID
    member_count: int
    active_member_count: int
    project_count: int
    task_count: int
    storage_used_mb: float
    last_activity: datetime

# ---------- Workspace Permission Models ----------

class WorkspacePermissions(BaseModel):
    """User's permissions in a workspace"""
    can_view: bool = True
    can_edit: bool = False
    can_delete: bool = False
    can_manage_members: bool = False
    can_manage_settings: bool = False

class WorkspacePermissionsResponse(BaseResponse):
    """User's permissions response"""
    workspace_id: UUID
    user_id: UUID
    permissions: WorkspacePermissions

# ---------- Workspace Activity Models ----------

class WorkspaceActivity(BaseModel):
    """Activity log entry"""
    id: UUID
    workspace_id: UUID
    user_id: UUID
    user_name: str
    action: ActivityAction
    target_type: Optional[str] = None  # project, task, member, etc.
    target_id: Optional[UUID] = None
    target_name: Optional[str] = None
    metadata: Dict = Field(default_factory=dict)
    created_at: datetime

class WorkspaceActivityResponse(PaginatedResponse[WorkspaceActivity]):
    """Paginated workspace activity log"""
    pass