from sqlalchemy import Column, String, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.postgresql import UUID

from .base import BaseEntity


class Role(BaseEntity):
    __tablename__ = "roles"
    
    name = Column(String, nullable=False)
    description = Column(String)
    
    # System roles have null account_id, account-specific roles have account_id
    account_id = Column(
        UUID(as_uuid=True), ForeignKey("accounts.id"), nullable=True, index=True
    )
    
    # Relationships
    account = relationship("Account", back_populates="roles")
    user_roles = relationship("UserRole", back_populates="role")