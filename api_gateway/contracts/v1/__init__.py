"""API v1 Contracts - centralized imports"""

# Base models
from .base import (
    BaseRequest,
    BaseResponse,
    PaginationRequest,
    PaginatedResponse,
    ErrorResponse,
    ValidationErrorDetail,
    Envelope,
)

# Enums
from .enums import (
    # Account enums
    AccountType,
    AccountStatus,
    SubscriptionTier,
    # User enums
    UserStatus,
    UserRole,
    # Membership enums
    MembershipStatus,
    # Action enums
    BulkAction,
    ActivityAction,
    # Sort enums
    SortOrder,
    # Localization enums
    Country,
    Currency,
    Language,
    Timezone,
    # Company enums
    CompanySize,
    Industry,
)

# Account contracts
from .core.account import (
    AccountResponse,
    CreateAccountRequest,
    CreateAccountResponse,
    GetAccountResponse,
    UpdateAccountRequest,
)

# Workspace contracts
from .core.workspace import (
    WorkspaceResponse,
    CreateWorkspaceRequest,
    CreateWorkspaceResponse,
    UpdateWorkspaceRequest,
    UpdateWorkspaceResponse,
    GetWorkspaceResponse,
    ListWorkspacesRequest,
    ListWorkspacesResponse,
    WorkspaceMemberResponse,
    AddWorkspaceMemberRequest,
    AddWorkspaceMemberResponse,
    RemoveWorkspaceMemberResponse,
    ListWorkspaceMembersRequest,
    ListWorkspaceMembersResponse,
)

# User contracts
from .core.user import (
    UserResponse,
    CreateUserRequest,
    CreateUserResponse,
    UpdateUserRequest,
    UpdateUserResponse,
    GetUserResponse,
    DeleteUserResponse,
    ListUsersRequest,
    ListUsersResponse,
)

# Auth contracts
from .core.auth import (
    LoginRequest,
    LoginResponse,
    RefreshTokenRequest,
    RefreshTokenResponse,
    LogoutRequest,
    LogoutResponse,
)

# RBAC contracts
from .core.rbac import (
    RoleResponse,
    AssignRoleRequest,
    AssignRoleResponse,
    RevokeRoleRequest,
    RevokeRoleResponse,
    CheckPermissionRequest,
    CheckPermissionResponse,
    ListUserRolesRequest,
    ListUserRolesResponse,
)

# Health contracts
from .health import (
    HealthCheckResponse,
    ComponentStatus,
    DetailedHealthResponse,
)

# Audit contracts
from .core.audit import (
    AuditLogEntry,
    ListAuditLogsRequest,
    ListAuditLogsResponse,
    CreateAuditLogRequest,
    CreateAuditLogResponse,
)

__all__ = [
    # Base
    "BaseRequest",
    "BaseResponse",
    "PaginationRequest",
    "PaginatedResponse",
    "ErrorResponse",
    "ValidationErrorDetail",
    "Envelope",
    # Enums
    "AccountType",
    "AccountStatus",
    "SubscriptionTier",
    "UserStatus",
    "UserRole",
    "MembershipStatus",
    "BulkAction",
    "ActivityAction",
    "SortOrder",
    "Country",
    "Currency",
    "Language",
    "Timezone",
    "CompanySize",
    "Industry",
    # Account
    "AccountResponse",
    "CreateAccountRequest",
    "CreateAccountResponse",
    "GetAccountResponse",
    "UpdateAccountRequest",
    # Workspace
    "WorkspaceResponse",
    "CreateWorkspaceRequest",
    "CreateWorkspaceResponse",
    "UpdateWorkspaceRequest",
    "UpdateWorkspaceResponse",
    "GetWorkspaceResponse",
    "ListWorkspacesRequest",
    "ListWorkspacesResponse",
    "WorkspaceMemberResponse",
    "AddWorkspaceMemberRequest",
    "AddWorkspaceMemberResponse",
    "RemoveWorkspaceMemberResponse",
    "ListWorkspaceMembersRequest",
    "ListWorkspaceMembersResponse",
    # User
    "UserResponse",
    "CreateUserRequest",
    "CreateUserResponse",
    "UpdateUserRequest",
    "UpdateUserResponse",
    "GetUserResponse",
    "DeleteUserResponse",
    "ListUsersRequest",
    "ListUsersResponse",
    # Auth
    "LoginRequest",
    "LoginResponse",
    "RefreshTokenRequest",
    "RefreshTokenResponse",
    "LogoutRequest",
    "LogoutResponse",
    # RBAC
    "RoleResponse",
    "AssignRoleRequest",
    "AssignRoleResponse",
    "RevokeRoleRequest",
    "RevokeRoleResponse",
    "CheckPermissionRequest",
    "CheckPermissionResponse",
    "ListUserRolesRequest",
    "ListUserRolesResponse",
    # Health
    "HealthCheckResponse",
    "ComponentStatus",
    "DetailedHealthResponse",
    # Audit
    "AuditLogEntry",
    "ListAuditLogsRequest",
    "ListAuditLogsResponse",
    "CreateAuditLogRequest",
    "CreateAuditLogResponse",
]