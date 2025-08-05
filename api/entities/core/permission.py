from sqlalchemy import Column, String, Text, UniqueConstraint
from .base import BaseEntity


class Permission(BaseEntity):
    """Defines a permission that can be attached to roles"""
    __tablename__ = "permissions"
    __table_args__ = (
        UniqueConstraint("name", name="uq_permission_name"),
    )

    name = Column(String(100), nullable=False, unique=True)  # e.g., approve_project, view_budget
    description = Column(Text, nullable=True)
