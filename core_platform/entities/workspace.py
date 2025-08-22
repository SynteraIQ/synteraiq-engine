from __future__ import annotations
from sqlalchemy import Column, String, Boolean, ForeignKey, Index, UniqueConstraint, text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from sqlalchemy.dialects.postgresql import UUID
from .base import BaseEntity
from .mixins import SoftDeleteMixin

class Workspace(BaseEntity, SoftDeleteMixin):
    """Workspace within an account. Includes soft delete support for safe removal."""
    __tablename__ = "workspaces"

    account_id  = Column(UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False)
    name        = Column(String(255), nullable=False)
    slug        = Column(String(100), nullable=False)
    description = Column(String(500))
    is_default  = Column(Boolean, nullable=False, server_default=text("false"))

    __table_args__ = (
        UniqueConstraint("account_id", "slug", name="uq_workspaces_account_slug"),
        Index("ix_workspaces_account_id", "account_id"),
        Index("ix_workspaces_name", "name"),
        # Case-insensitive per-account slug uniqueness (mirrors migration)
        Index("ux_workspaces_account_lower_slug", "account_id", func.lower(slug), unique=True),
    )

    # Relationships
    account     = relationship("Account", back_populates="workspaces")
    memberships = relationship("WorkspaceMembership", back_populates="workspace", cascade="all, delete-orphan")
    user_roles  = relationship("UserRole", back_populates="workspace", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Workspace id={self.id} account_id={self.account_id} slug={self.slug}>"
