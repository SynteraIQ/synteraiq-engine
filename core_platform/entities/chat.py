"""
Chat-related entities for the SynteraIQ platform.

Defines database models for chat messages, sessions, and context.
"""

from __future__ import annotations
from typing import Optional, Dict, Any, List
from uuid import UUID
from datetime import datetime

from sqlalchemy import Column, String, Text, JSON, ForeignKey, Integer, Boolean, Float, DateTime
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import relationship

from .base import BaseEntity
from .mixins import StandardEntityMixin


class ChatSession(BaseEntity, StandardEntityMixin):
    """
    Represents a chat conversation session.
    
    Tracks a continuous conversation between a user and an AI agent.
    """
    __tablename__ = "chat_sessions"
    
    # Foreign keys
    user_id = Column(PG_UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    
    # Session attributes
    agent_type = Column(String(50), nullable=False, default="general")
    status = Column(String(20), nullable=False, default="active")
    last_activity = Column(DateTime(timezone=True), nullable=True)
    message_count = Column(Integer, default=0)
    
    # Metadata
    meta_data = Column('metadata', JSON, nullable=True)
    
    # Relationships
    messages = relationship("ChatMessage", back_populates="session", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<ChatSession(id={self.id}, user_id={self.user_id}, agent={self.agent_type})>"


class ChatMessage(BaseEntity):
    """
    Represents a single message in a chat conversation.
    
    Can be from user or assistant.
    """
    __tablename__ = "chat_messages"
    
    # Foreign keys
    session_id = Column(PG_UUID(as_uuid=True), ForeignKey("chat_sessions.id"), nullable=False)
    user_id = Column(PG_UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    
    # Message attributes
    role = Column(String(20), nullable=False)  # "user" or "assistant"
    content = Column(Text, nullable=False)
    agent_type = Column(String(50), nullable=True)
    
    # Optional metadata
    meta_data = Column('metadata', JSON, nullable=True)
    
    # Relationships
    session = relationship("ChatSession", back_populates="messages")
    
    def __repr__(self):
        return f"<ChatMessage(id={self.id}, role={self.role}, session_id={self.session_id})>"


class ChatContext(BaseEntity):
    """
    Represents uploaded context files for chat interactions.
    
    Stores temporary context that can be referenced in chat queries.
    """
    __tablename__ = "chat_contexts"
    
    # Foreign keys
    user_id = Column(PG_UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    
    # Context attributes
    description = Column(Text, nullable=False)
    agent_type = Column(String(50), nullable=True)
    files = Column(JSON, nullable=True)  # List of file details
    status = Column(String(20), nullable=False, default="active")
    expires_at = Column(DateTime(timezone=True), nullable=True)
    
    # Metadata
    meta_data = Column('metadata', JSON, nullable=True)
    
    def __repr__(self):
        return f"<ChatContext(id={self.id}, user_id={self.user_id}, description={self.description[:50]})>"


class ChatAgentConfig(BaseEntity):
    """
    Configuration for chat agents.
    
    Stores agent-specific settings and customizations.
    """
    __tablename__ = "chat_agent_configs"
    
    # Agent identification
    agent_id = Column(String(50), nullable=False, unique=True)
    name = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)
    
    # Configuration
    system_prompt = Column(Text, nullable=False)
    temperature = Column(Float, default=0.7)
    max_tokens = Column(Integer, default=1000)
    capabilities = Column(JSON, nullable=True)  # List of capabilities
    
    # Settings
    is_active = Column(Boolean, default=True)
    requires_permission = Column(String(100), nullable=True)  # Permission required to use
    domain = Column(String(50), nullable=True)  # Business domain
    
    # Metadata
    meta_data = Column('metadata', JSON, nullable=True)
    
    def __repr__(self):
        return f"<ChatAgentConfig(id={self.id}, agent_id={self.agent_id}, name={self.name})>"