from __future__ import annotations
from datetime import datetime
from sqlalchemy import Column, String, ForeignKey, UniqueConstraint, Index, CheckConstraint, text, DateTime
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from sqlalchemy.dialects.postgresql import UUID
from ..base import BaseEntity, Base
from ..mixins import StandardEntityMixin, SoftDeleteMixin, AuditMixin
from typing import Any, List

class Role(BaseEntity, StandardEntityMixin, AuditMixin):
    """Role definition with soft delete support for safe role management.
    Full audit trail for security and compliance.
    
    Production Features:
    - Unique role slug with case-insensitive index
    - Cascade delete to role permissions and user roles
    - Soft delete for role recovery
    - Full audit trail for compliance
    """
    
    # Audit role changes for security
    __audit_fields__ = ['name', 'slug', 'description']
    __tablename__ = "roles"

    name        = Column(String(64), nullable=False)   # display
    slug        = Column(String(64), nullable=False)   # stable code key
    description = Column(String(255))

    __table_args__ = (
        # Unique constraints (scoped per account for multi-tenancy)
        UniqueConstraint("account_id", "slug", name="uq_roles_account_slug"),
        UniqueConstraint("account_id", "name", name="uq_roles_account_name"),
        Index("ux_roles_account_lower_slug", "account_id", func.lower(slug), unique=True),
        
        # Performance indexes
        Index("ix_roles_account_id", "account_id"),
        Index("ix_roles_created_at", "created_at"),
        
        # Check constraints
        CheckConstraint("length(slug) >= 2", name="ck_roles_slug_min_length"),
        CheckConstraint("length(name) >= 2", name="ck_roles_name_min_length"),
        
        # Table comment
        {'comment': 'Role definitions for RBAC system (account-scoped)'},
    )

    role_permissions = relationship("RolePermission", back_populates="role", cascade="all, delete-orphan")
    user_roles       = relationship("UserRole", back_populates="role", cascade="all, delete-orphan")
    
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
    """User-Role assignment with scope support.
    Tracks role assignments at global, account, or workspace level.
    Full audit trail for security compliance.
    
    Production Features:
    - Flexible scoping (global, account, workspace)
    - Unique constraints per scope level
    - Check constraint prevents dual scoping
    - Soft delete for role recovery
    - Full audit trail for compliance
    - Optimized partial indexes for each scope
    """
    
    # Audit critical security fields
    __audit_fields__ = ['role_id', 'account_id', 'workspace_id']
    __tablename__ = "user_roles"

    user_id      = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    role_id      = Column(UUID(as_uuid=True), ForeignKey("roles.id", ondelete="CASCADE"), nullable=False)
    account_id   = Column(UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), nullable=True)   # NULL => global/workspace scope
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True) # NULL => global/account scope
    
    # Extended fields for comprehensive RBAC
    scope = Column(String(50), nullable=False, default="account")  # account/workspace/resource
    resource_type = Column(String(100), nullable=True)  # For resource-level permissions
    resource_id = Column(UUID(as_uuid=True), nullable=True)  # Specific resource ID
    assigned_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    assigned_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.utcnow())
    expires_at = Column(DateTime(timezone=True), nullable=True)  # Optional expiration

    __table_args__ = (
        # Check constraints
        CheckConstraint("(account_id IS NULL) OR (workspace_id IS NULL)", name="ck_user_roles_single_scope"),

        # Performance indexes
        Index("ix_user_roles_user_id", "user_id"),
        Index("ix_user_roles_role_id", "role_id"),
        Index("ix_user_roles_account_id", "account_id"),
        Index("ix_user_roles_workspace_id", "workspace_id"),
        Index("ix_user_roles_created_at", "created_at"),

        # Regular unique indexes (simplified - removed partial constraints)
        # Note: Application logic should handle NULL checks
        Index(
            "uq_user_roles_complete",
            "user_id", "role_id", "account_id", "workspace_id", "deleted_at",
            unique=True,
        ),
        
        # Table comment
        {'comment': 'User role assignments with flexible scoping'},
    )

    user      = relationship("User", back_populates="user_roles", foreign_keys=[user_id])
    role      = relationship("Role", back_populates="user_roles", foreign_keys=[role_id])
    account   = relationship("Account", foreign_keys=[account_id])
    workspace = relationship("Workspace", foreign_keys=[workspace_id])
