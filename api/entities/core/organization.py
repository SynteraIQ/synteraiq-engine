from datetime import datetime
from typing import Optional, List
from sqlalchemy import (
    Column, Integer, String, Boolean, DateTime, Text, 
    ForeignKey, UniqueConstraint, Index, Enum
)
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.postgresql import UUID
import uuid
import enum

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
    description = Column(Text, nullable=True)
    
    # Contact information
    email = Column(String(255), nullable=True, index=True)
    phone = Column(String(50), nullable=True)
    website = Column(String(255), nullable=True)
    
    # Address information
    address_line1 = Column(String(255), nullable=True)
    address_line2 = Column(String(255), nullable=True)
    city = Column(String(100), nullable=True)
    state = Column(String(100), nullable=True)
    postal_code = Column(String(20), nullable=True)
    country = Column(String(100), nullable=True)
    
    # Organization settings
    status = Column(Enum(OrganizationStatus), default=OrganizationStatus.PENDING, nullable=False)
    max_users = Column(Integer, default=10, nullable=False)
    
    # Customization
    logo_url = Column(String(500), nullable=True)
    primary_color = Column(String(7), nullable=True)  # Hex color code
    custom_domain = Column(String(255), nullable=True, unique=True)
    
    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    created_by = Column(UUID(as_uuid=True), nullable=True)
    
    # Relationships
    account = relationship("Account", back_populates="organizations")
    # users = relationship("User", back_populates="organization", cascade="all, delete-orphan")
    # organization_admins = relationship("OrganizationAdmin", back_populates="organization", cascade="all, delete-orphan")
    
    # Constraints
    __table_args__ = (
        UniqueConstraint('account_id', 'slug', name='uq_organization_account_slug'),
        Index('idx_organizations_account_id', 'account_id'),
        Index('idx_organizations_status', 'status'),
        Index('idx_organizations_created_at', 'created_at'),
        {'extend_existing': True}
    )





class OrganizationAdmin(TenantScopedWithMetadata):
    """Organization admin model - manages organization-level administrators"""
    __tablename__ = "organization_admins"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), nullable=False)  # References users table
    
    # Admin permissions
    can_manage_users = Column(Boolean, default=True, nullable=False)
    can_manage_settings = Column(Boolean, default=True, nullable=False)
    can_view_analytics = Column(Boolean, default=True, nullable=False)
    
    # Relationships
    account = relationship("Account", foreign_keys='[OrganizationAdmin.account_id]')
    organization = relationship("Organization", foreign_keys='[OrganizationAdmin.organization_id]')
    
    # Constraints
    __table_args__ = (
        UniqueConstraint('account_id', 'organization_id', 'user_id', name='uq_organization_admin_account_org'),
        Index('idx_organization_admins_account_id', 'account_id'),
        Index('idx_organization_admins_organization_id', 'organization_id'),
        Index('idx_organization_admins_user_id', 'user_id'),
        {'extend_existing': True}
    )


class OrganizationInvitation(TenantScopedWithMetadata):
    """Organization invitation model - manages invitations to join organizations"""
    __tablename__ = "organization_invitations"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    
    # Invitation details
    email = Column(String(255), nullable=False, index=True)
    role = Column(Enum(UserRole), nullable=False)
    message = Column(Text, nullable=True)
    
    # Status
    is_accepted = Column(Boolean, default=False, nullable=False)
    accepted_at = Column(DateTime, nullable=True)
    accepted_by = Column(UUID(as_uuid=True), nullable=True)
    
    # Expiration
    expires_at = Column(DateTime, nullable=False)
    
    # Relationships
    account = relationship("Account", foreign_keys='[OrganizationInvitation.account_id]')
    organization = relationship("Organization", foreign_keys='[OrganizationInvitation.organization_id]')
    
    # Constraints
    __table_args__ = (
        Index('idx_organization_invitations_account_id', 'account_id'),
        Index('idx_organization_invitations_organization_id', 'organization_id'),
        Index('idx_organization_invitations_email', 'email'),
        Index('idx_organization_invitations_expires_at', 'expires_at'),
        {'extend_existing': True}
    )
 