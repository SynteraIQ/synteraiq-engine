from datetime import datetime
from typing import Optional, List
from sqlalchemy import (
    Column, Integer, String, Boolean, DateTime, Text, 
    ForeignKey, UniqueConstraint, Index, Enum, JSON
)
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.postgresql import UUID
import uuid
import enum

from .base import Base, MultiTenantBase
from .enums import UserRole
from schemas.account import AccountStatus, SignupRequestStatus


# Remove the local enum definitions since we're importing them
# class AccountStatus(enum.Enum):
#     """Account status enumeration"""
#     ACTIVE = "active"
#     SUSPENDED = "suspended"
#     PENDING = "pending"
#     CANCELLED = "cancelled"


# class SignupRequestStatus(enum.Enum):
#     """Signup request status enumeration"""
#     PENDING = "pending"
#     UNDER_REVIEW = "under_review"
#     APPROVED = "approved"
#     REJECTED = "rejected"
#     PROVISIONED = "provisioned"
#     CANCELLED = "cancelled"


from .enums import UserRole


class Account(Base):
    """Multi-tenant account model - represents the top-level organization"""
    __tablename__ = "accounts"
    __table_args__ = (
        Index('idx_accounts_status', 'status'),
        Index('idx_accounts_created_at', 'created_at'),
        {'extend_existing': True}
    )
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), nullable=False, index=True)
    slug = Column(String(100), unique=True, nullable=False, index=True)
    description = Column(Text, nullable=True)
    
    # Contact information
    email = Column(String(255), nullable=False, index=True)
    phone = Column(String(50), nullable=True)
    website = Column(String(255), nullable=True)
    
    # Address information
    address_line1 = Column(String(255), nullable=True)
    address_line2 = Column(String(255), nullable=True)
    city = Column(String(100), nullable=True)
    state = Column(String(100), nullable=True)
    postal_code = Column(String(20), nullable=True)
    country = Column(String(100), nullable=True)
    
    # Account settings
    status = Column(Enum(AccountStatus), default=AccountStatus.PENDING, nullable=False)
    max_organizations = Column(Integer, default=1, nullable=False)
    max_users_per_organization = Column(Integer, default=10, nullable=False)
    
    # Billing and subscription
    subscription_plan = Column(String(100), nullable=True)
    billing_email = Column(String(255), nullable=True)
    
    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    created_by = Column(UUID(as_uuid=True), nullable=True)
    
    # Relationships
    organizations = relationship("Organization", back_populates="account", cascade="all, delete-orphan")
    account_admins = relationship("AccountAdmin", back_populates="account", cascade="all, delete-orphan")
    
    # Indexes
    __table_args__ = (
        Index('idx_accounts_status', 'status'),
        Index('idx_accounts_created_at', 'created_at'),
    )


class AccountSignupRequest(Base):
    """Account signup request model - handles public signup requests"""
    __tablename__ = "account_signup_requests"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    
    # Request Details
    organization_name = Column(String(255), nullable=False, index=True)
    contact_name = Column(String(255), nullable=False)
    contact_email = Column(String(255), nullable=False, index=True)
    contact_phone = Column(String(50), nullable=True)
    
    # Business Information
    intended_use = Column(Text, nullable=True)
    industry = Column(String(100), nullable=True)
    company_size = Column(String(50), nullable=True)  # e.g., "1-10", "11-50", "51-200", "200+"
    
    # Request Status
    status = Column(Enum(SignupRequestStatus), default=SignupRequestStatus.PENDING, nullable=False)
    
    # Review Information
    reviewed_by = Column(UUID(as_uuid=True), nullable=True)  # Admin who reviewed
    reviewed_at = Column(DateTime, nullable=True)
    review_notes = Column(Text, nullable=True)
    rejection_reason = Column(Text, nullable=True)
    
    # Provisioning
    provisioned_account_id = Column(UUID(as_uuid=True), ForeignKey("accounts.id"), nullable=True)
    provisioned_at = Column(DateTime, nullable=True)
    
    # Timestamps
    submitted_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    expires_at = Column(DateTime, nullable=True)  # Auto-expire after certain time
    
    # Additional Data
    extra_metadata = Column(JSON, nullable=True)  # Additional request data
    
    # Relationships
    provisioned_account = relationship("Account")
    
    # Constraints
    __table_args__ = (
        Index('idx_account_signup_requests_status', 'status'),
        Index('idx_account_signup_requests_contact_email', 'contact_email'),
        Index('idx_account_signup_requests_organization_name', 'organization_name'),
        Index('idx_account_signup_requests_submitted_at', 'submitted_at'),
        Index('idx_account_signup_requests_reviewed_at', 'reviewed_at'),
    )


class AccountAdmin(MultiTenantBase):
    """Account admin model - manages account-level administrators"""
    __tablename__ = "account_admins"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), nullable=False)  # References users table
    
    # Admin permissions
    can_manage_organizations = Column(Boolean, default=True, nullable=False)
    can_manage_billing = Column(Boolean, default=True, nullable=False)
    can_view_analytics = Column(Boolean, default=True, nullable=False)
    
    # Relationships
    account = relationship("Account", back_populates="account_admins")
    
    # Constraints
    __table_args__ = (
        UniqueConstraint('account_id', 'user_id', name='uq_account_admin'),
        Index('idx_account_admins_account_id', 'account_id'),
        Index('idx_account_admins_user_id', 'user_id'),
    )


class AccountInvitation(MultiTenantBase):
    """Account invitation model - manages invitations to join accounts"""
    __tablename__ = "account_invitations"
    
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
    
    # Constraints
    __table_args__ = (
        Index('idx_account_invitations_account_id', 'account_id'),
        Index('idx_account_invitations_email', 'email'),
        Index('idx_account_invitations_expires_at', 'expires_at'),
    )
