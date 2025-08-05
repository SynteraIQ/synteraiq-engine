import uuid
from datetime import datetime, timezone

from sqlalchemy import UUID, Column, DateTime, ForeignKey
from sqlalchemy.ext.declarative import declarative_base

# Create the Base here, not import from database
Base = declarative_base()


class BaseModel(Base):
    """Base model with common fields for all entities"""

    __abstract__ = True

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    created_at = Column(
        DateTime, default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class BaseTenantScoped(BaseModel):
    """Mixin class for all tenant-scoped models"""

    account_id = Column(
        UUID(as_uuid=True), ForeignKey("accounts.id"), nullable=False, index=True
    )
    organization_id = Column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), nullable=True, index=True
    )

