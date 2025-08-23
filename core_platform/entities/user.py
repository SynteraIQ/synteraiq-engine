from __future__ import annotations
from typing import Optional

from sqlalchemy import Column, String, Boolean, DateTime, Index, CheckConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship, validates
from sqlalchemy.sql import func

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins import SoftDeleteMixin
from core_platform.entities.audit_mixins import AuditMixin
from core_platform.entities.enums import UserStatus, validate_enum


def _norm_email(v: str) -> str:
    v = (v or "").strip().lower()
    if not v or "@" not in v:
        raise ValueError("invalid email")
    return v


class User(BaseEntity, SoftDeleteMixin, AuditMixin):
    """Global user identity. Membership tables link users to accounts/workspaces.
    Includes soft delete support for safe user deactivation and restoration.
    Full audit trail for security and compliance.
    
    Production Features:
    - Global unique email with case-insensitive index
    - Password hashing with bcrypt
    - Comprehensive audit trail for compliance
    - Soft delete for GDPR compliance
    - Status tracking with check constraints
    - Last login tracking for security
    """
    
    # Audit critical user fields
    __audit_fields__ = ['email', 'status', 'email_verified', 'first_name', 'last_name']
    __tablename__ = "users"
    __table_args__ = (
        # Unique constraints
        Index("ux_users_lower_email", func.lower(text("email")), unique=True),
        
        # Performance indexes
        Index("ix_users_status", "status"),
        Index("ix_users_email_verified", "email_verified"),
        Index("ix_users_created_at", "created_at"),
        Index("ix_users_last_login", "last_login_at"),
        
        # Partial indexes for common queries
        Index("ix_users_active", "status", "email_verified",
              postgresql_where=text("status = 'ACTIVE' AND email_verified = true")),
        Index("ix_users_unverified", "created_at",
              postgresql_where=text("email_verified = false")),
        
        # Check constraints
        CheckConstraint("status in ('ACTIVE','INACTIVE','SUSPENDED','DELETED')", name="ck_users_status_known"),
        CheckConstraint("length(email) >= 3", name="ck_users_email_min_length"),
        CheckConstraint("email LIKE '%@%'", name="ck_users_email_format"),
        
        # Table comment
        {'comment': 'Global user identities with authentication and profile data'},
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
    status = Column(String(20), default=UserStatus.ACTIVE.value, nullable=False, server_default=text("'ACTIVE'"))
    email_verified = Column(Boolean, default=False, nullable=False, server_default=text("false"))

    # Minimal tracking
    last_login_at = Column(DateTime(timezone=True), nullable=True)

    # Bag (avoid reserved name)
    meta_data = Column("metadata", JSONB, default=dict, nullable=False, server_default=text("'{}'::jsonb"))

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
