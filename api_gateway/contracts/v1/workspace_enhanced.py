"""
Enhanced workspace management contracts.

Provides contracts for:
- Workspace CRUD operations
- Workspace memberships and invitations
- Workspace settings and configuration
- Workspace resources and quotas
"""

from __future__ import annotations
from typing import Optional, List, Dict, Any, Literal
from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, EmailStr, Field, field_validator, HttpUrl

from .base import BaseRequest, BaseResponse, PaginationRequest, PaginatedResponse
from .enums import WorkspaceStatus, WorkspaceType, MemberRole, ResourceType


# ========== Workspace Models ==========

class WorkspaceBase(BaseModel):
    """Base workspace fields."""
    name: str = Field(..., min_length=1, max_length=255, description="Workspace name")
    slug: str = Field(..., min_length=2, max_length=50, pattern="^[a-z0-9-]+$", description="URL-friendly identifier")
    type: WorkspaceType = Field(WorkspaceType.TEAM, description="Workspace type")
    description: Optional[str] = Field(None, max_length=1000)
    
    # Visual
    icon: Optional[str] = Field(None, description="Icon identifier")
    color: Optional[str] = Field(None, pattern="^#[0-9A-Fa-f]{6}$", description="Theme color")
    cover_image_url: Optional[HttpUrl] = None
    
    # Organization
    parent_workspace_id: Optional[UUID] = Field(None, description="Parent workspace for hierarchy")
    department: Optional[str] = Field(None, max_length=100)
    cost_center: Optional[str] = Field(None, max_length=50)
    
    # Settings
    is_private: bool = Field(False, description="Require invitation to join")
    allow_guest_access: bool = Field(False, description="Allow external users")
    default_member_role: MemberRole = Field(MemberRole.MEMBER, description="Default role for new members")
    
    # Metadata
    tags: List[str] = Field(default_factory=list, max_items=10)
    custom_fields: Dict[str, Any] = Field(default_factory=dict)


class WorkspaceRead(WorkspaceBase):
    """Workspace response model."""
    id: UUID
    account_id: UUID
    status: WorkspaceStatus
    created_at: datetime
    updated_at: datetime
    created_by: Optional[UUID] = None
    
    # Hierarchy
    path: str = Field(..., description="Full path in hierarchy (e.g., /company/dept/team)")
    level: int = Field(0, description="Depth in hierarchy")
    child_count: int = 0
    
    # Members
    member_count: int = 0
    admin_count: int = 0
    guest_count: int = 0
    pending_invitations: int = 0
    
    # Resources
    project_count: int = 0
    document_count: int = 0
    storage_used_mb: int = 0
    
    # Limits
    max_members: Optional[int] = None
    max_storage_mb: Optional[int] = None
    max_projects: Optional[int] = None
    
    # Activity
    last_activity_at: Optional[datetime] = None
    is_archived: bool = False
    archived_at: Optional[datetime] = None


class WorkspaceCreate(WorkspaceBase):
    """Create workspace request."""
    copy_from_workspace_id: Optional[UUID] = Field(None, description="Copy settings from existing workspace")
    initial_member_ids: List[UUID] = Field(default_factory=list, description="Initial members to add")
    create_default_channels: bool = Field(True, description="Create default channels/resources")


class WorkspaceUpdate(BaseRequest):
    """Update workspace request."""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=1000)
    icon: Optional[str] = None
    color: Optional[str] = Field(None, pattern="^#[0-9A-Fa-f]{6}$")
    cover_image_url: Optional[HttpUrl] = None
    
    # Organization
    department: Optional[str] = Field(None, max_length=100)
    cost_center: Optional[str] = Field(None, max_length=50)
    
    # Settings
    is_private: Optional[bool] = None
    allow_guest_access: Optional[bool] = None
    default_member_role: Optional[MemberRole] = None
    
    # Metadata
    tags: Optional[List[str]] = Field(None, max_items=10)
    custom_fields: Optional[Dict[str, Any]] = None


# ========== Workspace Operations ==========

class CreateWorkspaceRequest(WorkspaceCreate):
    """Complete workspace creation request."""
    send_welcome_message: bool = Field(True, description="Send welcome message to initial members")


class CreateWorkspaceResponse(BaseResponse):
    """Workspace creation response."""
    workspace: WorkspaceRead
    invitations_sent: int = 0
    default_resources_created: List[str] = Field(default_factory=list)


class GetWorkspaceResponse(BaseResponse):
    """Single workspace response."""
    workspace: WorkspaceRead
    user_role: Optional[MemberRole] = None
    user_permissions: List[str] = Field(default_factory=list)


class UpdateWorkspaceResponse(BaseResponse):
    """Workspace update response."""
    workspace: WorkspaceRead
    changes_applied: List[str] = Field(default_factory=list)


class DeleteWorkspaceRequest(BaseRequest):
    """Delete workspace request."""
    confirmation_text: str = Field(..., description="User must type workspace name to confirm")
    delete_mode: Literal["soft", "hard"] = Field("soft", description="Deletion type")
    transfer_to_workspace_id: Optional[UUID] = Field(None, description="Transfer resources to another workspace")
    reason: Optional[str] = Field(None, max_length=500)


