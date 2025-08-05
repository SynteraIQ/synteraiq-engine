import enum
from sqlalchemy import Column, String, Text, ForeignKey, UniqueConstraint, CheckConstraint, JSON, Boolean, DateTime, Enum
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from .base import BaseEntity
from .mixins import SoftDeleteMixin


class RoleScope(str, enum.Enum):
    """Defines the scope level of a role"""
    ACCOUNT = "account"
    WORKSPACE = "workspace"
    PROJECT = "project"


class Role(BaseEntity, SoftDeleteMixin):
    """Defines roles that can be assigned to users"""
    __tablename__ = "roles"
    __table_args__ = (
        UniqueConstraint("slug", "account_id", name="uq_role_slug_account"),
    )
    
    # Basic Info
    name = Column(String(100), nullable=False)
    slug = Column(String(50), nullable=False, index=True)  # e.g., "account-admin", "dept-head"
    description = Column(Text, nullable=True)
    
    # Scope Definition
    scope = Column(Enum(RoleScope), nullable=False, index=True)  # What level this role operates at
    
    # Account ownership (roles are account-specific for customization)
    account_id = Column(UUID(as_uuid=True), ForeignKey("accounts.id"), nullable=False, index=True)
    
    # System flag (true for built-in roles that can't be deleted)
    is_system = Column(Boolean, default=False, nullable=False)
    
    # Metadata for UI/UX
    metadata = Column(JSON, default=dict, nullable=False)  # icon, color, display_order, etc.
    
    # Relationships
    account = relationship("Account", back_populates="roles")
    permissions = relationship("RolePermission", back_populates="role", cascade="all, delete-orphan")
    user_roles = relationship("UserRole", back_populates="role", cascade="all, delete-orphan")


class Permission(BaseEntity, SoftDeleteMixin):
    """Defines granular permissions in the system"""
    __tablename__ = "permissions"
    __table_args__ = (
        UniqueConstraint("resource", "action", name="uq_permission_resource_action"),
    )
    
    # Permission definition
    resource = Column(String(50), nullable=False, index=True)  # e.g., "project", "user", "budget"
    action = Column(String(50), nullable=False, index=True)    # e.g., "create", "read", "approve"
    description = Column(Text, nullable=True)
    
    # System flag
    is_system = Column(Boolean, default=True, nullable=False)
    
    # Relationships
    role_permissions = relationship("RolePermission", back_populates="permission", cascade="all, delete-orphan")


class RolePermission(BaseEntity):
    """Maps roles to permissions"""
    __tablename__ = "role_permissions"
    __table_args__ = (
        UniqueConstraint("role_id", "permission_id", name="uq_role_permission"),
    )
    
    role_id = Column(UUID(as_uuid=True), ForeignKey("roles.id"), nullable=False, index=True)
    permission_id = Column(UUID(as_uuid=True), ForeignKey("permissions.id"), nullable=False, index=True)
    
    # Optional conditions/constraints
    conditions = Column(JSON, nullable=True)  # e.g., {"max_amount": 1000000} for approval limits
    
    # Relationships
    role = relationship("Role", back_populates="permissions")
    permission = relationship("Permission", back_populates="role_permissions")


class UserRole(BaseEntity):
    """Maps users to roles with specific scopes"""
    __tablename__ = "user_roles"
    __table_args__ = (
        # Ensure a user has only one role per scope
        UniqueConstraint(
            "user_id", "role_id", "account_id", "workspace_id", "project_id",
            name="uq_user_role_scope"
        ),
        # Ensure scope matches role's defined scope level
        CheckConstraint(
            """
            (role_scope = 'account' AND account_id IS NOT NULL AND workspace_id IS NULL AND project_id IS NULL) OR
            (role_scope = 'workspace' AND account_id IS NOT NULL AND workspace_id IS NOT NULL AND project_id IS NULL) OR
            (role_scope = 'project' AND account_id IS NOT NULL AND workspace_id IS NOT NULL AND project_id IS NOT NULL)
            """,
            name="ck_user_role_scope_validity"
        ),
    )
    
    # User and Role
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)  # References users table
    role_id = Column(UUID(as_uuid=True), ForeignKey("roles.id"), nullable=False, index=True)
    
    # Scope (exactly one level must be specified based on role.scope)
    account_id = Column(UUID(as_uuid=True), ForeignKey("accounts.id"), nullable=False, index=True)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id"), nullable=True, index=True)
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id"), nullable=True, index=True)
    
    # Denormalized for check constraint
    role_scope = Column(Enum(RoleScope), nullable=False)
    
    # Assignment metadata
    assigned_by = Column(UUID(as_uuid=True), nullable=True)  # User who assigned this role
    expires_at = Column(DateTime, nullable=True)  # For temporary assignments
    
    # Relationships
    role = relationship("Role", back_populates="user_roles")
    account = relationship("Account")
    workspace = relationship("Workspace")
    # project = relationship("Project")  # Uncomment when Project entity is created


# Example built-in roles and permissions to be seeded:
# Roles:
# - account-admin (account scope): Full account management
# - workspace-manager (workspace scope): Manage workspace and its projects
# - project-approver (project scope): Approve project budgets
# - project-viewer (project scope): View project details
#
# Permissions:
# - account:manage, account:billing, account:users
# - workspace:manage, workspace:projects, workspace:members
# - project:create, project:read, project:update, project:approve
# - budget:approve, budget:modify
# - user:invite, user:remove, user:assign-role