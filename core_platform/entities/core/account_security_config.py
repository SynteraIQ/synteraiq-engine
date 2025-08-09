from sqlalchemy import Column, Boolean, String, Integer, JSON, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from .base import BaseEntity

class AccountSecurityConfig(BaseEntity):
    """Security settings for an account"""
    __tablename__ = "account_security_configs"

    account_id = Column(UUID(as_uuid=True), ForeignKey("accounts.id"), unique=True, nullable=False)
    sso_enabled = Column(Boolean, default=False, nullable=False)
    sso_provider = Column(String(50), nullable=True)
    mfa_required = Column(Boolean, default=True, nullable=False)
    ip_whitelist = Column(JSON, default=list, nullable=False)
    session_timeout_minutes = Column(Integer, default=30, nullable=False)
    
    # Change tracking (lightweight audit)
    change_history = Column(JSON, default=list, nullable=False)
    # Example: [{"changed_at": "2024-01-15", "changed_by": "user-id", "changes": {"mfa_required": [false, true]}}]
    last_modified_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)

    account = relationship("Account", back_populates="security_config")
