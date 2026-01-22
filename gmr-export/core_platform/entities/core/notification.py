"""
Notification entity for in-app notifications.
"""
import uuid
from datetime import datetime
from typing import Optional, Dict, Any
from sqlalchemy import String, Boolean, Text, JSON, Index, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core_platform.entities.base import MinimalEntity


class Notification(MinimalEntity):
    """
    In-app notification entity.
    
    Stores notifications that are delivered to users through WebSocket
    and can be retrieved via API.
    """
    __tablename__ = "notifications"

    # Core fields
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="User who receives this notification"
    )
    
    type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
        comment="Notification type: info, warning, error, success, etc."
    )
    
    title: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="Notification title"
    )
    
    message: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="Notification message content"
    )
    
    # Status
    read: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
        index=True,
        comment="Whether notification has been read"
    )
    
    read_at: Mapped[Optional[datetime]] = mapped_column(
        nullable=True,
        comment="When notification was marked as read"
    )
    
    # Additional data (metadata is reserved by SQLAlchemy)
    extra_data: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON,
        nullable=True,
        comment="Additional metadata (links, actions, etc.)"
    )
    
    # Category for filtering
    category: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        index=True,
        comment="Notification category: workflow, approval, chat, etc."
    )
    
    # Priority
    priority: Mapped[str] = mapped_column(
        String(20),
        default="normal",
        nullable=False,
        comment="Priority: low, normal, high, urgent"
    )
    
    # Expiry
    expires_at: Mapped[Optional[datetime]] = mapped_column(
        nullable=True,
        index=True,
        comment="When notification expires and can be auto-deleted"
    )

    # Indexes for common queries
    __table_args__ = (
        Index("ix_notifications_user_read", "user_id", "read"),
        Index("ix_notifications_user_created", "user_id", "created_at"),
        Index("ix_notifications_user_category", "user_id", "category"),
    )

    def __repr__(self) -> str:
        return f"<Notification(id={self.id}, user_id={self.user_id}, type={self.type}, read={self.read})>"

