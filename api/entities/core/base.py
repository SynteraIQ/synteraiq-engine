# from sqlalchemy.ext.declarative import declarative_base
import uuid
from datetime import datetime

from sqlalchemy import UUID, Column, DateTime, ForeignKey

from api.db.database import Base

# Base = declarative_base()


class BaseTenantScoped:
    """Base class for all tenant-scoped models"""

    __abstract__ = True

    account_id = Column(
        UUID(as_uuid=True), ForeignKey("accounts.id"), nullable=False, index=True
    )
    organization_id = Column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), nullable=True, index=True
    )


class MultiTenantBase(Base):
    """Base model with common multi-tenant fields"""

    __abstract__ = True

    # Multi-tenant isolation fields
    account_id = Column(
        UUID(as_uuid=True), ForeignKey("accounts.id"), nullable=False, index=True
    )

    # Metadata fields
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )
    created_by = Column(UUID(as_uuid=True), nullable=True)


class TenantScopedWithMetadata(Base, BaseTenantScoped):
    """Base class for tenant-scoped models with metadata"""

    __abstract__ = True

    # Metadata fields
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )
    created_by = Column(UUID(as_uuid=True), nullable=True)
