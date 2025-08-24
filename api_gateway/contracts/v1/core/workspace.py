"""
Workspace MVP contracts - Phase 1 only.
"""

from __future__ import annotations
from typing import Optional, List
from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, Field

from ..base import BaseRequest, BaseResponse, PaginationRequest, PaginatedResponse


class WorkspaceResponse(BaseModel):
    """Simple workspace info."""
    id: UUID
    name: str
    slug: str
    description: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    
    # Basic stats
    member_count: int = 0
    is_active: bool = True


class CreateWorkspaceRequest(BaseRequest):
    """Create workspace."""
    name: str = Field(..., min_length=1, max_length=255)
    slug: str = Field(..., min_length=2, max_length=50, pattern="^[a-z0-9-]+$")
    description: Optional[str] = Field(None, max_length=500)


class CreateWorkspaceResponse(BaseResponse):
    """Workspace created."""
    workspace: WorkspaceResponse


class UpdateWorkspaceRequest(BaseRequest):
    """Update workspace basics."""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=500)


class UpdateWorkspaceResponse(BaseResponse):
    """Workspace updated."""
    workspace: WorkspaceResponse


class GetWorkspaceResponse(BaseResponse):
    """Get workspace details."""
    workspace: WorkspaceResponse
    user_role: str  # admin, member, viewer


class ListWorkspacesRequest(PaginationRequest):
    """List workspaces user has access to."""
    search: Optional[str] = Field(None, description="Search in name and description")


class ListWorkspacesResponse(PaginatedResponse[WorkspaceResponse]):
    """Paginated workspaces."""
    pass


# ========== Workspace Members ==========

class WorkspaceMemberResponse(BaseModel):
    """Workspace member info."""
    user_id: UUID
    workspace_id: UUID
    role: str  # admin, member, viewer
    joined_at: datetime
    
    # User info (when expanded)
    email: Optional[str] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None


class AddWorkspaceMemberRequest(BaseRequest):
    """Add user to workspace."""
    user_id: UUID
    role: str = Field("member", pattern="^(admin|member|viewer)$")


class AddWorkspaceMemberResponse(BaseResponse):
    """Member added."""
    member: WorkspaceMemberResponse


class RemoveWorkspaceMemberResponse(BaseResponse):
    """Member removed."""
    removed: bool = True


class ListWorkspaceMembersRequest(PaginationRequest):
    """List workspace members."""
    workspace_id: UUID
    role: Optional[str] = Field(None, pattern="^(admin|member|viewer)$")


class ListWorkspaceMembersResponse(PaginatedResponse[WorkspaceMemberResponse]):
    """Paginated members."""
    pass