from sqlalchemy import Column, String, Boolean, ForeignKey, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from .base import BaseEntity
from .mixins import SoftDeleteMixin, TenantScopedMixin


class User(BaseEntity, SoftDeleteMixin, TenantScopedMixin):
    """Represents a user within an Account/Organization"""
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("account_id", "email", name="uq_user_account_email"),
    )

    # Basic Info
    email = Column(String(255), nullable=False, index=True)
    full_name = Column(String(255), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    is_verified = Column(Boolean, default=False, nullable=False)

    # Relationships
    roles = relationship("UserRole", back_populates="user", cascade="all, delete-orphan")
