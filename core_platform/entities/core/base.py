import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.declarative import declarative_base

# Create the declarative base
Base = declarative_base()


class MinimalEntity(Base):
    """
    Minimal base entity with only ID and timestamps.
    Use this for entities that don't need audit trail.
    """
    __abstract__ = True

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    created_at = Column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class BaseEntity(Base):
    """
    Standard base entity with audit trail.
    Includes: id, created_at, updated_at, created_by, updated_by
    
    This should be the default base for most entities.
    """
    __abstract__ = True

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    
    # Timestamps
    created_at = Column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    
    # Audit trail (no FK constraints to avoid circular dependencies)
    created_by = Column(
        UUID(as_uuid=True), 
        nullable=True,  # Nullable for system-created entities
        index=True,
        comment="User ID who created this record (no FK constraint)"
    )
    updated_by = Column(
        UUID(as_uuid=True), 
        nullable=True,
        index=True,
        comment="User ID who updated this record (no FK constraint)"
    )
