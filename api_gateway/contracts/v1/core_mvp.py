"""
MVP API Contracts - Simplified core functionality only.

Start simple, enhance later based on actual needs.
"""

from __future__ import annotations
from typing import Optional, List, Dict, Any
from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, EmailStr, Field

from .base import BaseRequest, BaseResponse, PaginationRequest, PaginatedResponse


# ========== Authentication (MVP) ==========

class LoginRequest(BaseRequest):
    """Simple login."""
    email: EmailStr
    password: str
    account_slug: Optional[str] = None  # For multi-tenant


class LoginResponse(BaseResponse):
    """Login response with token."""
    access_token: str
    refresh_token: str
    user_id: UUID
    account_id: UUID
    workspace_id: UUID  # Default workspace
    expires_in: int = 3600


class RefreshTokenRequest(BaseRequest):
    """Refresh access token."""
    refresh_token: str


class LogoutRequest(BaseRequest):
    """Simple logout."""
    refresh_token: Optional[str] = None


# ========== Account (MVP) ==========

class AccountResponse(BaseModel):
    """Simple account info."""
    id: UUID
    name: str
    slug: str
    created_at: datetime
    user_count: int = 0
    workspace_count: int = 0


class CreateAccountRequest(BaseRequest):
    """Create account with admin user."""
    # Account info
    account_name: str
    account_slug: str
    
    # Admin user
    admin_email: EmailStr
    admin_password: str
    admin_first_name: str
    admin_last_name: str


class CreateAccountResponse(BaseResponse):
    """Account created."""
    account: AccountResponse
    admin_user_id: UUID
    workspace_id: UUID
    access_token: str  # Auto-login admin


# ========== User (MVP) ==========

class UserResponse(BaseModel):
    """Simple user info."""
    id: UUID
    email: EmailStr
    first_name: str
    last_name: str
    is_active: bool = True
    created_at: datetime


class CreateUserRequest(BaseRequest):
    """Create user in account."""
    email: EmailStr
    first_name: str
    last_name: str
    password: str
    role: str = "member"  # admin, member, viewer


class ListUsersRequest(PaginationRequest):
    """List users with basic filtering."""
    search: Optional[str] = None
    is_active: Optional[bool] = None


class ListUsersResponse(PaginatedResponse[UserResponse]):
    """Paginated users."""
    pass


# ========== Workspace (MVP) ==========

class WorkspaceResponse(BaseModel):
    """Simple workspace info."""
    id: UUID
    name: str
    slug: str
    description: Optional[str] = None
    member_count: int = 0
    created_at: datetime


class CreateWorkspaceRequest(BaseRequest):
    """Create workspace."""
    name: str
    slug: str
    description: Optional[str] = None


class ListWorkspacesRequest(PaginationRequest):
    """List workspaces user has access to."""
    search: Optional[str] = None


class ListWorkspacesResponse(PaginatedResponse[WorkspaceResponse]):
    """Paginated workspaces."""
    pass


class AddWorkspaceMemberRequest(BaseRequest):
    """Add user to workspace."""
    user_id: UUID
    role: str = "member"  # admin, member, viewer


# ========== Role & Permissions (MVP) ==========

class RoleResponse(BaseModel):
    """Simple role info."""
    id: UUID
    name: str
    slug: str
    permissions: List[str]  # Simple permission keys


class AssignRoleRequest(BaseRequest):
    """Assign role to user."""
    user_id: UUID
    role_id: UUID
    workspace_id: Optional[UUID] = None  # Workspace-specific role


class CheckPermissionRequest(BaseRequest):
    """Check if user has permission."""
    user_id: UUID
    permission: str  # e.g., "workspace.create", "user.delete"
    workspace_id: Optional[UUID] = None


class CheckPermissionResponse(BaseResponse):
    """Permission check result."""
    has_permission: bool


# ========== Audit (MVP) ==========

class AuditLogEntry(BaseModel):
    """Simple audit log."""
    id: UUID
    action: str  # CREATE, UPDATE, DELETE, LOGIN, etc.
    entity_type: str  # User, Workspace, etc.
    entity_id: UUID
    actor_id: UUID
    created_at: datetime
    details: Optional[Dict[str, Any]] = None


class ListAuditLogsRequest(PaginationRequest):
    """List audit logs with basic filtering."""
    entity_type: Optional[str] = None
    entity_id: Optional[UUID] = None
    actor_id: Optional[UUID] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None


class ListAuditLogsResponse(PaginatedResponse[AuditLogEntry]):
    """Paginated audit logs."""
    pass


# ========== Health Check (MVP) ==========

class HealthCheckResponse(BaseResponse):
    """Simple health check."""
    status: str  # healthy, degraded, unhealthy
    version: str
    database: bool
    cache: bool
    uptime_seconds: int


# ========== Common Error Response ==========

class ErrorDetail(BaseModel):
    """Error details."""
    code: str
    message: str
    field: Optional[str] = None


class ErrorResponse(BaseResponse):
    """Standard error response."""
    success: bool = False
    error: ErrorDetail


# ========== Essential Operations Summary ==========
"""
MVP API Operations:

1. Authentication:
   - POST /auth/login
   - POST /auth/refresh
   - POST /auth/logout

2. Account:
   - POST /accounts (create with admin)
   - GET /accounts/current

3. Users:
   - GET /users (list)
   - POST /users (create)
   - GET /users/{id}
   - PATCH /users/{id} (update)
   - DELETE /users/{id} (soft delete)

4. Workspaces:
   - GET /workspaces (list)
   - POST /workspaces (create)
   - GET /workspaces/{id}
   - POST /workspaces/{id}/members (add member)
   - DELETE /workspaces/{id}/members/{user_id} (remove)

5. Permissions:
   - POST /permissions/check
   - POST /roles/assign

6. Audit:
   - GET /audit-logs (list with filters)

7. Health:
   - GET /health

That's it for MVP! Everything else can be added later.
"""