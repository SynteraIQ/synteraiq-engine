"""SQLAlchemy models and engine setup for MCP Gateway."""

from __future__ import annotations

import uuid
from typing import Optional

from sqlalchemy import (
    Column,
    String,
    Boolean,
    Integer,
    Text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from sqlalchemy import create_engine

from ai_platform.tools.mcp_gateway.config import get_settings

Base = declarative_base()


def _make_engine():
    settings = get_settings()
    # Assumes PostgreSQL URL; adjust if you point to another database.
    return create_engine(settings.database_url, future=True)


engine = _make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


class Assistant(Base):
    """
    Assistant/Connector configuration.

    Fields mirror the project context for early development; extend as needed.
    """

    __tablename__ = "assistants"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String, nullable=False, index=True)
    name = Column(String, nullable=False)
    slug = Column(String, nullable=False, index=True)
    type = Column(String, nullable=False)  # "assistant" or "connector"
    endpoint_url = Column(String, nullable=False)
    http_method = Column(String, nullable=False, default="POST")
    auth_type = Column(String, nullable=False, default="none")  # api_key | bearer | none
    auth_key = Column(String, nullable=True)
    auth_header_name = Column(String, nullable=True)
    payload_template = Column(Text, nullable=True)  # JSON string template
    response_path = Column(String, nullable=True)  # e.g., data.result
    timeout_seconds = Column(Integer, nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)

    def __repr__(self) -> str:  # pragma: no cover - debugging helper
        return f"<Assistant slug={self.slug} tenant={self.tenant_id} type={self.type}>"
