import uuid
from datetime import datetime
from typing import Union
from sqlalchemy import MetaData, DateTime, text, Column
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, declared_attr, Mapped, mapped_column

# Stable names for constraints/indexes
NAMING_CONVENTION = {
    "ix":  "ix_%(table_name)s_%(column_0_N_name)s",
    "uq":  "uq_%(table_name)s_%(column_0_N_name)s",
    "ck":  "ck_%(table_name)s_%(constraint_name)s",
    "fk":  "fk_%(table_name)s_%(referred_table_name)s",
    "pk":  "pk_%(table_name)s",
}

class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class MinimalEntity(Base):
    """Base class with minimal fields: id and timestamps."""
    __abstract__ = True

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), 
        server_default=text("now()"), 
        onupdate=datetime.utcnow,
        nullable=False
    )

    @declared_attr.directive
    def __tablename__(cls) -> str:  # noqa: N805
        """Generate table name from class name (pluralized lowercase)."""
        return cls.__name__.lower() + "s"


class BaseEntity(MinimalEntity):
    """Extended base with audit fields (created_by, updated_by)."""
    __abstract__ = True

    # Soft audit columns (no FK to users to avoid cycles)
    created_by: Mapped[Union[uuid.UUID, None]] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,  # NULL for system-created
        index=True,
        comment="User ID who created this record (no FK constraint)",
    )
    updated_by: Mapped[Union[uuid.UUID, None]] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
        index=True,
        comment="User ID who last updated this record (no FK constraint)",
    )