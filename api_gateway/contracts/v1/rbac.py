"""
Role-Based Access Control (RBAC) contracts.

Provides contracts for:
- Roles and permissions management
- User role assignments
- Permission checks
- Access control policies
"""

from __future__ import annotations
from typing import Optional, List, Dict, Any, Literal
from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, Field, field_validator

from .base import BaseRequest, BaseResponse, PaginationRequest, PaginatedResponse
from .enums import RoleScope, PermissionCategory


# ========== Permission Models ==========

class PermissionBase(BaseModel):
    """Base permission fields."""
    key: str = Field(..., min_length=1, max_length=100, pattern="^[a-z]+[a-z0-9_]*[a-z0-9]+$")
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=500)
    category: PermissionCategory
    resource_type: Optional[str] = Field(None, description="Resource this permission applies to")
    actions: List[str] = Field(default_factory=list, description="Allowed actions (create, read, update, delete)")
    
    # Constraints
    requires_mfa: bool = Field(False, description="Requires MFA to use this permission")
    requires_approval: bool = Field(False, description="Requires approval workflow")
    is_dangerous: bool = Field(False, description="Marks high-risk permissions")
    
    # Dependencies
    depends_on: List[str] = Field(default_factory=list, description="Required permissions")
    conflicts_with: List[str] = Field(default_factory=list, description="Conflicting permissions")


class PermissionRead(PermissionBase):
    """Permission response model."""
    id: UUID
    created_at: datetime
    updated_at: datetime
    is_system: bool = Field(False, description="System permission (cannot be modified)")
    usage_count: int = Field(0, description="Number of roles using this permission")


class PermissionCreate(PermissionBase):
    """Create permission request."""
    pass


class PermissionUpdate(BaseRequest):
    """Update permission request."""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=500)
    category: Optional[PermissionCategory] = None
    requires_mfa: Optional[bool] = None
    requires_approval: Optional[bool] = None
    is_dangerous: Optional[bool] = None


# ========== Role Models ==========

class RoleBase(BaseModel):
    """Base role fields."""
    name: str = Field(..., min_length=1, max_length=100)
    slug: str = Field(..., min_length=1, max_length=50, pattern="^[a-z0-9-]+$")
    description: Optional[str] = Field(None, max_length=500)
    scope: RoleScope = Field(RoleScope.WORKSPACE, description="Role application scope")
    
    # Configuration
    is_default: bool = Field(False, description="Automatically assigned to new users")
    is_admin: bool = Field(False, description="Has administrative privileges")
    priority: int = Field(0, description="Resolution priority (higher wins)")
    
    # Limits
    max_users: Optional[int] = Field(None, description="Maximum users with this role")
    expires_after_days: Optional[int] = Field(None, description="Auto-expire after N days")
    
    # Visual
    color: Optional[str] = Field(None, pattern="^#[0-9A-Fa-f]{6}$", description="Display color")
    icon: Optional[str] = Field(None, description="Icon identifier")


class RoleRead(RoleBase):
    """Role response model."""
    id: UUID
    account_id: Optional[UUID] = None
    created_at: datetime
    updated_at: datetime
    created_by: Optional[UUID] = None
    
    # Relationships
    permissions: List[PermissionRead] = Field(default_factory=list)
    permission_count: int = 0
    user_count: int = 0
    
    # Status
    is_system: bool = Field(False, description="System role (cannot be deleted)")
    is_active: bool = True


class RoleCreate(RoleBase):
    """Create role request."""
    permission_ids: List[UUID] = Field(default_factory=list, description="Initial permissions")
    copy_from_role_id: Optional[UUID] = Field(None, description="Copy permissions from existing role")


class RoleUpdate(BaseRequest):
    """Update role request."""
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = Field(None, max_length=500)
    is_default: Optional[bool] = None
    is_admin: Optional[bool] = None
    priority: Optional[int] = None
    max_users: Optional[int] = None
    expires_after_days: Optional[int] = None
    color: Optional[str] = Field(None, pattern="^#[0-9A-Fa-f]{6}$")
    icon: Optional[str] = None


# ========== Role Assignment Models ==========

class UserRoleBase(BaseModel):
    """Base user-role assignment."""
    user_id: UUID
    role_id: UUID
    scope: RoleScope
    scope_id: Optional[UUID] = Field(None, description="Workspace/Resource ID for scoped roles")
    
    # Time bounds
    starts_at: Optional[datetime] = Field(None, description="When role becomes active")
    expires_at: Optional[datetime] = Field(None, description="When role expires")
    
    # Metadata
    granted_by: Optional[UUID] = Field(None, description="User who granted this role")
    reason: Optional[str] = Field(None, max_length=500, description="Assignment reason")


