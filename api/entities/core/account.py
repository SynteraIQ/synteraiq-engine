import enum

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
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

from .base import BaseModel
from .enums import UserRole


class AccountStatus(enum.Enum):
    """Account status enumeration"""

    ACTIVE = "active"
    SUSPENDED = "suspended"
    PENDING = "pending"
    CANCELLED = "cancelled"


class Account(BaseModel):
    """Multi-tenant account model - represents the top-level organization

    PII-conscious design:
    - All contact information fields are optional
    - Uses slug/id as primary identifiers instead of email
    - Contact preferences allow flexible communication methods
    """

    __tablename__ = "accounts"


    # Basic Information
    name = Column(String(255), nullable=False, index=True)  # Display name
    slug = Column(String(100), unique=True, nullable=False, index=True)  # URL-friendly identifier
    description = Column(Text, nullable=True)

    # Contact Information (PII-conscious design - all fields optional)
    email = Column(String(255), nullable=True, index=True)  # Optional contact email
    phone = Column(String(50), nullable=True)  # Optional phone
    website = Column(String(255), nullable=True)  # Public website

    # Contact preferences
    contact_preference = Column(String(50), nullable=True)  # "email", "phone", "none"
    contact_verified = Column(Boolean, default=True, nullable=False)  # Whether contact info is verified

    # Account Settings
    status = Column(Enum(AccountStatus), default=AccountStatus.ACTIVE, nullable=False)

    # Subscription and Limits
    subscription_tier = Column(String(50), default="free", nullable=False)
    max_organizations = Column(Integer, default=1, nullable=False)
    max_users = Column(Integer, default=10, nullable=False)

    # Settings and Metadata
    settings = Column(JSON, default={}, nullable=False)  # Account preferences
    metadata = Column(JSON, default={}, nullable=False)  # Custom metadata

    # Relationships
    organizations = relationship(
        "Organization", back_populates="account", cascade="all, delete-orphan"
    )
    account_admins = relationship(
        "AccountAdmin", back_populates="account", cascade="all, delete-orphan"
    )


class AccountAdmin(BaseModel):
    """Account admin model - manages account-level administrators"""

    __tablename__ = "account_admins"
    __table_args__ = (
        UniqueConstraint("account_id", "user_id", name="uq_account_admin")
    )

    account_id = Column(UUID(as_uuid=True), ForeignKey("accounts.id"), nullable=False)
    user_id = Column(UUID(as_uuid=True), nullable=False)  # References users table

    # Relationships
    account = relationship("Account", back_populates="account_admins")
