import enum

from sqlalchemy import (
    Column,
    Enum,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from .base import BaseTenantScoped


class OrganizationStatus(enum.Enum):
    """Organization status enumeration"""

    ACTIVE = "active"
    SUSPENDED = "suspended"
    PENDING = "pending"
    CANCELLED = "cancelled"


class Organization(BaseTenantScoped):
    """Organization model - represents a sub-organization within an account"""

    __tablename__ = "organizations"
    __table_args__ = (
        UniqueConstraint("account_id", "slug", name="uq_organization_account_slug"),
        {"extend_existing": True},
    )

    # Basic Information
    name = Column(String(255), nullable=False, index=True)
    slug = Column(String(100), nullable=False)  # Unique per account via constraint
    description = Column(Text, nullable=True)

    # Organization Settings
    status = Column(
        Enum(OrganizationStatus), default=OrganizationStatus.ACTIVE, nullable=False
    )
    max_users = Column(Integer, default=10, nullable=False)

    # Relationships
    account = relationship("Account", back_populates="organizations")