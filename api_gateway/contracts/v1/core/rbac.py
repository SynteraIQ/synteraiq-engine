"""
RBAC MVP contracts - Phase 1 only.
Simple role and permission management.
"""

from __future__ import annotations
from typing import Optional, List
from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, Field

from ..base import BaseRequest, BaseResponse, PaginationRequest, PaginatedResponse


class RoleResponse(BaseModel):
    """Simple role info."""
    id: UUID
    name: str
    slug: str
    permissions: List[str]  # Simple permission keys
    created_at: datetime


class AssignRoleRequest(BaseRequest):
    """Assign role to user."""
    user_id: UUID
    role_id: UUID
    workspace_id: Optional[UUID] = None  # Workspace-specific role


class AssignRoleResponse(BaseResponse):
    """Role assigned."""
    assigned: bool = True
    role: RoleResponse


class RevokeRoleRequest(BaseRequest):
    """Revoke role from user."""
    user_id: UUID
    role_id: UUID
    workspace_id: Optional[UUID] = None


class RevokeRoleResponse(BaseResponse):
    """Role revoked."""
    revoked: bool = True


class CheckPermissionRequest(BaseRequest):
    """Check if user has permission."""
    user_id: UUID
    permission: str = Field(..., description="Permission key (e.g., 'workspace.create')")
    workspace_id: Optional[UUID] = None


class CheckPermissionResponse(BaseResponse):
    """Permission check result."""
    has_permission: bool
    source: Optional[str] = Field(None, description="Which role grants this permission")


class ListUserRolesRequest(BaseRequest):
    """List user's roles."""
    user_id: UUID
    workspace_id: Optional[UUID] = None


class ListUserRolesResponse(BaseResponse):
    """User's roles."""
    roles: List[RoleResponse]
    effective_permissions: List[str]  # All permissions from all roles