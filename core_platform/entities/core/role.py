from sqlalchemy import Column, String, ForeignKey, Boolean, Integer, JSON
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.postgresql import UUID

from .base import BaseEntity
from .mixins import AuditMixin


class Role(BaseEntity, AuditMixin):
    __tablename__ = "roles"
    
    name = Column(String, nullable=False)
    display_name = Column(String, nullable=True)
    description = Column(String)
    
    # System roles have null account_id, account-specific roles have account_id
    account_id = Column(
        UUID(as_uuid=True), ForeignKey("accounts.id"), nullable=True, index=True
    )
    
    # Permissions and hierarchy
    permissions = Column(JSON, default=list, nullable=False)
    parent_role_id = Column(UUID(as_uuid=True), ForeignKey("roles.id"), nullable=True)
    approval_level = Column(Integer, nullable=True)  # Level in approval hierarchy
    
    # Status flags
    is_system = Column(Boolean, default=False, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    
    # Relationships
    account = relationship("Account", back_populates="roles")
    user_roles = relationship("UserRole", back_populates="role")
    parent_role = relationship("Role", remote_side="Role.id", backref="child_roles")