class UserRoleRead(UserRoleBase):
    """User-role assignment response."""
    id: UUID
    created_at: datetime
    updated_at: datetime
    is_active: bool = Field(True, description="Currently active")
    is_expired: bool = Field(False, description="Has expired")
    
    # Expanded info
    role: Optional[RoleRead] = None
    user_email: Optional[str] = None
    workspace_name: Optional[str] = None


class UserRoleAssign(BaseModel):
    """Assign role to user."""
    user_id: UUID
    role_id: UUID
    scope: RoleScope = RoleScope.WORKSPACE
    scope_id: Optional[UUID] = None
    starts_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    reason: Optional[str] = Field(None, max_length=500)
    notify_user: bool = Field(True, description="Send notification to user")


# ========== RBAC Operations ==========

# --- Permissions ---

class CreatePermissionRequest(PermissionCreate):
    """Create permission request."""
    pass


class CreatePermissionResponse(BaseResponse):
    """Permission creation response."""
    permission: PermissionRead


class UpdatePermissionRequest(PermissionUpdate):
    """Update permission request."""
    pass


class UpdatePermissionResponse(BaseResponse):
    """Permission update response."""
    permission: PermissionRead
    changes_applied: List[str]


class DeletePermissionRequest(BaseRequest):
    """Delete permission request."""
    force: bool = Field(False, description="Force delete even if in use")


class DeletePermissionResponse(BaseResponse):
    """Permission deletion response."""
    deleted: bool
    affected_roles: List[UUID] = Field(default_factory=list)


class ListPermissionsRequest(PaginationRequest):
    """List permissions request."""
    search: Optional[str] = None
    category: Optional[PermissionCategory] = None
    resource_type: Optional[str] = None
    is_dangerous: Optional[bool] = None
    include_system: bool = Field(True, description="Include system permissions")


class ListPermissionsResponse(PaginatedResponse[PermissionRead]):
    """Paginated permission list."""
    categories: Dict[str, int] = Field(default_factory=dict, description="Count by category")


# --- Roles ---

class CreateRoleRequest(RoleCreate):
    """Create role request."""
    pass


class CreateRoleResponse(BaseResponse):
    """Role creation response."""
    role: RoleRead


class UpdateRoleRequest(RoleUpdate):
    """Update role request."""
    pass


class UpdateRoleResponse(BaseResponse):
    """Role update response."""
    role: RoleRead
    changes_applied: List[str]


class DeleteRoleRequest(BaseRequest):
    """Delete role request."""
    reassign_to_role_id: Optional[UUID] = Field(None, description="Reassign users to this role")
    force: bool = Field(False, description="Force delete even if users assigned")


class DeleteRoleResponse(BaseResponse):
    """Role deletion response."""
    deleted: bool
    users_reassigned: int = Field(0, description="Number of users reassigned")


class ListRolesRequest(PaginationRequest):
    """List roles request."""
    search: Optional[str] = None
    scope: Optional[RoleScope] = None
    is_admin: Optional[bool] = None
    is_default: Optional[bool] = None
    include_permissions: bool = Field(False, description="Include full permission details")
    include_system: bool = Field(True, description="Include system roles")


class ListRolesResponse(PaginatedResponse[RoleRead]):
    """Paginated role list."""
    summary: Dict[str, Any] = Field(default_factory=dict)


# --- Role Permissions ---

class AddPermissionsToRoleRequest(BaseRequest):
    """Add permissions to role."""
    permission_ids: List[UUID] = Field(..., min_items=1)
    check_conflicts: bool = Field(True, description="Check for permission conflicts")


class AddPermissionsToRoleResponse(BaseResponse):
    """Add permissions response."""
    added: List[UUID]
    already_had: List[UUID]
    conflicts_detected: List[str] = Field(default_factory=list)
    role: RoleRead


class RemovePermissionsFromRoleRequest(BaseRequest):
    """Remove permissions from role."""
    permission_ids: List[UUID] = Field(..., min_items=1)


class RemovePermissionsFromRoleResponse(BaseResponse):
    """Remove permissions response."""
    removed: List[UUID]
    not_found: List[UUID]
    role: RoleRead


class SetRolePermissionsRequest(BaseRequest):
    """Replace all role permissions."""
    permission_ids: List[UUID]
    validate_dependencies: bool = Field(True, description="Validate permission dependencies")


class SetRolePermissionsResponse(BaseResponse):
    """Set permissions response."""
    role: RoleRead
    added: List[UUID]
    removed: List[UUID]
    dependency_warnings: List[str] = Field(default_factory=list)


