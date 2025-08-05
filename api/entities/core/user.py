import enum
import uuid
from datetime import datetime
from typing import List, Optional

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from .base import Base, TenantScopedWithMetadata
from .enums import UserRole


class User(TenantScopedWithMetadata):
    """User model - represents individual users within organizations"""

    __tablename__ = "users"

    id = Column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )  # Personal information
    first_name = Column(String(100), nullable=False)
    last_name = Column(String(100), nullable=False)
    email = Column(String(255), nullable=False, index=True)
    phone = Column(String(50), nullable=True)  # Authentication
    password_hash = Column(String(255), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    is_verified = Column(Boolean, default=False, nullable=False)  # Profile
    avatar_url = Column(String(500), nullable=True)
    job_title = Column(String(100), nullable=True)
    department = Column(String(100), nullable=True)  # Preferences
    timezone = Column(String(50), default="UTC", nullable=False)
    language = Column(String(10), default="en", nullable=False)  # Security
    last_login_at = Column(DateTime, nullable=True)
    password_changed_at = Column(DateTime, nullable=True)
    failed_login_attempts = Column(Integer, default=0, nullable=False)
    locked_until = Column(DateTime, nullable=True)  # Metadata
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )
    created_by = Column(UUID(as_uuid=True), nullable=True)  # Relationships
    account = relationship(
        "Account", foreign_keys="[User.account_id]"
    )  # organization = relationship("Organization", back_populates="users")
    user_roles = relationship(
        "UserRoleAssignment", back_populates="user", cascade="all, delete-orphan"
    )  # Constraints
    __table_args__ = (
        UniqueConstraint(
            "account_id", "organization_id", "email", name="uq_user_account_org_email"
        ),
        Index("idx_users_account_id", "account_id"),
        Index("idx_users_organization_id", "organization_id"),
        Index("idx_users_email", "email"),
        Index("idx_users_is_active", "is_active"),
        Index("idx_users_created_at", "created_at"),
        {"extend_existing": True},
    )


class UserRoleAssignment(TenantScopedWithMetadata):
    """User role assignment model - manages user permissions within organizations"""

    __tablename__ = "user_role_assignments"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    role = Column(
        Enum(UserRole), nullable=False
    )  # Scope - can be organization-wide or specific to certain resources
    scope = Column(
        String(100), nullable=True
    )  # e.g., "project:123", "department:engineering"  # Relationships
    account = relationship("Account", foreign_keys="[UserRoleAssignment.account_id]")
    organization = relationship(
        "Organization", foreign_keys="[UserRoleAssignment.organization_id]"
    )
    user = relationship("User", back_populates="user_roles")  # Constraints
    __table_args__ = (
        UniqueConstraint(
            "account_id",
            "organization_id",
            "user_id",
            "role",
            "scope",
            name="uq_user_role_account_org_scope",
        ),
        Index("idx_user_role_assignments_account_id", "account_id"),
        Index("idx_user_role_assignments_organization_id", "organization_id"),
        Index("idx_user_role_assignments_user_id", "user_id"),
        Index("idx_user_role_assignments_role", "role"),
        {"extend_existing": True},
    )
