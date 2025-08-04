import enum
import uuid
from datetime import datetime
from typing import List, Optional

from sqlalchemy import (
    JSON,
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

from .base import Base, MultiTenantBase
from .enums import UserRole


class AccountStatus(enum.Enum):
    """Account status enumeration"""

    ACTIVE = "active"
    SUSPENDED = "suspended"
    PENDING = "pending"
    CANCELLED = "cancelled"


class Account(Base):
    """Multi-tenant account model - represents the top-level organization"""

    __tablename__ = "accounts"
    __table_args__ = (
        Index("idx_accounts_status", "status"),
        Index("idx_accounts_created_at", "created_at"),
        {"extend_existing": True},
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), nullable=False, index=True)
    slug = Column(String(100), unique=True, nullable=False, index=True)
    description = Column(Text, nullable=True)  # Contact information
    email = Column(String(255), nullable=False, index=True)
    phone = Column(String(50), nullable=True)
    website = Column(String(255), nullable=True)  # Account settings
    status = Column(Enum(AccountStatus), default=AccountStatus.ACTIVE, nullable=False)
    max_organizations = Column(Integer, default=1, nullable=False)
    max_users_per_organization = Column(Integer, default=10, nullable=False)  # Metadata
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )
    created_by = Column(UUID(as_uuid=True), nullable=True)  # Relationships
    organizations = relationship(
        "Organization", back_populates="account", cascade="all, delete-orphan"
    )
    account_admins = relationship(
        "AccountAdmin", back_populates="account", cascade="all, delete-orphan"
    )


class AccountAdmin(MultiTenantBase):
    """Account admin model - manages account-level administrators"""

    __tablename__ = "account_admins"
    __table_args__ = (
        UniqueConstraint("account_id", "user_id", name="uq_account_admin"),
        Index("idx_account_admins_account_id", "account_id"),
        Index("idx_account_admins_user_id", "user_id"),
        {"extend_existing": True},
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(
        UUID(as_uuid=True), nullable=False
    )  # References users table  # Admin permissions
    can_manage_organizations = Column(Boolean, default=True, nullable=False)
    can_manage_billing = Column(Boolean, default=True, nullable=False)
    can_view_analytics = Column(Boolean, default=True, nullable=False)  # Relationships
    account = relationship("Account", back_populates="account_admins")