# --- User Roles ---

class AssignRoleRequest(UserRoleAssign):
    """Assign role to user."""
    pass


class AssignRoleResponse(BaseResponse):
    """Role assignment response."""
    assignment: UserRoleRead
    effective_permissions: List[str] = Field(default_factory=list)
    notification_sent: bool


class RevokeRoleRequest(BaseRequest):
    """Revoke role from user."""
    user_id: UUID
    role_id: UUID
    scope_id: Optional[UUID] = None
    reason: Optional[str] = Field(None, max_length=500)
    notify_user: bool = Field(True)


class RevokeRoleResponse(BaseResponse):
    """Role revocation response."""
    revoked: bool
    revoked_at: datetime
    notification_sent: bool


class ListUserRolesRequest(PaginationRequest):
    """List user's roles."""
    user_id: UUID
    scope: Optional[RoleScope] = None
    scope_id: Optional[UUID] = None
    include_expired: bool = Field(False)
    include_permissions: bool = Field(False)


class ListUserRolesResponse(PaginatedResponse[UserRoleRead]):
    """User's roles list."""
    effective_permissions: List[str] = Field(default_factory=list)
    is_admin: bool = False


class ListRoleUsersRequest(PaginationRequest):
    """List users with a role."""
    role_id: UUID
    scope_id: Optional[UUID] = None
    include_expired: bool = Field(False)


class ListRoleUsersResponse(PaginatedResponse[UserRoleRead]):
    """Role's users list."""
    total_active: int
    total_expired: int


# --- Permission Checks ---

class CheckPermissionRequest(BaseRequest):
    """Check if user has permission."""
    user_id: UUID
    permission_key: str
    scope: RoleScope = RoleScope.WORKSPACE
    scope_id: Optional[UUID] = None
    resource_id: Optional[UUID] = Field(None, description="Specific resource to check")
    action: Optional[str] = Field(None, description="Specific action to check")


class CheckPermissionResponse(BaseResponse):
    """Permission check result."""
    has_permission: bool
    reason: Optional[str] = Field(None, description="Why permission was granted/denied")
    matching_roles: List[UUID] = Field(default_factory=list, description="Roles granting this permission")
    requires_mfa: bool = False
    requires_approval: bool = False


class CheckMultiplePermissionsRequest(BaseRequest):
    """Check multiple permissions."""
    user_id: UUID
    permissions: List[str] = Field(..., min_items=1, max_items=50)
    scope: RoleScope = RoleScope.WORKSPACE
    scope_id: Optional[UUID] = None
    require_all: bool = Field(False, description="User must have ALL permissions")


class CheckMultiplePermissionsResponse(BaseResponse):
    """Multiple permission check results."""
    results: Dict[str, bool] = Field(default_factory=dict, description="Permission key -> has permission")
    has_all: bool
    has_any: bool
    missing: List[str] = Field(default_factory=list)


# --- Effective Permissions ---

class GetEffectivePermissionsRequest(BaseRequest):
    """Get user's effective permissions."""
    user_id: UUID
    scope: Optional[RoleScope] = None
    scope_id: Optional[UUID] = None
    include_inherited: bool = Field(True, description="Include permissions from parent scopes")
    group_by_category: bool = Field(False)


class GetEffectivePermissionsResponse(BaseResponse):
    """Effective permissions response."""
    permissions: List[PermissionRead]
    permission_keys: List[str]
    by_category: Optional[Dict[str, List[str]]] = None
    by_role: Dict[UUID, List[str]] = Field(default_factory=dict)
    is_admin: bool = False
    total_count: int


# --- Bulk Operations ---

class BulkAssignRolesRequest(BaseRequest):
    """Bulk assign roles."""
    assignments: List[UserRoleAssign] = Field(..., min_items=1, max_items=100)
    skip_notifications: bool = Field(False)
    continue_on_error: bool = Field(False)


class BulkAssignRolesResponse(BaseResponse):
    """Bulk assignment response."""
    successful: int
    failed: int
    assignments: List[UserRoleRead]
    errors: List[Dict[str, Any]] = Field(default_factory=list)


class BulkRevokeRolesRequest(BaseRequest):
    """Bulk revoke roles."""
    user_ids: List[UUID] = Field(..., min_items=1, max_items=100)
    role_ids: List[UUID] = Field(..., min_items=1, max_items=20)
    reason: Optional[str] = Field(None, max_length=500)
    skip_notifications: bool = Field(False)


class BulkRevokeRolesResponse(BaseResponse):
    """Bulk revocation response."""
    revoked_count: int
    not_found_count: int
    details: List[Dict[str, Any]] = Field(default_factory=list)