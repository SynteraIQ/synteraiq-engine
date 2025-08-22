from __future__ import annotations
from sqlalchemy import Column, String, ForeignKey, UniqueConstraint, Index, CheckConstraint, text, DateTime
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from sqlalchemy.dialects.postgresql import UUID
from .base import BaseEntity, Base
from .mixins import SoftDeleteMixin

class Role(BaseEntity, SoftDeleteMixin):
    """Role definition with soft delete support for safe role management."""
    __tablename__ = "roles"

    name        = Column(String(64), nullable=False)   # display
    slug        = Column(String(64), nullable=False)   # stable code key
    description = Column(String(255))

    __table_args__ = (
        UniqueConstraint("slug", name="uq_roles_slug"),
        UniqueConstraint("name", name="uq_roles_name"),
        Index("ux_roles_lower_slug", func.lower(slug), unique=True),
    )

    role_permissions = relationship("RolePermission", back_populates="role", cascade="all, delete-orphan")
    user_roles       = relationship("UserRole", back_populates="role", cascade="all, delete-orphan")


class Permission(BaseEntity, SoftDeleteMixin):
    """Permission definition with soft delete support for safe permission management."""
    __tablename__ = "permissions"

    key         = Column(String(128), nullable=False)  # e.g., "capex.request.create"
    description = Column(String(255))

    __table_args__ = (
        UniqueConstraint("key", name="uq_permissions_key"),
        Index("ux_permissions_lower_key", func.lower(key), unique=True),
    )

    role_permissions = relationship("RolePermission", back_populates="permission", cascade="all, delete-orphan")


class RolePermission(Base):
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

    role       = relationship("Role", back_populates="role_permissions")
    permission = relationship("Permission", back_populates="role_permissions")


class UserRole(BaseEntity):
    __tablename__ = "user_roles"

    user_id      = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    role_id      = Column(UUID(as_uuid=True), ForeignKey("roles.id", ondelete="CASCADE"), nullable=False)
    account_id   = Column(UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), nullable=True)   # NULL => global/workspace scope
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True) # NULL => global/account scope

    __table_args__ = (
        # Prevent assigning both scopes at once
        CheckConstraint("(account_id IS NULL) OR (workspace_id IS NULL)", name="ck_user_roles_single_scope"),

        Index("ix_user_roles_user_id", "user_id"),
        Index("ix_user_roles_role_id", "role_id"),
        Index("ix_user_roles_account_id", "account_id"),
        Index("ix_user_roles_workspace_id", "workspace_id"),

        # Partial uniques (mirror migration)
        Index(
            "uq_user_roles_global",
            "user_id", "role_id",
            unique=True,
            postgresql_where=text("account_id IS NULL AND workspace_id IS NULL"),
        ),
        Index(
            "uq_user_roles_account",
            "user_id", "role_id", "account_id",
            unique=True,
            postgresql_where=text("workspace_id IS NULL"),
        ),
        Index(
            "uq_user_roles_workspace",
            "user_id", "role_id", "workspace_id",
            unique=True,
            postgresql_where=text("account_id IS NULL"),
        ),
    )

    user      = relationship("User", back_populates="user_roles")
    role      = relationship("Role", back_populates="user_roles")
    account   = relationship("Account")
    workspace = relationship("Workspace")