class DeleteWorkspaceResponse(BaseResponse):
    """Workspace deletion response."""
    deleted: bool
    deletion_date: Optional[datetime] = Field(None, description="When workspace will be permanently deleted")
    resources_transferred: Dict[str, int] = Field(default_factory=dict)
    members_removed: int = 0


class ArchiveWorkspaceRequest(BaseRequest):
    """Archive workspace request."""
    reason: Optional[str] = Field(None, max_length=500)
    notify_members: bool = Field(True)


class ArchiveWorkspaceResponse(BaseResponse):
    """Archive response."""
    archived: bool
    archived_at: datetime
    members_notified: int = 0


class RestoreWorkspaceRequest(BaseRequest):
    """Restore archived workspace."""
    restore_members: bool = Field(True, description="Re-add previous members")
    reason: Optional[str] = Field(None, max_length=500)


class RestoreWorkspaceResponse(BaseResponse):
    """Restore response."""
    restored: bool
    workspace: WorkspaceRead
    members_restored: int = 0


# ========== Workspace Lists ==========

class ListWorkspacesRequest(PaginationRequest):
    """List workspaces request."""
    search: Optional[str] = Field(None, description="Search in name and description")
    type: Optional[WorkspaceType] = None
    status: Optional[WorkspaceStatus] = None
    parent_workspace_id: Optional[UUID] = Field(None, description="Filter by parent")
    
    # Filters
    is_member: Optional[bool] = Field(None, description="Workspaces user is member of")
    is_admin: Optional[bool] = Field(None, description="Workspaces user administers")
    is_private: Optional[bool] = None
    is_archived: Optional[bool] = Field(False, description="Include archived workspaces")
    
    # Include options
    include_hierarchy: bool = Field(False, description="Include parent/child relationships")
    include_stats: bool = Field(False, description="Include usage statistics")


class ListWorkspacesResponse(PaginatedResponse[WorkspaceRead]):
    """Paginated workspace list."""
    hierarchy: Optional[Dict[str, Any]] = Field(None, description="Workspace hierarchy tree")
    summary: Dict[str, Any] = Field(default_factory=dict)


# ========== Workspace Members ==========

class WorkspaceMember(BaseModel):
    """Workspace member model."""
    id: UUID
    user_id: UUID
    workspace_id: UUID
    role: MemberRole
    joined_at: datetime
    invited_by: Optional[UUID] = None
    
    # User info (when expanded)
    email: Optional[EmailStr] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    avatar_url: Optional[HttpUrl] = None
    
    # Activity
    last_active_at: Optional[datetime] = None
    contribution_score: int = Field(0, description="Member contribution metric")
    is_active: bool = True


class AddMemberRequest(BaseRequest):
    """Add member to workspace."""
    user_id: Optional[UUID] = Field(None, description="Existing user ID")
    email: Optional[EmailStr] = Field(None, description="Email for new user invitation")
    role: MemberRole = Field(MemberRole.MEMBER, description="Member role")
    permissions: List[str] = Field(default_factory=list, description="Additional permissions")
    send_notification: bool = Field(True, description="Notify user")
    personal_message: Optional[str] = Field(None, max_length=500)
    
    @field_validator('email')
    @classmethod
    def user_or_email(cls, v, info):
        if not v and not info.data.get('user_id'):
            raise ValueError('Either user_id or email must be provided')
        return v


class AddMemberResponse(BaseResponse):
    """Add member response."""
    member: WorkspaceMember
    invitation_sent: bool = False
    invitation_url: Optional[str] = None


class UpdateMemberRequest(BaseRequest):
    """Update member in workspace."""
    role: Optional[MemberRole] = None
    permissions: Optional[List[str]] = None
    is_active: Optional[bool] = None


class UpdateMemberResponse(BaseResponse):
    """Update member response."""
    member: WorkspaceMember
    changes_applied: List[str]


class RemoveMemberRequest(BaseRequest):
    """Remove member from workspace."""
    user_id: UUID
    reason: Optional[str] = Field(None, max_length=500)
    notify_user: bool = Field(True)
    transfer_ownership_to: Optional[UUID] = Field(None, description="Transfer owned resources to another user")


class RemoveMemberResponse(BaseResponse):
    """Remove member response."""
    removed: bool
    resources_transferred: Dict[str, int] = Field(default_factory=dict)
    notification_sent: bool


class ListMembersRequest(PaginationRequest):
    """List workspace members."""
    workspace_id: UUID
    search: Optional[str] = Field(None, description="Search in name and email")
    role: Optional[MemberRole] = None
    is_active: Optional[bool] = None
    joined_after: Optional[datetime] = None
    joined_before: Optional[datetime] = None
    include_pending: bool = Field(False, description="Include pending invitations")


class ListMembersResponse(PaginatedResponse[WorkspaceMember]):
    """Paginated member list."""
    role_distribution: Dict[str, int] = Field(default_factory=dict)
    active_count: int
    inactive_count: int


# ========== Workspace Settings ==========

