"""
ChatSession entity - represents a conversation session.
"""

import uuid
from datetime import datetime
from typing import Dict, Optional, Any, List
from sqlalchemy import (
    Column, String, Text, DateTime, ForeignKey, Index, JSON
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..base import BaseEntity


class ChatSession(BaseEntity):
    """
    Represents a chat conversation session.

    A session groups related messages in a conversation context.
    """
    __tablename__ = "chat_sessions"

    # Core identification
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="User who owns this chat session"
    )

    workspace_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=True,  # Nullable for account-level chat sessions
        index=True,
        comment="Workspace this chat session belongs to (nullable for account-level sessions)"
    )

    # Session metadata
    title: Mapped[Optional[str]] = mapped_column(
        String(500),
        nullable=True,
        comment="Title of the chat session (auto-generated or user-provided)"
    )

    context_metadata: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON,
        nullable=True,
        comment="Additional context and metadata for the session"
    )

    # Relationships
    messages = relationship(
        "ChatMessage",
        back_populates="chat_session",
        cascade="all, delete-orphan",
        order_by="ChatMessage.created_at"
    )

    # Indexes for performance
    __table_args__ = (
        Index("ix_chat_sessions_user_workspace", "user_id", "workspace_id"),
        Index("ix_chat_sessions_created_at", "created_at"),
    )

    def __repr__(self) -> str:
        title_preview = self.title[:50] if self.title else "Untitled"
        return f"<ChatSession(id={self.id}, title='{title_preview}')>"

