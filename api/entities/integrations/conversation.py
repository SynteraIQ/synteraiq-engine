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
    Float,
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


class ConversationStatus(enum.Enum):
    """Conversation status enumeration"""

    ACTIVE = "active"
    COMPLETED = "completed"
    ARCHIVED = "archived"
    CANCELLED = "cancelled"


class MessageRole(enum.Enum):
    """Message role enumeration"""

    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class Conversation(TenantScopedWithMetadata):
    """Conversation model - tracks chat interactions with assistants"""

    __tablename__ = "conversations"
    __table_args__ = {"extend_existing": True}

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    assistant_id = Column(
        UUID(as_uuid=True), ForeignKey("assistants.id"), nullable=False
    )
    user_id = Column(
        UUID(as_uuid=True), nullable=False
    )  # References users table  # Conversation Details
    session_id = Column(String(255), nullable=False, index=True)
    title = Column(String(255), nullable=True)
    status = Column(
        Enum(ConversationStatus), nullable=False, default=ConversationStatus.ACTIVE
    )  # Conversation Data
    messages = Column(JSON, nullable=False, default=list)  # Array of message objects
    context = Column(JSON, nullable=True)  # Additional context (user preferences, etc.)
    extra_metadata = Column(JSON, nullable=True)  # Additional metadata  # Timestamps
    started_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    last_activity_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    completed_at = Column(DateTime, nullable=True)  # Relationships
    account = relationship("Account", foreign_keys="[Conversation.account_id]")
    organization = relationship(
        "Organization", foreign_keys="[Conversation.organization_id]"
    )
    assistant = relationship("Assistant", back_populates="conversations")
    # workflow_requests = relationship("ApprovalRequest", back_populates="conversation", cascade="all, delete-orphan")  # Constraints
    __table_args__ = (
        Index("idx_conversations_account_id", "account_id"),
        Index("idx_conversations_organization_id", "organization_id"),
        Index("idx_conversations_assistant_id", "assistant_id"),
        Index("idx_conversations_user_id", "user_id"),
        Index("idx_conversations_session_id", "session_id"),
        Index("idx_conversations_status", "status"),
        Index("idx_conversations_started_at", "started_at"),
        Index("idx_conversations_last_activity", "last_activity_at"),
    )


class Message(Base):
    """Message model - individual messages within conversations"""

    __tablename__ = "messages"
    __table_args__ = {"extend_existing": True}

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conversation_id = Column(
        UUID(as_uuid=True), ForeignKey("conversations.id"), nullable=False
    )  # Message Details
    role = Column(Enum(MessageRole), nullable=False)
    content = Column(Text, nullable=False)
    content_type = Column(
        String(50), default="text", nullable=False
    )  # text, json, file  # Message Metadata
    extra_metadata = Column(JSON, nullable=True)  # Additional message context
    tokens_used = Column(Integer, nullable=True)  # Token count for AI messages
    processing_time = Column(
        Float, nullable=True
    )  # Response time in seconds  # Timestamps
    created_at = Column(
        DateTime, default=datetime.utcnow, nullable=False
    )  # Relationships
    conversation = relationship("Conversation")  # Constraints
    __table_args__ = (
        Index("idx_messages_conversation_id", "conversation_id"),
        Index("idx_messages_role", "role"),
        Index("idx_messages_created_at", "created_at"),
    )
