"""
Enhanced Chat Router for SynteraIQ Engine

Provides comprehensive chat functionality including:
- Channel management
- Message handling
- Direct messaging
- AI-powered responses
- Conversation sessions
- WebSocket support
- User status tracking
"""

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect, status, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from typing import List, Optional, Dict, Any
import json
import logging
import asyncio
from datetime import datetime
import uuid

from api.db.database import get_db
from api.core.middleware.auth import get_current_user, User
from api.services.chat_service import ChatService
from api.entities.chat import (
    ChatChannelCreate, ChatChannelResponse, MessageCreate, MessageResponse,
    DirectMessageCreate, DirectMessageResponse, UserStatusResponse,
    ReactionCreate, StatusUpdate, ConversationSessionCreate, ConversationSessionResponse,
    ConversationMessageCreate, ConversationMessageResponse, AIResponse
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chat", tags=["chat"])

# WebSocket connection manager
class ConnectionManager:
    def __init__(self):
        self.active_connections: dict = {}  # user_id -> WebSocket
        self.channel_subscriptions: dict = {}  # channel_id -> set of user_ids

    async def connect(self, websocket: WebSocket, user_id: str):
        await websocket.accept()
        self.active_connections[user_id] = websocket

    def disconnect(self, user_id: str):
        if user_id in self.active_connections:
            del self.active_connections[user_id]

    async def send_personal_message(self, message: str, user_id: str):
        if user_id in self.active_connections:
            await self.active_connections[user_id].send_text(message)

    async def broadcast_to_channel(self, message: str, channel_id: int):
        if channel_id in self.channel_subscriptions:
            for user_id in self.channel_subscriptions[channel_id]:
                await self.send_personal_message(message, user_id)

    def subscribe_to_channel(self, user_id: str, channel_id: int):
        if channel_id not in self.channel_subscriptions:
            self.channel_subscriptions[channel_id] = set()
        self.channel_subscriptions[channel_id].add(user_id)

    def unsubscribe_from_channel(self, user_id: str, channel_id: int):
        if channel_id in self.channel_subscriptions:
            self.channel_subscriptions[channel_id].discard(user_id)

manager = ConnectionManager()


# Channel Management Endpoints
@router.post("/channels", response_model=ChatChannelResponse)
async def create_channel(
    channel_data: ChatChannelCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Create a new chat channel"""
    try:
        chat_service = ChatService(db)
        channel = chat_service.create_channel(
            name=channel_data.name,
            description=channel_data.description,
            created_by=current_user.id,
            is_private=channel_data.is_private
        )
        
        # Convert to response model
        member_count = chat_service.get_channel_members(channel.id)
        return ChatChannelResponse(
            id=channel.id,
            name=channel.name,
            description=channel.description,
            is_private=channel.is_private,
            created_by=channel.created_by,
            created_at=channel.created_at,
            member_count=len(member_count)
        )
    except Exception as e:
        logger.error(f"Error creating channel: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/channels", response_model=List[ChatChannelResponse])
async def get_channels(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get all channels the user has access to"""
    try:
        chat_service = ChatService(db)
        channels = chat_service.get_channels(current_user.id)
        
        response_channels = []
        for channel in channels:
            member_count = chat_service.get_channel_members(channel.id)
            response_channels.append(ChatChannelResponse(
                id=channel.id,
                name=channel.name,
                description=channel.description,
                is_private=channel.is_private,
                created_by=channel.created_by,
                created_at=channel.created_at,
                member_count=len(member_count)
            ))
        
        return response_channels
    except Exception as e:
        logger.error(f"Error getting channels: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/channels/{channel_id}/join")
async def join_channel(
    channel_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Join a chat channel"""
    try:
        chat_service = ChatService(db)
        success = chat_service.add_channel_member(channel_id, current_user.id)
        
        if success:
            return {"message": "Successfully joined channel"}
        else:
            raise HTTPException(status_code=400, detail="Already a member of this channel")
    except Exception as e:
        logger.error(f"Error joining channel: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/channels/{channel_id}/leave")
async def leave_channel(
    channel_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Leave a chat channel"""
    try:
        chat_service = ChatService(db)
        success = chat_service.remove_channel_member(channel_id, current_user.id)
        
        if success:
            return {"message": "Successfully left channel"}
        else:
            raise HTTPException(status_code=400, detail="Not a member of this channel")
    except Exception as e:
        logger.error(f"Error leaving channel: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# Message Management Endpoints
@router.post("/channels/{channel_id}/messages", response_model=MessageResponse)
async def send_channel_message(
    channel_id: int,
    message_data: MessageCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Send a message to a channel"""
    try:
        chat_service = ChatService(db)
        message = chat_service.send_channel_message(
            channel_id=channel_id,
            sender_id=current_user.id,
            sender_name=current_user.email,
            content=message_data.content,
            message_type=message_data.message_type
        )
        
        # Broadcast to channel subscribers
        await manager.broadcast_to_channel(
            json.dumps({
                "type": "channel_message",
                "channel_id": channel_id,
                "message": {
                    "id": message.id,
                    "sender_id": message.sender_id,
                    "sender_name": message.sender_name,
                    "content": message.content,
                    "message_type": message.message_type,
                    "created_at": message.created_at.isoformat()
                }
            }),
            channel_id
        )
        
        return MessageResponse(
            id=message.id,
            channel_id=message.channel_id,
            sender_id=message.sender_id,
            sender_name=message.sender_name,
            content=message.content,
            message_type=message.message_type,
            is_edited=message.is_edited,
            created_at=message.created_at,
            reactions=message.reactions,
            ai_model=message.ai_model,
            confidence_score=message.confidence_score,
            processing_time_ms=message.processing_time_ms
        )
    except Exception as e:
        logger.error(f"Error sending channel message: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/channels/{channel_id}/messages", response_model=List[MessageResponse])
async def get_channel_messages(
    channel_id: int,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get messages from a channel"""
    try:
        chat_service = ChatService(db)
        messages = chat_service.get_channel_messages(channel_id, limit, offset)
        
        response_messages = []
        for message in messages:
            response_messages.append(MessageResponse(
                id=message.id,
                channel_id=message.channel_id,
                sender_id=message.sender_id,
                sender_name=message.sender_name,
                content=message.content,
                message_type=message.message_type,
                is_edited=message.is_edited,
                created_at=message.created_at,
                reactions=message.reactions,
                ai_model=message.ai_model,
                confidence_score=message.confidence_score,
                processing_time_ms=message.processing_time_ms
            ))
        
        return response_messages
    except Exception as e:
        logger.error(f"Error getting channel messages: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/messages/{message_id}")
async def edit_message(
    message_id: int,
    message_data: MessageCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Edit a message"""
    try:
        chat_service = ChatService(db)
        message = chat_service.edit_message(message_id, current_user.id, message_data.content)
        
        if message:
            return {"message": "Message updated successfully"}
        else:
            raise HTTPException(status_code=404, detail="Message not found or not authorized")
    except Exception as e:
        logger.error(f"Error editing message: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/messages/{message_id}")
async def delete_message(
    message_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Delete a message"""
    try:
        chat_service = ChatService(db)
        success = chat_service.delete_message(message_id, current_user.id)
        
        if success:
            return {"message": "Message deleted successfully"}
        else:
            raise HTTPException(status_code=404, detail="Message not found or not authorized")
    except Exception as e:
        logger.error(f"Error deleting message: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# Direct Message Endpoints
@router.post("/direct-messages", response_model=DirectMessageResponse)
async def send_direct_message(
    message_data: DirectMessageCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Send a direct message"""
    try:
        chat_service = ChatService(db)
        message = chat_service.send_direct_message(
            sender_id=current_user.id,
            receiver_id=message_data.receiver_id,
            content=message_data.content,
            message_type=message_data.message_type
        )
        
        # Send to receiver if online
        await manager.send_personal_message(
            json.dumps({
                "type": "direct_message",
                "message": {
                    "id": message.id,
                    "sender_id": message.sender_id,
                    "receiver_id": message.receiver_id,
                    "content": message.content,
                    "message_type": message.message_type,
                    "created_at": message.created_at.isoformat()
                }
            }),
            message_data.receiver_id
        )
        
        return DirectMessageResponse(
            id=message.id,
            sender_id=message.sender_id,
            receiver_id=message.receiver_id,
            content=message.content,
            message_type=message.message_type,
            is_read=message.is_read,
            created_at=message.created_at,
            ai_model=message.ai_model,
            confidence_score=message.confidence_score,
            processing_time_ms=message.processing_time_ms
        )
    except Exception as e:
        logger.error(f"Error sending direct message: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/direct-messages/{user_id}", response_model=List[DirectMessageResponse])
async def get_direct_messages(
    user_id: str,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get direct messages between two users"""
    try:
        chat_service = ChatService(db)
        messages = chat_service.get_direct_messages(current_user.id, user_id, limit, offset)
        
        response_messages = []
        for message in messages:
            response_messages.append(DirectMessageResponse(
                id=message.id,
                sender_id=message.sender_id,
                receiver_id=message.receiver_id,
                content=message.content,
                message_type=message.message_type,
                is_read=message.is_read,
                created_at=message.created_at,
                ai_model=message.ai_model,
                confidence_score=message.confidence_score,
                processing_time_ms=message.processing_time_ms
            ))
        
        return response_messages
    except Exception as e:
        logger.error(f"Error getting direct messages: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/direct-messages/unread/count")
async def get_unread_dm_count(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get count of unread direct messages"""
    try:
        chat_service = ChatService(db)
        return chat_service.get_unread_dm_count(current_user.id)
    except Exception as e:
        logger.error(f"Error getting unread DM count: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# User Status Endpoints
@router.post("/status")
async def update_status(
    status_update: StatusUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Update user status"""
    try:
        chat_service = ChatService(db)
        user_status = chat_service.update_user_status(current_user.id, status_update.status)
        
        # Broadcast status update
        await manager.broadcast_to_channel(
            json.dumps({
                "type": "user_status_update",
                "user_id": current_user.id,
                "status": status_update.status
            }),
            0  # Broadcast to all users
        )
        
        return {"message": "Status updated successfully"}
    except Exception as e:
        logger.error(f"Error updating status: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/status/online", response_model=List[UserStatusResponse])
async def get_online_users(
    db: Session = Depends(get_db)
):
    """Get all online users"""
    try:
        chat_service = ChatService(db)
        online_users = chat_service.get_online_users()
        
        response_users = []
        for user in online_users:
            response_users.append(UserStatusResponse(
                user_id=user.user_id,
                status=user.status,
                last_seen=user.last_seen
            ))
        
        return response_users
    except Exception as e:
        logger.error(f"Error getting online users: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/status/{user_id}", response_model=UserStatusResponse)
async def get_user_status(
    user_id: str,
    db: Session = Depends(get_db)
):
    """Get status of a specific user"""
    try:
        chat_service = ChatService(db)
        user_status = chat_service.get_user_status(user_id)
        
        if user_status:
            return UserStatusResponse(
                user_id=user_status.user_id,
                status=user_status.status,
                last_seen=user_status.last_seen
            )
        else:
            raise HTTPException(status_code=404, detail="User status not found")
    except Exception as e:
        logger.error(f"Error getting user status: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# Reaction Endpoints
@router.post("/messages/{message_id}/reactions")
async def add_reaction(
    message_id: int,
    reaction_data: ReactionCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Add a reaction to a message"""
    try:
        chat_service = ChatService(db)
        reaction = chat_service.add_reaction(message_id, current_user.id, reaction_data.emoji)
        
        return {"message": "Reaction added successfully"}
    except Exception as e:
        logger.error(f"Error adding reaction: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/messages/{message_id}/reactions/{emoji}")
async def remove_reaction(
    message_id: int,
    emoji: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Remove a reaction from a message"""
    try:
        chat_service = ChatService(db)
        success = chat_service.remove_reaction(message_id, current_user.id, emoji)
        
        if success:
            return {"message": "Reaction removed successfully"}
        else:
            raise HTTPException(status_code=404, detail="Reaction not found")
    except Exception as e:
        logger.error(f"Error removing reaction: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# AI Conversation Endpoints
@router.post("/conversations", response_model=ConversationSessionResponse)
async def create_conversation_session(
    session_data: ConversationSessionCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Create a new conversation session"""
    try:
        chat_service = ChatService(db)
        session = chat_service.create_conversation_session(
            user_id=current_user.id,
            assistant_type=session_data.assistant_type,
            context_data=session_data.context_data
        )
        
        return ConversationSessionResponse(
            session_id=session.session_id,
            user_id=session.user_id,
            assistant_type=session.assistant_type,
            context_data=session.context_data,
            created_at=session.created_at,
            is_active=session.is_active
        )
    except Exception as e:
        logger.error(f"Error creating conversation session: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/conversations/{session_id}/messages", response_model=AIResponse)
async def send_conversation_message(
    session_id: str,
    message_data: ConversationMessageCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Send a message to an AI conversation"""
    try:
        chat_service = ChatService(db)
        
        # Get session to determine assistant type
        session = chat_service.get_conversation_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail="Conversation session not found")
        
        # Process with AI
        response = await chat_service.process_ai_message(
            user_id=current_user.id,
            session_id=session_id,
            message=message_data.content,
            assistant_type=session.assistant_type
        )
        
        return AIResponse(
            content=response["content"],
            confidence_score=response.get("confidence_score"),
            processing_time_ms=response.get("processing_time_ms"),
            message_metadata=response.get("metadata"),
            suggested_actions=response.get("suggested_actions"),
            follow_up_questions=response.get("follow_up_questions")
        )
    except Exception as e:
        logger.error(f"Error sending conversation message: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/conversations/{session_id}/messages", response_model=List[ConversationMessageResponse])
async def get_conversation_messages(
    session_id: str,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get messages from a conversation session"""
    try:
        chat_service = ChatService(db)
        messages = chat_service.get_conversation_messages(session_id, limit, offset)
        
        response_messages = []
        for message in messages:
            response_messages.append(ConversationMessageResponse(
                id=message.id,
                session_id=message.session_id,
                user_id=message.user_id,
                message_type=message.message_type,
                content=message.content,
                ai_model=message.ai_model,
                confidence_score=message.confidence_score,
                processing_time_ms=message.processing_time_ms,
                created_at=message.created_at
            ))
        
        return response_messages
    except Exception as e:
        logger.error(f"Error getting conversation messages: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/conversations/{session_id}")
async def close_conversation_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Close a conversation session"""
    try:
        chat_service = ChatService(db)
        success = chat_service.close_conversation_session(session_id)
        
        if success:
            return {"message": "Conversation session closed successfully"}
        else:
            raise HTTPException(status_code=404, detail="Conversation session not found")
    except Exception as e:
        logger.error(f"Error closing conversation session: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# Search Endpoints
@router.get("/search")
async def search_messages(
    query: str,
    limit: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Search messages"""
    try:
        chat_service = ChatService(db)
        messages = chat_service.search_messages(query, current_user.id, limit)
        
        response_messages = []
        for message in messages:
            response_messages.append(MessageResponse(
                id=message.id,
                channel_id=message.channel_id,
                sender_id=message.sender_id,
                sender_name=message.sender_name,
                content=message.content,
                message_type=message.message_type,
                is_edited=message.is_edited,
                created_at=message.created_at,
                reactions=message.reactions,
                ai_model=message.ai_model,
                confidence_score=message.confidence_score,
                processing_time_ms=message.processing_time_ms
            ))
        
        return response_messages
    except Exception as e:
        logger.error(f"Error searching messages: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# Activity Endpoints
@router.get("/activity/recent")
async def get_recent_activity(
    limit: int = Query(10, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get recent activity for the current user"""
    try:
        chat_service = ChatService(db)
        activity = chat_service.get_recent_activity(current_user.id, limit)
        return activity
    except Exception as e:
        logger.error(f"Error getting recent activity: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# WebSocket Endpoint
@router.websocket("/ws/{user_id}")
async def websocket_endpoint(
    websocket: WebSocket, 
    user_id: str, 
    db: Session = Depends(get_db)
):
    """WebSocket endpoint for real-time chat"""
    try:
        await manager.connect(websocket, user_id)
        
        # Update user status to online
        chat_service = ChatService(db)
        chat_service.update_user_status(user_id, "online")
        
        # Broadcast user online status
        await manager.broadcast_to_channel(
            json.dumps({
                "type": "user_status_update",
                "user_id": user_id,
                "status": "online"
            }),
            0  # Broadcast to all users
        )
        
        try:
            while True:
                data = await websocket.receive_text()
                message_data = json.loads(data)
                
                # Handle different message types
                if message_data["type"] == "subscribe_channel":
                    manager.subscribe_to_channel(user_id, message_data["channel_id"])
                elif message_data["type"] == "unsubscribe_channel":
                    manager.unsubscribe_from_channel(user_id, message_data["channel_id"])
                elif message_data["type"] == "ping":
                    await websocket.send_text(json.dumps({"type": "pong"}))
                
        except WebSocketDisconnect:
            manager.disconnect(user_id)
            
            # Update user status to offline
            chat_service.update_user_status(user_id, "offline")
            
            # Broadcast user offline status
            await manager.broadcast_to_channel(
                json.dumps({
                    "type": "user_status_update",
                    "user_id": user_id,
                    "status": "offline"
                }),
                0  # Broadcast to all users
            )
            
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        if user_id in manager.active_connections:
            manager.disconnect(user_id)


# Test Endpoints
@router.post("/test")
async def test_chat_endpoint(request: Dict[str, Any]):
    """Test endpoint for chat functionality"""
    return {
        "message": "Chat endpoint is working",
        "request": request,
        "timestamp": datetime.utcnow().isoformat()
    }


@router.post("/message")
async def process_chat_message(
    request: Dict[str, Any], 
    db: Session = Depends(get_db)
):
    """Process a chat message with AI (for testing)"""
    try:
        chat_service = ChatService(db)
        
        # Create a test session
        session_id = str(uuid.uuid4())
        session = chat_service.create_conversation_session(
            user_id=request.get("user_id", "test_user"),
            assistant_type=request.get("assistant_type", "general")
        )
        
        # Process message
        response = await chat_service.process_ai_message(
            user_id=request.get("user_id", "test_user"),
            session_id=session.session_id,
            message=request.get("message", "Hello"),
            assistant_type=request.get("assistant_type", "general")
        )
        
        return {
            "session_id": session.session_id,
            "response": response,
            "timestamp": datetime.utcnow().isoformat()
        }
    except Exception as e:
        logger.error(f"Error processing chat message: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/message/stream")
async def stream_chat_response(
    request: Dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Stream chat response (for real-time AI responses)"""
    try:
        chat_service = ChatService(db)
        
        async def generate_response():
            # Create session
            session = chat_service.create_conversation_session(
                user_id=current_user.id,
                assistant_type=request.get("assistant_type", "general")
            )
            
            # Process message
            response = await chat_service.process_ai_message(
                user_id=current_user.id,
                session_id=session.session_id,
                message=request.get("message", ""),
                assistant_type=request.get("assistant_type", "general")
            )
            
            # Stream response
            content = response["content"]
            chunk_size = 50
            
            for i in range(0, len(content), chunk_size):
                chunk = content[i:i + chunk_size]
                yield f"data: {json.dumps({'chunk': chunk, 'done': False})}\n\n"
                await asyncio.sleep(0.1)  # Simulate streaming
            
            yield f"data: {json.dumps({'chunk': '', 'done': True, 'response': response})}\n\n"
        
        return StreamingResponse(
            generate_response(),
            media_type="text/plain"
        )
    except Exception as e:
        logger.error(f"Error streaming chat response: {e}")
        raise HTTPException(status_code=500, detail=str(e)) 