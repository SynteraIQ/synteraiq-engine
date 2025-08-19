from sqlalchemy import Column, String, Boolean, DateTime, JSON, Index, Integer
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship, validates

from core_platform.entities.core.base import BaseEntity
from core_platform.entities.core.mixins import StandardEntityMixin
from core_platform.entities.enums import UserStatus, validate_enum


class User(BaseEntity, StandardEntityMixin):
    """Account-scoped user entity - belongs to one account, can have roles in multiple workspaces"""
    __tablename__ = "users"
    __table_args__ = (
        Index('ix_users_status', 'status'),
        Index('ix_users_account_email', 'account_id', 'email', unique=True),
        Index('ix_users_account_username', 'account_id', 'username', unique=True),
    )
    
    # Authentication (unique within account, not globally)
    email = Column(String(255), nullable=False, index=True)
    username = Column(String(100), nullable=True)
    password_hash = Column(String(255), nullable=True)  # Null for SSO users
    
    # Profile
    first_name = Column(String(100), nullable=False)
    last_name = Column(String(100), nullable=False)
    display_name = Column(String(255), nullable=True)
    avatar_url = Column(String(500), nullable=True)
    
    # Status
    status = Column(String(20), default=UserStatus.ACTIVE.value, nullable=False)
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
    account = relationship("Account", back_populates="users")
    user_roles = relationship("UserRole", back_populates="user", cascade="all, delete-orphan", foreign_keys="UserRole.user_id")
    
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
    
    @validates('status')
    def validate_status(self, key, value):
        """Validate status field"""
        return validate_enum(UserStatus, value)
    
    def set_password(self, password: str) -> None:
        """Set user password with proper hashing"""
        from core_platform.auth.password import hash_password
        self.password_hash = hash_password(password)
    
    def check_password(self, password: str) -> bool:
        """Check if provided password matches the user's password"""
        from core_platform.auth.password import verify_password
        if not self.password_hash:
            return False
        return verify_password(password, self.password_hash)