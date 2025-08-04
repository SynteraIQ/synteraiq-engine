"""
Enhanced Chat Service for SynteraIQ Engine

Provides comprehensive chat functionality including:
- Channel management
- Message handling
- Direct messaging
- AI-powered responses
- Conversation sessions
- User status tracking
"""

import logging
import json
import asyncio
from typing import List, Optional, Dict, Any, Tuple
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_, desc, func
import uuid

from api.entities.chat import (
    ChatChannel, ChatChannelMember, ChatMessage, ChatMessageReaction,
    DirectMessage, UserStatus, ConversationSession, ConversationMessage
)
from api.core.middleware.auth import get_current_user, User
from api.services.agent_system import MultiAgentSystem
from api.services.assistant_service import AssistantService

logger = logging.getLogger(__name__)


class ChatService:
    """Enhanced chat service for SynteraIQ Engine"""
    
    def __init__(self, db: Session):
        self.db = db
        self.agent_system = MultiAgentSystem()
        self.assistant_service = AssistantService(db)
    
    # Channel Management
    def create_channel(self, name: str, description: str, created_by: str, is_private: bool = False) -> ChatChannel:
        """Create a new chat channel"""
        try:
            channel = ChatChannel(
                name=name,
                description=description,
                is_private=is_private,
                created_by=created_by
            )
            self.db.add(channel)
            self.db.commit()
            self.db.refresh(channel)
            
            # Add creator as member
            self.add_channel_member(channel.id, created_by)
            
            logger.info(f"Created channel: {name} by {created_by}")
            return channel
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error creating channel: {e}")
            raise
    
    def get_channels(self, user_id: str) -> List[ChatChannel]:
        """Get all channels the user has access to"""
        try:
            # For now, return all channels (can be enhanced with permissions)
            channels = self.db.query(ChatChannel).order_by(ChatChannel.name).all()
            
            # Add member count to each channel
            for channel in channels:
                member_count = self.db.query(ChatChannelMember).filter(
                    ChatChannelMember.channel_id == channel.id
                ).count()
                channel.member_count = member_count
            
            return channels
        except Exception as e:
            logger.error(f"Error getting channels: {e}")
            return []
    
    def add_channel_member(self, channel_id: int, user_id: str) -> bool:
        """Add a user to a channel"""
        try:
            existing = self.db.query(ChatChannelMember).filter(
                and_(ChatChannelMember.channel_id == channel_id, ChatChannelMember.user_id == user_id)
            ).first()
            
            if existing:
                return False
            
            member = ChatChannelMember(channel_id=channel_id, user_id=user_id)
            self.db.add(member)
            self.db.commit()
            return True
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error adding channel member: {e}")
            return False
    
    def remove_channel_member(self, channel_id: int, user_id: str) -> bool:
        """Remove a user from a channel"""
        try:
            member = self.db.query(ChatChannelMember).filter(
                and_(ChatChannelMember.channel_id == channel_id, ChatChannelMember.user_id == user_id)
            ).first()
            
            if member:
                self.db.delete(member)
                self.db.commit()
                return True
            return False
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error removing channel member: {e}")
            return False
    
    def get_channel_members(self, channel_id: int) -> List[str]:
        """Get all members of a channel"""
        try:
            members = self.db.query(ChatChannelMember.user_id).filter(
                ChatChannelMember.channel_id == channel_id
            ).all()
            return [member[0] for member in members]
        except Exception as e:
            logger.error(f"Error getting channel members: {e}")
            return []
    
    # Message Management
    def send_channel_message(self, channel_id: int, sender_id: str, sender_name: str, 
                           content: str, message_type: str = "text") -> ChatMessage:
        """Send a message to a channel"""
        try:
            message = ChatMessage(
                channel_id=channel_id,
                sender_id=sender_id,
                sender_name=sender_name,
                content=content,
                message_type=message_type
            )
            self.db.add(message)
            self.db.commit()
            self.db.refresh(message)
            
            logger.info(f"Sent message to channel {channel_id} by {sender_id}")
            return message
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error sending channel message: {e}")
            raise
    
    def get_channel_messages(self, channel_id: int, limit: int = 50, offset: int = 0) -> List[ChatMessage]:
        """Get messages from a channel"""
        try:
            messages = self.db.query(ChatMessage).filter(
                ChatMessage.channel_id == channel_id
            ).order_by(desc(ChatMessage.created_at)).offset(offset).limit(limit).all()
            
            # Add reactions to messages
            for message in messages:
                reactions = self.db.query(ChatMessageReaction).filter(
                    ChatMessageReaction.message_id == message.id
                ).all()
                message.reactions = [{"emoji": r.emoji, "user_id": r.user_id} for r in reactions]
            
            return messages
        except Exception as e:
            logger.error(f"Error getting channel messages: {e}")
            return []
    
    def edit_message(self, message_id: int, sender_id: str, new_content: str) -> Optional[ChatMessage]:
        """Edit a message"""
        try:
            message = self.db.query(ChatMessage).filter(
                and_(ChatMessage.id == message_id, ChatMessage.sender_id == sender_id)
            ).first()
            
            if message:
                message.content = new_content
                message.is_edited = True
                message.edited_at = datetime.utcnow()
                self.db.commit()
                self.db.refresh(message)
                return message
            return None
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error editing message: {e}")
            return None
    
    def delete_message(self, message_id: int, sender_id: str) -> bool:
        """Delete a message"""
        try:
            message = self.db.query(ChatMessage).filter(
                and_(ChatMessage.id == message_id, ChatMessage.sender_id == sender_id)
            ).first()
            
            if message:
                self.db.delete(message)
                self.db.commit()
                return True
            return False
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error deleting message: {e}")
            return False
    
    # Direct Message Management
    def send_direct_message(self, sender_id: str, receiver_id: str, 
                          content: str, message_type: str = "text") -> DirectMessage:
        """Send a direct message"""
        try:
            message = DirectMessage(
                sender_id=sender_id,
                receiver_id=receiver_id,
                content=content,
                message_type=message_type
            )
            self.db.add(message)
            self.db.commit()
            self.db.refresh(message)
            
            logger.info(f"Sent DM from {sender_id} to {receiver_id}")
            return message
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error sending direct message: {e}")
            raise
    
    def get_direct_messages(self, user1_id: str, user2_id: str, limit: int = 50, offset: int = 0) -> List[DirectMessage]:
        """Get direct messages between two users"""
        try:
            messages = self.db.query(DirectMessage).filter(
                or_(
                    and_(DirectMessage.sender_id == user1_id, DirectMessage.receiver_id == user2_id),
                    and_(DirectMessage.sender_id == user2_id, DirectMessage.receiver_id == user1_id)
                )
            ).order_by(desc(DirectMessage.created_at)).offset(offset).limit(limit).all()
            
            return messages
        except Exception as e:
            logger.error(f"Error getting direct messages: {e}")
            return []
    
    def mark_direct_messages_read(self, sender_id: str, receiver_id: str) -> int:
        """Mark direct messages as read"""
        try:
            result = self.db.query(DirectMessage).filter(
                and_(DirectMessage.sender_id == sender_id, DirectMessage.receiver_id == receiver_id, DirectMessage.is_read == False)
            ).update({
                DirectMessage.is_read: True,
                DirectMessage.read_at: datetime.utcnow()
            })
            self.db.commit()
            return result
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error marking messages as read: {e}")
            return 0
    
    def get_unread_dm_count(self, user_id: str) -> Dict[str, int]:
        """Get count of unread direct messages"""
        try:
            count = self.db.query(DirectMessage).filter(
                and_(DirectMessage.receiver_id == user_id, DirectMessage.is_read == False)
            ).count()
            return {"unread_count": count}
        except Exception as e:
            logger.error(f"Error getting unread DM count: {e}")
            return {"unread_count": 0}
    
    # User Status Management
    def update_user_status(self, user_id: str, status: str) -> UserStatus:
        """Update user status"""
        try:
            user_status = self.db.query(UserStatus).filter(UserStatus.user_id == user_id).first()
            
            if user_status:
                user_status.status = status
                user_status.last_seen = datetime.utcnow()
            else:
                user_status = UserStatus(
                    user_id=user_id,
                    status=status,
                    last_seen=datetime.utcnow()
                )
                self.db.add(user_status)
            
            self.db.commit()
            self.db.refresh(user_status)
            return user_status
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error updating user status: {e}")
            raise
    
    def get_user_status(self, user_id: str) -> Optional[UserStatus]:
        """Get user status"""
        try:
            return self.db.query(UserStatus).filter(UserStatus.user_id == user_id).first()
        except Exception as e:
            logger.error(f"Error getting user status: {e}")
            return None
    
    def get_online_users(self) -> List[UserStatus]:
        """Get all online users"""
        try:
            timeout = datetime.utcnow() - timedelta(minutes=5)
            return self.db.query(UserStatus).filter(
                and_(UserStatus.status == "online", UserStatus.last_seen > timeout)
            ).all()
        except Exception as e:
            logger.error(f"Error getting online users: {e}")
            return []
    
    # Reaction Management
    def add_reaction(self, message_id: int, user_id: str, emoji: str) -> ChatMessageReaction:
        """Add a reaction to a message"""
        try:
            # Check if reaction already exists
            existing = self.db.query(ChatMessageReaction).filter(
                and_(ChatMessageReaction.message_id == message_id, 
                     ChatMessageReaction.user_id == user_id,
                     ChatMessageReaction.emoji == emoji)
            ).first()
            
            if existing:
                return existing
            
            reaction = ChatMessageReaction(
                message_id=message_id,
                user_id=user_id,
                emoji=emoji
            )
            self.db.add(reaction)
            self.db.commit()
            self.db.refresh(reaction)
            return reaction
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error adding reaction: {e}")
            raise
    
    def remove_reaction(self, message_id: int, user_id: str, emoji: str) -> bool:
        """Remove a reaction from a message"""
        try:
            reaction = self.db.query(ChatMessageReaction).filter(
                and_(ChatMessageReaction.message_id == message_id,
                     ChatMessageReaction.user_id == user_id,
                     ChatMessageReaction.emoji == emoji)
            ).first()
            
            if reaction:
                self.db.delete(reaction)
                self.db.commit()
                return True
            return False
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error removing reaction: {e}")
            return False
    
    # Conversation Session Management
    def create_conversation_session(self, user_id: str, assistant_type: str = None, context_data: dict = None) -> ConversationSession:
        """Create a new conversation session"""
        try:
            session_id = str(uuid.uuid4())
            session = ConversationSession(
                session_id=session_id,
                user_id=user_id,
                assistant_type=assistant_type,
                context_data=context_data
            )
            self.db.add(session)
            self.db.commit()
            self.db.refresh(session)
            
            logger.info(f"Created conversation session {session_id} for user {user_id}")
            return session
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error creating conversation session: {e}")
            raise
    
    def get_conversation_session(self, session_id: str) -> Optional[ConversationSession]:
        """Get a conversation session"""
        try:
            return self.db.query(ConversationSession).filter(
                ConversationSession.session_id == session_id
            ).first()
        except Exception as e:
            logger.error(f"Error getting conversation session: {e}")
            return None
    
    def add_conversation_message(self, session_id: str, user_id: str, content: str, 
                               message_type: str = "user", ai_model: str = None,
                               confidence_score: int = None, processing_time_ms: int = None,
                               metadata: dict = None) -> ConversationMessage:
        """Add a message to a conversation session"""
        try:
            message = ConversationMessage(
                session_id=session_id,
                user_id=user_id,
                content=content,
                message_type=message_type,
                ai_model=ai_model,
                confidence_score=confidence_score,
                processing_time_ms=processing_time_ms,
                message_metadata=metadata
            )
            self.db.add(message)
            self.db.commit()
            self.db.refresh(message)
            
            # Update session timestamp
            session = self.get_conversation_session(session_id)
            if session:
                session.updated_at = datetime.utcnow()
                self.db.commit()
            
            return message
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error adding conversation message: {e}")
            raise
    
    def get_conversation_messages(self, session_id: str, limit: int = 50, offset: int = 0) -> List[ConversationMessage]:
        """Get messages from a conversation session"""
        try:
            messages = self.db.query(ConversationMessage).filter(
                ConversationMessage.session_id == session_id
            ).order_by(ConversationMessage.created_at).offset(offset).limit(limit).all()
            return messages
        except Exception as e:
            logger.error(f"Error getting conversation messages: {e}")
            return []
    
    def close_conversation_session(self, session_id: str) -> bool:
        """Close a conversation session"""
        try:
            session = self.get_conversation_session(session_id)
            if session:
                session.is_active = False
                self.db.commit()
                return True
            return False
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error closing conversation session: {e}")
            return False
    
    # AI Integration
    async def process_ai_message(self, user_id: str, session_id: str, message: str, 
                               assistant_type: str = None) -> Dict[str, Any]:
        """Process a message with AI and return response"""
        try:
            start_time = datetime.utcnow()
            
            # Add user message to conversation
            user_message = self.add_conversation_message(
                session_id=session_id,
                user_id=user_id,
                content=message,
                message_type="user"
            )
            
            # Get conversation history for context
            history = self.get_conversation_messages(session_id, limit=10)
            context = {
                "user_id": user_id,
                "session_id": session_id,
                "assistant_type": assistant_type,
                "conversation_history": [
                    {"role": msg.message_type, "content": msg.content} 
                    for msg in history[-5:]  # Last 5 messages for context
                ]
            }
            
            # Process with appropriate assistant
            if assistant_type == "capex":
                response = await self._process_with_capex_assistant(message, context)
            elif assistant_type == "opex":
                response = await self._process_with_opex_assistant(message, context)
            else:
                response = await self._process_with_general_assistant(message, context)
            
            processing_time = (datetime.utcnow() - start_time).total_seconds() * 1000
            
            # Add AI response to conversation
            ai_message = self.add_conversation_message(
                session_id=session_id,
                user_id="ai_system",
                content=response["content"],
                message_type="assistant",
                ai_model=response.get("ai_model", "gpt-4o"),
                confidence_score=response.get("confidence_score"),
                processing_time_ms=int(processing_time),
                metadata=response.get("metadata")
            )
            
            return {
                "content": response["content"],
                "confidence_score": response.get("confidence_score"),
                "processing_time_ms": int(processing_time),
                "metadata": response.get("metadata"),
                "suggested_actions": response.get("suggested_actions", []),
                "follow_up_questions": response.get("follow_up_questions", [])
            }
            
        except Exception as e:
            logger.error(f"Error processing AI message: {e}")
            return {
                "content": "I apologize, but I encountered an error processing your message. Please try again.",
                "confidence_score": 0,
                "processing_time_ms": 0,
                "metadata": {"error": str(e)}
            }
    
    async def _process_with_capex_assistant(self, message: str, context: dict) -> Dict[str, Any]:
        """Process message with CapEx assistant"""
        try:
            # For now, return a placeholder response until assistants are properly configured
            return {
                "content": "I can help you with CapEx requests. Please provide details about your project.",
                "confidence_score": 85,
                "ai_model": "gpt-4o",
                "metadata": {"assistant_type": "capex"},
                "suggested_actions": [
                    {"action": "create_proposal", "label": "Create New CapEx Proposal"},
                    {"action": "check_budget", "label": "Check Budget Availability"},
                    {"action": "validate_request", "label": "Validate Request Details"}
                ],
                "follow_up_questions": ["What is your budget range?", "When do you need this by?"]
            }
        except Exception as e:
            logger.error(f"Error with CapEx assistant: {e}")
            return {
                "content": "I can help you with CapEx requests. Please provide details about your project.",
                "confidence_score": 70,
                "ai_model": "gpt-4o",
                "metadata": {"assistant_type": "capex", "error": str(e)}
            }
    
    async def _process_with_opex_assistant(self, message: str, context: dict) -> Dict[str, Any]:
        """Process message with OpEx assistant"""
        try:
            # For now, return a placeholder response until assistants are properly configured
            return {
                "content": "I can help you with OpEx requests. Please provide details about your expense.",
                "confidence_score": 85,
                "ai_model": "gpt-4o",
                "metadata": {"assistant_type": "opex"},
                "suggested_actions": [
                    {"action": "create_request", "label": "Create OpEx Request"},
                    {"action": "check_approval", "label": "Check Approval Status"},
                    {"action": "track_expense", "label": "Track Expense"}
                ],
                "follow_up_questions": ["What type of expense is this?", "Do you have receipts?"]
            }
        except Exception as e:
            logger.error(f"Error with OpEx assistant: {e}")
            return {
                "content": "I can help you with OpEx requests. Please provide details about your expense.",
                "confidence_score": 70,
                "ai_model": "gpt-4o",
                "metadata": {"assistant_type": "opex", "error": str(e)}
            }
    
    async def _process_with_general_assistant(self, message: str, context: dict) -> Dict[str, Any]:
        """Process message with general assistant"""
        try:
            # For now, return a placeholder response until assistants are properly configured
            return {
                "content": "Hello! I'm your SynteraIQ assistant. How can I help you today? I can assist with CapEx proposals, OpEx requests, and general queries.",
                "confidence_score": 80,
                "ai_model": "gpt-4o",
                "metadata": {"assistant_type": "general"},
                "suggested_actions": [
                    {"action": "create_request", "label": "Create New Request"},
                    {"action": "check_status", "label": "Check Request Status"},
                    {"action": "get_help", "label": "Get Help"}
                ],
                "follow_up_questions": ["What would you like to do?", "Do you need help with a specific process?"]
            }
        except Exception as e:
            logger.error(f"Error with general assistant: {e}")
            return {
                "content": "Hello! I'm your SynteraIQ assistant. How can I help you today?",
                "confidence_score": 75,
                "ai_model": "gpt-4o",
                "metadata": {"assistant_type": "general", "error": str(e)}
            }
    
    # Search and Analytics
    def search_messages(self, query: str, user_id: str, limit: int = 20) -> List[ChatMessage]:
        """Search messages"""
        try:
            messages = self.db.query(ChatMessage).filter(
                and_(
                    ChatMessage.content.ilike(f"%{query}%"),
                    ChatMessage.sender_id == user_id
                )
            ).order_by(desc(ChatMessage.created_at)).limit(limit).all()
            return messages
        except Exception as e:
            logger.error(f"Error searching messages: {e}")
            return []
    
    def get_recent_activity(self, user_id: str, limit: int = 10) -> List[Dict[str, Any]]:
        """Get recent activity for a user"""
        try:
            # Get recent messages
            messages = self.db.query(ChatMessage).filter(
                ChatMessage.sender_id == user_id
            ).order_by(desc(ChatMessage.created_at)).limit(limit).all()
            
            # Get recent direct messages
            dms = self.db.query(DirectMessage).filter(
                DirectMessage.sender_id == user_id
            ).order_by(desc(DirectMessage.created_at)).limit(limit).all()
            
            activity = []
            for msg in messages:
                activity.append({
                    "type": "channel_message",
                    "id": msg.id,
                    "content": msg.content[:100] + "..." if len(msg.content) > 100 else msg.content,
                    "created_at": msg.created_at,
                    "channel_id": msg.channel_id
                })
            
            for dm in dms:
                activity.append({
                    "type": "direct_message",
                    "id": dm.id,
                    "content": dm.content[:100] + "..." if len(dm.content) > 100 else dm.content,
                    "created_at": dm.created_at,
                    "receiver_id": dm.receiver_id
                })
            
            # Sort by creation date
            activity.sort(key=lambda x: x["created_at"], reverse=True)
            return activity[:limit]
        except Exception as e:
            logger.error(f"Error getting recent activity: {e}")
            return [] 