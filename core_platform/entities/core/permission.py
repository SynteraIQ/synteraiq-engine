from .base import BaseEntity
from .mixins import TenantScopedMixin
from sqlalchemy import Column, String

class Permission(BaseEntity, TenantScopedMixin):
    __tablename__ = "permissions"
    name = Column(String, nullable=False)
    description = Column(String)