class WorkspaceSettings(BaseModel):
    """Workspace-specific settings."""
    # General
    timezone: str = "UTC"
    locale: str = "en-US"
    week_starts_on: Literal["sunday", "monday"] = "monday"
    
    # Permissions
    members_can_invite: bool = True
    members_can_create_projects: bool = True
    members_can_delete_own: bool = True
    require_approval_to_join: bool = False
    
    # Notifications
    notify_on_member_join: bool = True
    notify_on_member_leave: bool = True
    notify_on_resource_create: bool = False
    daily_digest_enabled: bool = False
    
    # Limits
    max_file_size_mb: int = 100
    max_storage_gb: int = 10
    retention_days: int = 90
    
    # Integrations
    slack_channel: Optional[str] = None
    teams_channel: Optional[str] = None
    webhook_url: Optional[HttpUrl] = None
    
    # Features
    features_enabled: Dict[str, bool] = Field(default_factory=dict)
    modules_enabled: List[str] = Field(default_factory=list)


class UpdateWorkspaceSettingsRequest(BaseRequest):
    """Update workspace settings."""
    settings: WorkspaceSettings


class UpdateWorkspaceSettingsResponse(BaseResponse):
    """Settings update response."""
    settings: WorkspaceSettings
    changes_applied: List[str]
    requires_member_refresh: bool = Field(False, description="Members need to refresh for changes")


# ========== Workspace Resources ==========

class WorkspaceResource(BaseModel):
    """Workspace resource model."""
    id: UUID
    workspace_id: UUID
    type: ResourceType
    name: str
    description: Optional[str] = None
    
    # Metadata
    size_bytes: Optional[int] = None
    mime_type: Optional[str] = None
    url: Optional[str] = None
    
    # Ownership
    created_by: UUID
    created_at: datetime
    updated_at: datetime
    
    # Access
    is_public: bool = False
    access_count: int = 0
    last_accessed_at: Optional[datetime] = None


class ListWorkspaceResourcesRequest(PaginationRequest):
    """List workspace resources."""
    workspace_id: UUID
    type: Optional[ResourceType] = None
    created_by: Optional[UUID] = None
    search: Optional[str] = None
    created_after: Optional[datetime] = None
    created_before: Optional[datetime] = None


class ListWorkspaceResourcesResponse(PaginatedResponse[WorkspaceResource]):
    """Paginated resource list."""
    total_size_bytes: int
    type_distribution: Dict[str, int]


# ========== Workspace Activity ==========

class WorkspaceActivity(BaseModel):
    """Workspace activity entry."""
    id: UUID
    workspace_id: UUID
    user_id: UUID
    action: str
    resource_type: Optional[str] = None
    resource_id: Optional[UUID] = None
    details: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    
    # User info (when expanded)
    user_name: Optional[str] = None
    user_avatar: Optional[str] = None


class ListWorkspaceActivityRequest(PaginationRequest):
    """List workspace activity."""
    workspace_id: UUID
    user_id: Optional[UUID] = None
    action: Optional[str] = None
    resource_type: Optional[str] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None


class ListWorkspaceActivityResponse(PaginatedResponse[WorkspaceActivity]):
    """Paginated activity list."""
    activity_summary: Dict[str, int] = Field(default_factory=dict)
    most_active_users: List[Dict[str, Any]] = Field(default_factory=list)


# ========== Workspace Templates ==========

class WorkspaceTemplate(BaseModel):
    """Workspace template for quick setup."""
    id: UUID
    name: str
    description: str
    category: str
    icon: Optional[str] = None
    preview_url: Optional[HttpUrl] = None
    
    # Template content
    settings: WorkspaceSettings
    default_roles: List[Dict[str, Any]]
    default_channels: List[str]
    default_projects: List[Dict[str, Any]]
    
    # Metadata
    is_public: bool = True
    usage_count: int = 0
    rating: float = Field(0.0, ge=0, le=5)
    created_by: Optional[UUID] = None
    tags: List[str] = Field(default_factory=list)


class ListWorkspaceTemplatesRequest(PaginationRequest):
    """List available templates."""
    category: Optional[str] = None
    search: Optional[str] = None
    is_public: Optional[bool] = None
    min_rating: Optional[float] = Field(None, ge=0, le=5)


class ListWorkspaceTemplatesResponse(PaginatedResponse[WorkspaceTemplate]):
    """Paginated template list."""
    categories: List[str] = Field(default_factory=list)
    popular_templates: List[UUID] = Field(default_factory=list)


class CreateWorkspaceFromTemplateRequest(BaseRequest):
    """Create workspace from template."""
    template_id: UUID
    name: str = Field(..., min_length=1, max_length=255)
    slug: str = Field(..., min_length=2, max_length=50, pattern="^[a-z0-9-]+$")
    customize: Dict[str, Any] = Field(default_factory=dict, description="Customization options")


class CreateWorkspaceFromTemplateResponse(BaseResponse):
    """Template creation response."""
    workspace: WorkspaceRead
    resources_created: Dict[str, int] = Field(default_factory=dict)
    customizations_applied: List[str] = Field(default_factory=list)