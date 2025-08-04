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


class OrganizationStatus(enum.Enum):
    """Organization status enumeration"""

    ACTIVE = "active"
    SUSPENDED = "suspended"
    PENDING = "pending"
    CANCELLED = "cancelled"


class Organization(Base):
    """Organization model - represents a sub-organization within an account"""

    __tablename__ = "organizations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    account_id = Column(UUID(as_uuid=True), ForeignKey("accounts.id"), nullable=False)
    name = Column(String(255), nullable=False, index=True)
    slug = Column(String(100), nullable=False, index=True)
    description = Column(Text, nullable=True)  # Organization settings
    status = Column(
        Enum(OrganizationStatus), default=OrganizationStatus.ACTIVE, nullable=False
    )
    max_users = Column(Integer, default=10, nullable=False)  # Metadata
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )
    created_by = Column(UUID(as_uuid=True), nullable=True)  # Relationships
    account = relationship("Account", back_populates="organizations")  # Constraints
    __table_args__ = (
        UniqueConstraint("account_id", "slug", name="uq_organization_account_slug"),
        Index("idx_organizations_account_id", "account_id"),
        Index("idx_organizations_status", "status"),
        Index("idx_organizations_created_at", "created_at"),
        {"extend_existing": True},
    )
