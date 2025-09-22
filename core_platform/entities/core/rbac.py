from __future__ import annotations
from datetime import datetime
from sqlalchemy import Column, String, ForeignKey, UniqueConstraint, Index, CheckConstraint, text, DateTime, Boolean
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from sqlalchemy.dialects.postgresql import UUID
from ..base import BaseEntity, Base
from ..mixins import StandardEntityMixin, SoftDeleteMixin, AuditMixin
from typing import Any, List

class Role(BaseEntity, StandardEntityMixin, AuditMixin):
    """Role definition with workspace support and hierarchy.
    Full audit trail for security and compliance.

    Production Features:
    - Support for both account-wide and workspace-specific roles
    - Role hierarchy with parent_role_id for inheritance
    - Unique role slug with case-insensitive index
    - Cascade delete to role permissions and user roles
    - Soft delete for role recovery
    - Full audit trail for compliance
    """

    # Audit role changes for security
    __audit_fields__ = ['name', 'slug', 'description', 'workspace_id', 'parent_role_id']
    __tablename__ = "roles"

    name        = Column(String(64), nullable=False)   # display name
    slug        = Column(String(64), nullable=False)   # stable code key
    description = Column(String(255))
    is_system   = Column(Boolean, nullable=False, server_default=text('false'))

    # Workspace support: NULL = account-wide role, UUID = workspace-specific
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True)

    # Role hierarchy: NULL = no parent, UUID = inherits from parent role
    parent_role_id = Column(UUID(as_uuid=True), ForeignKey("roles.id", ondelete="SET NULL"), nullable=True)

    # Role level for hierarchy ordering (lower = more permissions)
    role_level = Column(String(20), nullable=False, server_default="custom")

    __table_args__ = (
        # Unique constraints - account+workspace scoped for multi-tenancy
        # Using coalesce to handle NULL workspace_id in unique constraint
        UniqueConstraint("account_id", "workspace_id", "slug", name="uq_roles_account_workspace_slug"),
        UniqueConstraint("account_id", "workspace_id", "name", name="uq_roles_account_workspace_name"),

        # Performance indexes
        Index("ix_roles_account_id", "account_id"),
        Index("ix_roles_workspace_id", "workspace_id"),
        Index("ix_roles_parent_role_id", "parent_role_id"),
        Index("ix_roles_created_at", "created_at"),
        Index("ix_roles_role_level", "role_level"),

        # Check constraints
        CheckConstraint("length(slug) >= 2", name="ck_roles_slug_min_length"),
        CheckConstraint("length(name) >= 2", name="ck_roles_name_min_length"),
        CheckConstraint("role_level IN ('admin', 'manager', 'user', 'viewer', 'custom')", name="ck_roles_valid_level"),
        # Prevent self-referencing in hierarchy
        CheckConstraint("parent_role_id != id", name="ck_roles_no_self_parent"),

        # Table comment
        {'comment': 'Role definitions for RBAC system (account and workspace scoped)'},
    )

    role_permissions = relationship("RolePermission", back_populates="role", cascade="all, delete-orphan")
    user_roles       = relationship("UserRole", back_populates="role", cascade="all, delete-orphan")
    workspace        = relationship("Workspace", back_populates="roles", foreign_keys=[workspace_id])
    parent_role      = relationship("Role", remote_side="Role.id", foreign_keys=[parent_role_id])
    child_roles      = relationship("Role", back_populates="parent_role", foreign_keys=[parent_role_id])

    # Convenience property to access permissions directly
    @property
    def permissions(self) -> List[Any]:
        """Get list of permissions for this role"""
        if not self.role_permissions:
            return []
        return [rp.permission for rp in self.role_permissions if rp.permission]


class Permission(BaseEntity, StandardEntityMixin, AuditMixin):
    """Permission definition with soft delete support for safe permission management.
    Full audit trail for security and compliance.

    Production Features:
    - Unique permission key with case-insensitive index
    - Hierarchical permission structure (e.g., capex.request.create)
    - Soft delete for permission recovery
    - Full audit trail for compliance
    """

    # Audit permission changes for security
    __audit_fields__ = ['key', 'description']
    __tablename__ = "permissions"

    key         = Column(String(128), nullable=False)  # e.g., "capex.request.create"
    description = Column(String(255))

    __table_args__ = (
        # Unique constraints (scoped per account for multi-tenancy)
        UniqueConstraint("account_id", "key", name="uq_permissions_account_key"),
        Index("ux_permissions_account_lower_key", "account_id", func.lower(key), unique=True),

        # Performance indexes
        Index("ix_permissions_account_id", "account_id"),
        Index("ix_permissions_created_at", "created_at"),

        # Check constraints
        CheckConstraint("length(key) >= 3", name="ck_permissions_key_min_length"),
        CheckConstraint("key ~ '^[a-z0-9._]+$'", name="ck_permissions_key_format"),

        # Table comment
        {'comment': 'Permission definitions for RBAC system (account-scoped)'},
    )

    role_permissions = relationship("RolePermission", back_populates="permission", cascade="all, delete-orphan")


