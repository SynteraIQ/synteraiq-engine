"""
ChatMessage entity - represents a single message in a chat session.
"""

import uuid
from datetime import datetime
from typing import Dict, Optional, Any
from sqlalchemy import (
    Column, String, Text, DateTime, ForeignKey, Index, JSON, Enum
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
import enum

from ..base import BaseEntity


class MessageRole(str, enum.Enum):
    """Role of the message sender."""
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class ChatMessage(BaseEntity):
    """
    Represents a single message in a chat session.
    
    Messages are ordered by created_at within a session.
    """
    __tablename__ = "chat_messages"

    # Session reference
    chat_session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("chat_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Chat session this message belongs to"
    )
    
    # Message content
    role: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        comment="Role of the message sender (user, assistant, system)"
    )
    
    content: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="Content of the message"
    )
    
    citation_metadata: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON,
        nullable=True,
        comment="Citations and references for the message (if applicable)"
    )
    
    # Relationships
    chat_session = relationship(
        "ChatSession",
        back_populates="messages"
    )
    
    # Indexes for performance
    __table_args__ = (
        Index("ix_chat_messages_session_created", "chat_session_id", "created_at"),
    )

    def __repr__(self) -> str:
        content_preview = self.content[:50] if self.content else ""
        return f"<ChatMessage(id={self.id}, role={self.role}, content='{content_preview}...')>"

