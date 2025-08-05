import enum
import uuid
from datetime import datetime
from typing import List, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from ..core.base import Base, TenantScopedWithMetadata


class AssistantType(enum.Enum):
    """Assistant type enumeration"""

    CAPEX = "capex"
    OPEX = "opex"
    CUSTOM = "custom"


class Assistant(TenantScopedWithMetadata):
    """Enhanced Assistant model - supports CapEx, OpEx, and custom assistants"""

    __tablename__ = "assistants"
    __table_args__ = {"extend_existing": True}

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), nullable=False, index=True)
    slug = Column(String(100), nullable=False, index=True)
    description = Column(Text, nullable=True)  # Assistant Configuration
    assistant_type = Column(
        Enum(AssistantType), nullable=False, default=AssistantType.CUSTOM
    )
    domain = Column(String(100), nullable=True, index=True)
    is_active = Column(Boolean, default=True, nullable=False)  # AI Configuration
    model_config = Column(JSON, nullable=True)  # LLM settings, parameters
    prompt_templates = Column(JSON, nullable=True)  # System prompts, user prompts
    tools_config = Column(
        JSON, nullable=True
    )  # Available tools/functions  # Conversation Settings
    conversation_memory = Column(Boolean, default=True, nullable=False)
    max_context_length = Column(Integer, default=4000, nullable=False)
    response_format = Column(
        JSON, nullable=True
    )  # structured, free-form  # Form Configuration
    form_schema = Column(JSON, nullable=True)  # Form fields, validation rules
    form_ui_config = Column(
        JSON, nullable=True
    )  # UI layout, styling  # Workflow Integration
    default_workflow_id = Column(
        UUID(as_uuid=True), nullable=True
    )  # Default workflow to trigger  # Hierarchy
    account_id = Column(
        UUID(as_uuid=True), ForeignKey("accounts.id"), nullable=False, index=True
    )
    organization_id = Column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False, index=True
    )  # Settings and Configuration
    settings = Column(JSON, nullable=True)  # Assistant-specific settings
    assistant_metadata = Column(JSON, nullable=True)  # Additional metadata  # Metadata
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )
    created_by = Column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )  # Relationships
    account = relationship("Account", foreign_keys="[Assistant.account_id]")
    organization = relationship(
        "Organization", foreign_keys="[Assistant.organization_id]"
    )
    user = relationship(
        "User", foreign_keys="[Assistant.created_by]"
    )  # workflows = relationship("AssistantWorkflow", back_populates="assistant", cascade="all, delete-orphan")
    conversations = relationship(
        "Conversation", back_populates="assistant", cascade="all, delete-orphan"
    )  # Constraints
    __table_args__ = (
        UniqueConstraint(
            "account_id",
            "organization_id",
            "slug",
            name="uq_assistant_account_org_slug",
        ),
        Index("idx_assistants_account_id", "account_id"),
        Index("idx_assistants_organization_id", "organization_id"),
        Index("idx_assistants_type", "assistant_type"),
        Index("idx_assistants_domain", "domain"),
        Index("idx_assistants_created_at", "created_at"),
    )
