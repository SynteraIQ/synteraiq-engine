from __future__ import annotations
from typing import Optional

from sqlalchemy import Column, String, Boolean, DateTime, JSON, Index, CheckConstraint, text
from sqlalchemy.orm import relationship, validates
from sqlalchemy.sql import func

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins import SoftDeleteMixin
from core_platform.entities.enums import UserStatus, validate_enum


def _norm_email(v: str) -> str:
    v = (v or "").strip().lower()
    if not v or "@" not in v:
        raise ValueError("invalid email")
    return v


class User(BaseEntity, SoftDeleteMixin):
    """Global user identity. Membership tables link users to accounts/workspaces.
    Includes soft delete support for safe user deactivation and restoration."""
    __tablename__ = "users"
    __table_args__ = (
        Index("ix_users_status", "status"),
        Index("ux_users_lower_email", func.lower(text("email")), unique=True),  # global, case-insensitive
        CheckConstraint("status in ('ACTIVE','INACTIVE','SUSPENDED','DELETED')", name="ck_users_status_known"),
    )

    # Auth (global)
    email = Column(String(255), nullable=False)          # normalized to lowercase
    password_hash = Column(String(255), nullable=True)   # null for SSO-only users

    # Profile (global)
    first_name = Column(String(100), nullable=False)
    last_name  = Column(String(100), nullable=False)
    display_name = Column(String(255), nullable=True)
    avatar_url = Column(String(500), nullable=True)

    # Status
    status = Column(String(20), default=UserStatus.ACTIVE.value, nullable=False)
    email_verified = Column(Boolean, default=False, nullable=False)

    # Minimal tracking
    last_login_at = Column(DateTime(timezone=True), nullable=True)

    # Bag (avoid reserved name)
    meta_data = Column("metadata", JSON, default=dict, nullable=False)

    # Relationships (scoped via association tables)
    account_memberships   = relationship("AccountMembership", back_populates="user", cascade="all, delete-orphan")
    workspace_memberships = relationship("WorkspaceMembership", back_populates="user", cascade="all, delete-orphan")
    user_roles            = relationship("UserRole", back_populates="user", cascade="all, delete-orphan", foreign_keys="UserRole.user_id")

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    @validates("status")
    def _v_status(self, _, value: str) -> str:
        return validate_enum(UserStatus, value)

    @validates("email")
    def _v_email(self, _, value: str) -> str:
        return _norm_email(value)

    def set_password(self, password: str) -> None:
        from core_platform.auth.password import hash_password
        self.password_hash = hash_password(password)

    def check_password(self, password: str) -> bool:
        from core_platform.auth.password import verify_password
        return bool(self.password_hash) and verify_password(password, self.password_hash)
