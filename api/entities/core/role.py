from sqlalchemy import Column, String, Text, Boolean, ForeignKey, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from .base import BaseEntity
from .mixins import TenantScopedMixin


class Role(BaseEntity, TenantScopedMixin):
    """Defines a role within an Account/Organization"""
    __tablename__ = "roles"
    __table_args__ = (
        UniqueConstraint("account_id", "name", name="uq_role_account_name"),
    )

    name = Column(String(100), nullable=False)  # e.g., AccountAdmin, OrgManager
    description = Column(Text, nullable=True)
    is_system = Column(Boolean, default=False, nullable=False)  # System roles vs custom

    # Relationships
    permissions = relationship("RolePermission", back_populates="role", cascade="all, delete-orphan")
    users = relationship("UserRole", back_populates="role")
