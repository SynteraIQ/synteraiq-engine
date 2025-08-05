from .base import BaseEntity
from .mixins import TenantScopedMixin
from sqlalchemy import Column, String

class Role(BaseEntity, TenantScopedMixin):
    __tablename__ = "roles"
    name = Column(String, nullable=False)
    description = Column(String)
