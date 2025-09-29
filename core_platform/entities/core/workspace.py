from __future__ import annotations
from sqlalchemy import Column, String, Boolean, ForeignKey, Index, UniqueConstraint, CheckConstraint, text, JSON
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from sqlalchemy.dialects.postgresql import UUID
from ..base import BaseEntity
from ..mixins import SoftDeleteMixin, AuditMixin
from typing import Any

class Workspace(BaseEntity, SoftDeleteMixin, AuditMixin):
    """Workspace within an account. Includes soft delete support for safe removal.
    Full audit trail for workspace changes.

    Production Features:
    - Account-scoped unique slug with case-insensitive index
    - Default workspace support per account
    - Cascade delete from parent account
    - Soft delete for safe removal
    - Full audit trail for compliance
    """

    # Audit workspace modifications
    __audit_fields__ = ['name', 'slug', 'is_default', 'description', 'settings', 'type']
    __tablename__ = "workspaces"

    account_id  = Column(UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False)
    name        = Column(String(255), nullable=False)
    slug        = Column(String(100), nullable=False)
    description = Column(String(500))
    is_default  = Column(Boolean, nullable=False, server_default=text("false"))

    # Optional semantic type: 'personal' | 'location' | 'business_unit' | 'department' | 'project' | 'other'
    type        = Column(String(50), nullable=True)

    # Workspace settings - stores all configuration including IQ modules
    # Settings structure: {"iq_modules": ["knowledge_iq", "capex_iq", ...], "theme": "dark", ...}
    settings = Column(JSON, nullable=False, server_default=text("'{}'::jsonb"), comment="Workspace settings and preferences")

    __table_args__ = (
        # Unique constraints
        UniqueConstraint("account_id", "slug", name="uq_workspaces_account_slug"),
        Index("ux_workspaces_account_lower_slug", "account_id", func.lower(slug), unique=True),

        # Performance indexes
        Index("ix_workspaces_account_id", "account_id"),
        Index("ix_workspaces_name", "name"),
        Index("ix_workspaces_created_at", "created_at"),

        # Regular indexes
        Index("ix_workspaces_default", "account_id", "is_default"),
        Index("ix_workspaces_active", "account_id", "deleted_at"),

        # Check constraints
        CheckConstraint("length(slug) >= 2", name="ck_workspaces_slug_min_length"),
        CheckConstraint("length(name) >= 2", name="ck_workspaces_name_min_length"),

        # Table comment
        {'comment': 'Workspaces for organizing resources within accounts'},
    )

    # Relationships
    account     = relationship("Account", back_populates="workspaces")
    memberships = relationship("WorkspaceMembership", back_populates="workspace", cascade="all, delete-orphan")
    user_roles  = relationship("UserRole", back_populates="workspace", cascade="all, delete-orphan")
    roles       = relationship("Role", back_populates="workspace", cascade="all, delete-orphan")


    def __repr__(self) -> Any:
        return f"<Workspace id={self.id} account_id={self.account_id} slug={self.slug}>"
