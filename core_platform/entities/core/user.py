import enum
from sqlalchemy import Column, String, Boolean, DateTime, JSON, Index, Integer
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from core_platform.entities.core.base import BaseEntity
from core_platform.entities.core.mixins import SoftDeleteMixin


class UserStatus(str, enum.Enum):
    """User account status"""
    ACTIVE = "active"
    INACTIVE = "inactive"
    SUSPENDED = "suspended"
    PENDING = "pending"


class User(BaseEntity, SoftDeleteMixin):
    """Global user entity - can belong to multiple accounts/workspaces via roles"""
    __tablename__ = "users"
    __table_args__ = (
        Index('ix_users_status', 'status'),
    )
    
    # Authentication
    email = Column(String(255), unique=True, nullable=False, index=True)
    username = Column(String(100), unique=True, nullable=True)
    password_hash = Column(String(255), nullable=True)  # Null for SSO users
    
    # Profile
    first_name = Column(String(100), nullable=False)
    last_name = Column(String(100), nullable=False)
    display_name = Column(String(255), nullable=True)
    avatar_url = Column(String(500), nullable=True)
    
    # Status
    status = Column(String(20), default=UserStatus.ACTIVE, nullable=False)
    email_verified = Column(Boolean, default=False, nullable=False)
    
    # Authentication tracking
    last_login_at = Column(DateTime(timezone=True), nullable=True)
    last_login_ip = Column(String(45), nullable=True)
    failed_login_attempts = Column(Integer, default=0, nullable=False)
    locked_until = Column(DateTime(timezone=True), nullable=True)
    
    # Preferences
    preferences = Column(JSON, default=dict, nullable=False)
    notification_settings = Column(JSON, default=dict, nullable=False)
    
    # SSO
    sso_provider = Column(String(50), nullable=True)  # google, okta, azure-ad
    sso_id = Column(String(255), nullable=True)
    
    # Metadata
    meta_data = Column("metadata", JSON, default=dict, nullable=False)
    
    # Relationships
    user_roles = relationship("UserRole", back_populates="user", cascade="all, delete-orphan", foreign_keys="UserRole.user_id")
    
    # CapEx Proposal relationships
    submitted_proposals = relationship(
        "CapExProposal",
        back_populates="submitter",
        foreign_keys="CapExProposal.submitted_by"
    )
    approved_proposals = relationship(
        "CapExProposal",
        back_populates="approver",
        foreign_keys="CapExProposal.approved_by"
    )
    uploaded_attachments = relationship(
        "CapExProposalAttachment",
        back_populates="uploader",
        foreign_keys="CapExProposalAttachment.uploaded_by"
    )
    
    @property
    def full_name(self):
        """Get user's full name"""
        return f"{self.first_name} {self.last_name}"
    
    def has_role_in_account(self, account_id: str, role_slug: str) -> bool:
        """Check if user has specific role in an account"""
        # This would be implemented with a query
        pass
    
    def get_permissions_for_workspace(self, workspace_id: str) -> list:
        """Get all permissions for a user in a workspace"""
        # This would aggregate permissions from all roles
        pass