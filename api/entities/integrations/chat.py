"""
Chat models for SynteraIQ Engine
"""

from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, ForeignKey, JSON
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel
from .base import Base


class ChatChannel(Base):
    """Chat channel model"""
    __tablename__ = "chat_channels"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, index=True, nullable=False)
    description = Column(Text, nullable=True)
    is_private = Column(Boolean, default=False)
    created_by = Column(String(50), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    members = relationship("ChatChannelMember", back_populates="channel", cascade="all, delete-orphan")
    messages = relationship("ChatMessage", back_populates="channel", cascade="all, delete-orphan")


class ChatChannelMember(Base):
    """Chat channel member model"""
    __tablename__ = "chat_channel_members"
    
    id = Column(Integer, primary_key=True, index=True)
    channel_id = Column(Integer, ForeignKey("chat_channels.id"), nullable=False)
    user_id = Column(String(50), nullable=False)
    joined_at = Column(DateTime, default=datetime.utcnow)
    is_admin = Column(Boolean, default=False)
    
    # Relationships
    channel = relationship("ChatChannel", back_populates="members")


class ChatMessage(Base):
    """Chat message model"""
    __tablename__ = "chat_messages"
    
    id = Column(Integer, primary_key=True, index=True)
    channel_id = Column(Integer, ForeignKey("chat_channels.id"), nullable=True)
    sender_id = Column(String(50), nullable=False)
    sender_name = Column(String(100), nullable=False)
    content = Column(Text, nullable=False)
    message_type = Column(String(20), default="text")  # text, system, ai_response
    is_edited = Column(Boolean, default=False)
    edited_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # AI-specific fields
    ai_model = Column(String(50), nullable=True)
    confidence_score = Column(Integer, nullable=True)
    processing_time_ms = Column(Integer, nullable=True)
    message_metadata = Column(JSON, nullable=True)
    
    # Relationships
    channel = relationship("ChatChannel", back_populates="messages")
    reactions = relationship("ChatMessageReaction", back_populates="message", cascade="all, delete-orphan")


class ChatMessageReaction(Base):
    """Chat message reaction model"""
    __tablename__ = "chat_message_reactions"
    
    id = Column(Integer, primary_key=True, index=True)
    message_id = Column(Integer, ForeignKey("chat_messages.id"), nullable=False)
    user_id = Column(String(50), nullable=False)
    emoji = Column(String(10), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    message = relationship("ChatMessage", back_populates="reactions")


class DirectMessage(Base):
    """Direct message model"""
    __tablename__ = "direct_messages"
    
    id = Column(Integer, primary_key=True, index=True)
    sender_id = Column(String(50), nullable=False)
    receiver_id = Column(String(50), nullable=False)
    content = Column(Text, nullable=False)
    message_type = Column(String(20), default="text")
    is_read = Column(Boolean, default=False)
    read_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # AI-specific fields
    ai_model = Column(String(50), nullable=True)
    confidence_score = Column(Integer, nullable=True)
    processing_time_ms = Column(Integer, nullable=True)
    message_metadata = Column(JSON, nullable=True)


class UserStatus(Base):
    """User status model"""
    __tablename__ = "user_statuses"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String(50), unique=True, nullable=False)
    status = Column(String(20), default="offline")  # online, offline, away, busy
    last_seen = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ConversationSession(Base):
    """Conversation session model for AI chat"""
    __tablename__ = "conversation_sessions"
    
    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String(100), unique=True, nullable=False)
    user_id = Column(String(50), nullable=False)
    assistant_type = Column(String(50), nullable=True)  # capex, opex, hr, general
    context_data = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    is_active = Column(Boolean, default=True)


class ConversationMessage(Base):
    """Conversation message model for AI chat"""
    __tablename__ = "conversation_messages"
    
    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String(100), ForeignKey("conversation_sessions.session_id"), nullable=False)
    user_id = Column(String(50), nullable=False)
    message_type = Column(String(20), default="user")  # user, assistant, system
    content = Column(Text, nullable=False)
    ai_model = Column(String(50), nullable=True)
    confidence_score = Column(Integer, nullable=True)
    processing_time_ms = Column(Integer, nullable=True)
    message_metadata = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


# Pydantic models for API requests/responses
class ChatChannelCreate(BaseModel):
    name: str
    description: Optional[str] = None
    is_private: bool = False


class ChatChannelResponse(BaseModel):
    id: int
    name: str
    description: Optional[str]
    is_private: bool
    created_by: str
    created_at: datetime
    member_count: int
    
    class Config:
        from_attributes = True


class MessageCreate(BaseModel):
    content: str
    message_type: str = "text"


class MessageResponse(BaseModel):
    id: int
    channel_id: Optional[int]
    sender_id: str
    sender_name: str
    content: str
    message_type: str
    is_edited: bool
    created_at: datetime
    reactions: List[dict] = []
    ai_model: Optional[str] = None
    confidence_score: Optional[int] = None
    processing_time_ms: Optional[int] = None
    
    class Config:
        from_attributes = True


class DirectMessageCreate(BaseModel):
    receiver_id: str
    content: str
    message_type: str = "text"


class DirectMessageResponse(BaseModel):
    id: int
    sender_id: str
    receiver_id: str
    content: str
    message_type: str
    is_read: bool
    created_at: datetime
    ai_model: Optional[str] = None
    confidence_score: Optional[int] = None
    processing_time_ms: Optional[int] = None
    
    class Config:
        from_attributes = True


class UserStatusResponse(BaseModel):
    user_id: str
    status: str
    last_seen: datetime
    
    class Config:
        from_attributes = True


class ReactionCreate(BaseModel):
    emoji: str


class StatusUpdate(BaseModel):
    status: str


class ConversationSessionCreate(BaseModel):
    assistant_type: Optional[str] = None
    context_data: Optional[dict] = None


class ConversationSessionResponse(BaseModel):
    session_id: str
    user_id: str
    assistant_type: Optional[str]
    context_data: Optional[dict]
    created_at: datetime
    is_active: bool
    
    class Config:
        from_attributes = True


class ConversationMessageCreate(BaseModel):
    content: str
    message_type: str = "user"


class ConversationMessageResponse(BaseModel):
    id: int
    session_id: str
    user_id: str
    message_type: str
    content: str
    ai_model: Optional[str]
    confidence_score: Optional[int]
    processing_time_ms: Optional[int]
    created_at: datetime
    
    class Config:
        from_attributes = True


class AIResponse(BaseModel):
    content: str
    confidence_score: Optional[float] = None
    processing_time_ms: Optional[int] = None
    message_metadata: Optional[dict] = None
    suggested_actions: Optional[List[dict]] = None
    follow_up_questions: Optional[List[str]] = None 