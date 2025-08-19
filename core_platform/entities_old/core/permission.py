from .base import BaseEntity
from sqlalchemy import Column, String, Boolean

class Permission(BaseEntity):
    __tablename__ = "permissions"
    
    name = Column(String(100), nullable=False)
    resource = Column(String(50), nullable=False)
    action = Column(String(50), nullable=False)
    scope = Column(String(20), nullable=False, default='ACCOUNT')
    description = Column(String(255), nullable=True)
    is_system = Column(Boolean, nullable=False, default=False)
    is_active = Column(Boolean, nullable=False, default=True)