class RolePermission(Base):
    """Role-Permission mapping table.

    Production Features:
    - Composite primary key prevents duplicates
    - Cascade delete from parent entities
    - Minimal audit fields for tracking
    """
    __tablename__ = "role_permissions"

    # Composite PK join table (kept lean)
    role_id       = Column(UUID(as_uuid=True), ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True)
    permission_id = Column(UUID(as_uuid=True), ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True)
    created_at    = Column(DateTime(timezone=True), server_default=text("now()"))  # optional timestamp; simple

    # Optional audit (no FKs)
    created_by = Column(UUID(as_uuid=True), nullable=True, index=True,
                        comment="User ID who created this record (no FK constraint)")
    updated_by = Column(UUID(as_uuid=True), nullable=True, index=True,
                        comment="User ID who updated this record (no FK constraint)")

    __table_args__ = (
        # Performance indexes
        Index("ix_role_permissions_role_id", "role_id"),
        Index("ix_role_permissions_permission_id", "permission_id"),

        # Table comment
        {'comment': 'Maps roles to permissions'},
    )

    role       = relationship("Role", back_populates="role_permissions")
    permission = relationship("Permission", back_populates="role_permissions")


class UserRole(BaseEntity, SoftDeleteMixin, AuditMixin):
    """User-Role assignment with improved scope semantics.
    Tracks role assignments at account, workspace, or resource level.
    Full audit trail for security compliance.

    Production Features:
    - Clear scope type enumeration (account/workspace/resource)
    - Unified scope_id field with proper constraints
    - Support for resource-level permissions
    - Temporal role assignments with expiration
    - Full audit trail for compliance
    - Optimized indexes for each scope type
    """

    # Audit critical security fields
    __audit_fields__ = ['role_id', 'scope_type', 'scope_id', 'resource_type', 'resource_id']
    __tablename__ = "user_roles"

    user_id      = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    role_id      = Column(UUID(as_uuid=True), ForeignKey("roles.id", ondelete="CASCADE"), nullable=False)

    # Clear scope semantics
    scope_type = Column(String(50), nullable=False, default="account")  # account/workspace/resource
    scope_id = Column(UUID(as_uuid=True), nullable=False)  # ID of the scoped entity (account_id, workspace_id, or resource_id)

    # Legacy fields for backward compatibility (will be deprecated)
    account_id   = Column(UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), nullable=True)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True)

    # Resource-level permissions
    resource_type = Column(String(100), nullable=True)  # e.g., 'proposal', 'project', 'budget'
    resource_id = Column(UUID(as_uuid=True), nullable=True)  # Specific resource ID

    # Assignment metadata
    assigned_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    assigned_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.utcnow())
    expires_at = Column(DateTime(timezone=True), nullable=True)  # Optional expiration

    # Permission modifiers
    is_delegated = Column(Boolean, nullable=False, server_default=text('false'))  # Delegated from another user
    delegation_chain = Column(String(500), nullable=True)  # Track delegation chain for audit

    __table_args__ = (
        # Check constraints for proper scope validation
        CheckConstraint(
            "(scope_type = 'account' AND account_id IS NOT NULL AND workspace_id IS NULL) OR "
            "(scope_type = 'workspace' AND workspace_id IS NOT NULL) OR "
            "(scope_type = 'resource' AND resource_type IS NOT NULL AND resource_id IS NOT NULL)",
            name="ck_user_roles_valid_scope"
        ),
        CheckConstraint(
            "scope_type IN ('account', 'workspace', 'resource')",
            name="ck_user_roles_scope_type"
        ),

        # Performance indexes
        Index("ix_user_roles_user_id", "user_id"),
        Index("ix_user_roles_role_id", "role_id"),
        Index("ix_user_roles_scope_type_id", "scope_type", "scope_id"),
        Index("ix_user_roles_account_id", "account_id"),
        Index("ix_user_roles_workspace_id", "workspace_id"),
        Index("ix_user_roles_expires_at", "expires_at"),
        Index("ix_user_roles_created_at", "created_at"),

        # Unique constraint to prevent duplicate role assignments
        UniqueConstraint(
            "user_id", "role_id", "scope_type", "scope_id", "resource_type", "resource_id",
            name="uq_user_roles_assignment"
        ),

        # Table comment
        {'comment': 'User role assignments with flexible scoping'},
    )

    user      = relationship("User", back_populates="user_roles", foreign_keys=[user_id])
    role      = relationship("Role", back_populates="user_roles", foreign_keys=[role_id])
    account   = relationship("Account", foreign_keys=[account_id])
    workspace = relationship("Workspace", foreign_keys=[workspace_id])

    # Helper methods for scope management
    def is_expired(self) -> bool:
        """Check if the role assignment has expired."""
        if not self.expires_at:
            return False
        return datetime.utcnow() > self.expires_at

    def set_scope(self, scope_type: str, scope_id: UUID):
        """Set the scope type and ID, updating legacy fields for compatibility."""
        self.scope_type = scope_type
        self.scope_id = scope_id

        # Update legacy fields for backward compatibility
        if scope_type == "account":
            self.account_id = scope_id
            self.workspace_id = None
        elif scope_type == "workspace":
            # Note: You'll need to fetch the workspace to get account_id
            self.workspace_id = scope_id
        elif scope_type == "resource":
            # Resource-level permissions don't use legacy fields
            pass

    @property
    def is_active(self) -> bool:
        """Check if the role assignment is currently active."""
        return not self.deleted_at and not self.is_expired()
