"""
Example models showing how to use the base classes for multi-tenant models.

This file demonstrates the different base classes available:
- BaseTenantScoped: For models that need both account_id and organization_id
- TenantScopedWithMetadata: For models that need tenant scoping + metadata
- MultiTenantBase: For models that only need account_id + metadata
"""

from datetime import datetime
from sqlalchemy import Column, String, Text, Integer, Boolean
from sqlalchemy.dialects.postgresql import UUID
import uuid

from .base import Base, BaseTenantScoped, TenantScopedWithMetadata, MultiTenantBase


# Example 1: Simple tenant-scoped model (no metadata needed)
class Project(BaseTenantScoped):
    """Project model - scoped to both account and organization"""
    __tablename__ = "projects"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    status = Column(String(50), default="active", nullable=False)


# Example 2: Tenant-scoped model with metadata
class Document(TenantScopedWithMetadata):
    """Document model - scoped to both account and organization with metadata"""
    __tablename__ = "documents"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title = Column(String(255), nullable=False)
    content = Column(Text, nullable=True)
    file_path = Column(String(500), nullable=True)
    file_size = Column(Integer, nullable=True)
    is_public = Column(Boolean, default=False, nullable=False)


# Example 3: Account-level model (no organization_id needed)
class AccountSetting(MultiTenantBase):
    """Account setting model - scoped to account only"""
    __tablename__ = "account_settings"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    setting_key = Column(String(100), nullable=False)
    setting_value = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)


# Example 4: Organization-level model with custom fields
class Department(TenantScopedWithMetadata):
    """Department model - scoped to both account and organization"""
    __tablename__ = "departments"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), nullable=False)
    code = Column(String(50), nullable=True)
    manager_id = Column(UUID(as_uuid=True), nullable=True)  # References users table
    budget = Column(Integer, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)


# Example 5: Cross-organization model (same account, different organizations)
class SharedResource(BaseTenantScoped):
    """Shared resource model - accessible across organizations within account"""
    __tablename__ = "shared_resources"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), nullable=False)
    resource_type = Column(String(100), nullable=False)
    resource_url = Column(String(500), nullable=True)
    is_public = Column(Boolean, default=False, nullable=False)
    access_level = Column(String(50), default="read", nullable=False)  # read, write, admin 