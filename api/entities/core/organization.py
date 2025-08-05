from sqlalchemy import (
    Column,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from .base import BaseEntity
from .mixins import SoftDeleteMixin, TenantScopedMixin


class Organization(BaseEntity, SoftDeleteMixin, TenantScopedMixin):
    """Represents an organization/unit within an Account"""
    __tablename__ = "organizations"
    __table_args__ = (
        UniqueConstraint("account_id", "slug", name="uq_organization_account_slug"),
    )

    # Basic Info
    name = Column(String(255), nullable=False, index=True)
    slug = Column(String(100), nullable=False, index=True)  # URL-friendly identifier within the account
    description = Column(Text, nullable=True)

    # Relationships
    account = relationship("Account", back_populates="organizations")
    organization_admins = relationship(
        "OrganizationAdmin",
        back_populates="organization",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    # Future relationships (departments, projects, etc.)
    # departments = relationship("Department", back_populates="organization")


class OrganizationAdmin(BaseEntity):
    """Organization-level administrator mapping"""
    __tablename__ = "organization_admins"
    __table_args__ = (
        UniqueConstraint("organization_id", "user_id", name="uq_organization_admin"),
    )

    organization_id = Column(UUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False)
    user_id = Column(UUID(as_uuid=True), nullable=False)  # References users table

    # Relationships
    organization = relationship("Organization", back_populates="organization_admins")
