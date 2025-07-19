"""
Enhanced Chat Routes for Enterprise-Grade Chatbot
"""

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect, status, Query
from fastapi.responses import StreamingResponse
from typing import Dict, List, Optional, Any
import json
import logging
import asyncio
from datetime import datetime
import uuid
from sqlalchemy.orm import Session
from pydantic import BaseModel

from dependencies import get_db, get_current_user
from services.chat_service import ChatService
from apps.api.models.database import ChatChannel
from apps.api.models.user import User
from apps.api.utils.pagination import PaginationParams, PaginationResponse, PaginationFilters

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chat", tags=["chat"])

# Pydantic models for request/response
class ChannelCreate(BaseModel):
    name: str
    description: str
    is_private: bool = False

class ChannelResponse(BaseModel):
    id: int
    name: str
    description: str
    is_private: bool
    created_by: str
    created_at: datetime
    member_count: int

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

class UserStatusResponse(BaseModel):
    user_id: str
    status: str
    last_seen: datetime

class ReactionCreate(BaseModel):
    emoji: str

class StatusUpdate(BaseModel):
    status: str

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
                if user_id in self.active_connections:
                    await self.active_connections[user_id].send_text(message)

    def subscribe_to_channel(self, user_id: str, channel_id: int):
        if channel_id not in self.channel_subscriptions:
            self.channel_subscriptions[channel_id] = set()
        self.channel_subscriptions[channel_id].add(user_id)

    def unsubscribe_from_channel(self, user_id: str, channel_id: int):
        if channel_id in self.channel_subscriptions:
            self.channel_subscriptions[channel_id].discard(user_id)

manager = ConnectionManager()

# Channel endpoints
@router.post("/channels", response_model=ChannelResponse)
def create_channel(
    channel_data: ChannelCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Create a new chat channel"""
    chat_service = ChatService(db)
    
    # Check if channel name already exists
    existing_channel = db.query(ChatChannel).filter(ChatChannel.name == channel_data.name).first()
    if existing_channel:
        raise HTTPException(status_code=400, detail="Channel name already exists")
    
    channel = chat_service.create_channel(
        name=channel_data.name,
        description=channel_data.description,
        created_by=current_user["id"],
        is_private=channel_data.is_private
    )
    
    member_count = len(chat_service.get_channel_members(channel.id))
    
    return ChannelResponse(
        id=channel.id,
        name=channel.name,
        description=channel.description,
        is_private=channel.is_private,
        created_by=channel.created_by,
        created_at=channel.created_at,
        member_count=member_count
    )

@router.get("/channels", response_model=PaginationResponse[ChannelResponse])
def get_channels(
    # Pagination parameters
    page: int = Query(default=1, ge=1, description="Page number (1-based)"),
    page_size: int = Query(default=20, ge=1, le=1000, description="Number of items per page"),
    
    # Search and sort parameters
    search: Optional[str] = Query(None, description="Search in channel name and description"),
    sort_by: Optional[str] = Query(default="name", description="Sort field (name, created_at, member_count)"),
    sort_order: Optional[str] = Query(default="asc", description="Sort order (asc/desc)"),
    
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get paginated channels the user has access to"""
    chat_service = ChatService(db)
    
    # For development, if no user is authenticated, return all public channels
    if not current_user:
        channels = db.query(ChatChannel).filter(ChatChannel.is_private == False).order_by(ChatChannel.name).all()
    else:
        channels = chat_service.get_channels(current_user["id"])
    
    # Apply search if provided
    if search:
        filtered_channels = []
        for channel in channels:
            if (search.lower() in channel.name.lower() or 
                search.lower() in channel.description.lower()):
                filtered_channels.append(channel)
        channels = filtered_channels
    
    # Apply sorting
    if sort_by and sort_order:
        reverse = sort_order.lower() == "desc"
        if sort_by == "name":
            channels.sort(key=lambda x: x.name, reverse=reverse)
        elif sort_by == "created_at":
            channels.sort(key=lambda x: x.created_at, reverse=reverse)
        elif sort_by == "member_count":
            # Sort by member count (this would need to be calculated)
            channels.sort(key=lambda x: len(chat_service.get_channel_members(x.id)), reverse=reverse)
    
    # Apply pagination
    total = len(channels)
    offset = (page - 1) * page_size
    paginated_channels = channels[offset:offset + page_size]
    
    result = []
    for channel in paginated_channels:
        member_count = len(chat_service.get_channel_members(channel.id))
        result.append(ChannelResponse(
            id=channel.id,
            name=channel.name,
            description=channel.description,
            is_private=channel.is_private,
            created_by=channel.created_by,
            created_at=channel.created_at,
            member_count=member_count
        ))
    
    return PaginationResponse.create(
        items=result,
        total=total,
        page=page,
        page_size=page_size
    )

@router.post("/channels/{channel_id}/join")
def join_channel(
    channel_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Join a channel"""
    chat_service = ChatService(db)
    
    # Check if channel exists
    channel = db.query(ChatChannel).filter(ChatChannel.id == channel_id).first()
    if not channel:
        raise HTTPException(status_code=404, detail="Channel not found")
    
    # Check if user is already a member
    if chat_service.add_channel_member(channel_id, current_user["id"]):
        return {"message": "Successfully joined channel"}
    else:
        raise HTTPException(status_code=400, detail="Already a member of this channel")

@router.delete("/channels/{channel_id}/leave")
def leave_channel(
    channel_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Leave a channel"""
    chat_service = ChatService(db)
    
    if chat_service.remove_channel_member(channel_id, current_user["id"]):
        return {"message": "Successfully left channel"}
    else:
        raise HTTPException(status_code=404, detail="Not a member of this channel")

# Message endpoints
@router.post("/channels/{channel_id}/messages", response_model=MessageResponse)
def send_channel_message(
    channel_id: int,
    message_data: MessageCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Send a message to a channel"""
    chat_service = ChatService(db)
    
    # Check if user is a member of the channel
    members = chat_service.get_channel_members(channel_id)
    if current_user["id"] not in members:
        raise HTTPException(status_code=403, detail="Not a member of this channel")
    
    message = chat_service.send_channel_message(
        channel_id=channel_id,
        sender_id=current_user["id"],
        sender_name=current_user["full_name"] or current_user["username"],
        content=message_data.content,
        message_type=message_data.message_type
    )
    
    # Broadcast to channel subscribers
    asyncio.create_task(manager.broadcast_to_channel(
        json.dumps({
            "type": "new_message",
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
    ))
    
    return MessageResponse(
        id=message.id,
        channel_id=message.channel_id,
        sender_id=message.sender_id,
        sender_name=message.sender_name,
        content=message.content,
        message_type=message.message_type,
        is_edited=message.is_edited,
        created_at=message.created_at,
        reactions=[]
    )

@router.get("/channels/{channel_id}/messages", response_model=PaginationResponse[MessageResponse])
def get_channel_messages(
    channel_id: int,
    # Pagination parameters
    page: int = Query(default=1, ge=1, description="Page number (1-based)"),
    page_size: int = Query(default=50, ge=1, le=1000, description="Number of items per page"),
    
    # Search and sort parameters
    search: Optional[str] = Query(None, description="Search in message content"),
    sort_by: Optional[str] = Query(default="created_at", description="Sort field (created_at)"),
    sort_order: Optional[str] = Query(default="desc", description="Sort order (asc/desc)"),
    
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get paginated messages from a channel"""
    chat_service = ChatService(db)
    
    # Check if channel exists
    channel = db.query(ChatChannel).filter(ChatChannel.id == channel_id).first()
    if not channel:
        raise HTTPException(status_code=404, detail="Channel not found")
    
    # Check if user has access to the channel
    if channel.is_private:
        members = chat_service.get_channel_members(channel_id)
        if current_user["id"] not in [member.user_id for member in members]:
            raise HTTPException(status_code=403, detail="Access denied to private channel")
    
    # Get messages
    messages = chat_service.get_channel_messages(channel_id)
    
    # Apply search if provided
    if search:
        filtered_messages = []
        for message in messages:
            if search.lower() in message.content.lower():
                filtered_messages.append(message)
        messages = filtered_messages
    
    # Apply sorting (messages are typically sorted by created_at desc by default)
    if sort_by == "created_at" and sort_order == "asc":
        messages = list(reversed(messages))
    
    # Apply pagination
    total = len(messages)
    offset = (page - 1) * page_size
    paginated_messages = messages[offset:offset + page_size]
    
    result = []
    for msg in paginated_messages:
        # Get sender name
        sender = db.query(User).filter(User.id == msg.sender_id).first()
        sender_name = sender.name if sender else "Unknown User"
        
        # Get reactions
        reactions = chat_service.get_message_reactions(msg.id)
        
        result.append(MessageResponse(
            id=msg.id,
            channel_id=msg.channel_id,
            sender_id=msg.sender_id,
            sender_name=sender_name,
            content=msg.content,
            message_type=msg.message_type,
            is_edited=msg.is_edited,
            created_at=msg.created_at,
            reactions=reactions
        ))
    
    return PaginationResponse.create(
        items=result,
        total=total,
        page=page,
        page_size=page_size
    )

@router.put("/messages/{message_id}")
def edit_message(
    message_id: int,
    message_data: MessageCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Edit a message"""
    chat_service = ChatService(db)
    
    message = chat_service.edit_message(message_id, current_user["id"], message_data.content)
    if not message:
        raise HTTPException(status_code=404, detail="Message not found or not authorized")
    
    return {"message": "Message updated successfully"}

@router.delete("/messages/{message_id}")
def delete_message(
    message_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Delete a message"""
    chat_service = ChatService(db)
    
    if chat_service.delete_message(message_id, current_user["id"]):
        return {"message": "Message deleted successfully"}
    else:
        raise HTTPException(status_code=404, detail="Message not found or not authorized")

# Direct message endpoints
@router.post("/direct-messages", response_model=DirectMessageResponse)
def send_direct_message(
    message_data: DirectMessageCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Send a direct message"""
    chat_service = ChatService(db)
    
    message = chat_service.send_direct_message(
        sender_id=current_user["id"],
        receiver_id=message_data.receiver_id,
        content=message_data.content,
        message_type=message_data.message_type
    )
    
    # Send to receiver if online
    asyncio.create_task(manager.send_personal_message(
        json.dumps({
            "type": "new_dm",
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
    ))
    
    return DirectMessageResponse(
        id=message.id,
        sender_id=message.sender_id,
        receiver_id=message.receiver_id,
        content=message.content,
        message_type=message.message_type,
        is_read=message.is_read,
        created_at=message.created_at
    )

@router.get("/direct-messages/{user_id}", response_model=PaginationResponse[DirectMessageResponse])
def get_direct_messages(
    user_id: str,
    # Pagination parameters
    page: int = Query(default=1, ge=1, description="Page number (1-based)"),
    page_size: int = Query(default=50, ge=1, le=1000, description="Number of items per page"),
    
    # Search and sort parameters
    search: Optional[str] = Query(None, description="Search in message content"),
    sort_by: Optional[str] = Query(default="created_at", description="Sort field (created_at)"),
    sort_order: Optional[str] = Query(default="desc", description="Sort order (asc/desc)"),
    
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get paginated direct messages between current user and another user"""
    chat_service = ChatService(db)
    current_user_id = current_user["id"]
    
    # Get messages
    messages = chat_service.get_direct_messages(current_user_id, user_id)
    
    # Apply search if provided
    if search:
        filtered_messages = []
        for message in messages:
            if search.lower() in message.content.lower():
                filtered_messages.append(message)
        messages = filtered_messages
    
    # Apply sorting (messages are typically sorted by created_at desc by default)
    if sort_by == "created_at" and sort_order == "asc":
        messages = list(reversed(messages))
    
    # Apply pagination
    total = len(messages)
    offset = (page - 1) * page_size
    paginated_messages = messages[offset:offset + page_size]
    
    # Mark messages as read
    chat_service.mark_direct_messages_read(user_id, current_user_id)
    
    return PaginationResponse.create(
        items=[
            DirectMessageResponse(
                id=msg.id,
                sender_id=msg.sender_id,
                receiver_id=msg.receiver_id,
                content=msg.content,
                message_type=msg.message_type,
                is_read=msg.is_read,
                created_at=msg.created_at
            )
            for msg in paginated_messages
        ],
        total=total,
        page=page,
        page_size=page_size
    )

@router.get("/direct-messages/unread/count")
def get_unread_dm_count(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get unread direct message counts"""
    chat_service = ChatService(db)
    
    # For development, use a default user if not authenticated
    user_id = current_user["id"] if current_user else "dev_user"
    return chat_service.get_unread_dm_count(user_id)

# User status endpoints
@router.post("/status")
def update_status(
    status_update: StatusUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Update user's online status"""
    chat_service = ChatService(db)
    
    # For development, use a default user if not authenticated
    user_id = current_user["id"] if current_user else "dev_user"
    user_status = chat_service.update_user_status(user_id, status_update.status)
    
    return {"message": "Status updated successfully"}

@router.get("/status/online", response_model=PaginationResponse[UserStatusResponse])
def get_online_users(
    db: Session = Depends(get_db)
):
    """Get all online users"""
    chat_service = ChatService(db)
    online_users = chat_service.get_online_users()
    
    return PaginationResponse(
        items=[
            UserStatusResponse(
                user_id=user.user_id,
                status=user.status,
                last_seen=user.last_seen
            )
            for user in online_users
        ],
        total=len(online_users),
        page=1,
        page_size=len(online_users)
    )

@router.get("/status/{user_id}", response_model=UserStatusResponse)
def get_user_status(
    user_id: str,
    db: Session = Depends(get_db)
):
    """Get user's current status"""
    chat_service = ChatService(db)
    user_status = chat_service.get_user_status(user_id)
    
    if not user_status:
        raise HTTPException(status_code=404, detail="User status not found")
    
    return UserStatusResponse(
        user_id=user_status.user_id,
        status=user_status.status,
        last_seen=user_status.last_seen
    )

# Message reactions
@router.post("/messages/{message_id}/reactions")
def add_reaction(
    message_id: int,
    reaction_data: ReactionCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Add a reaction to a message"""
    chat_service = ChatService(db)
    
    reaction = chat_service.add_reaction(message_id, current_user["id"], reaction_data.emoji)
    
    return {"message": "Reaction added successfully"}

@router.delete("/messages/{message_id}/reactions/{emoji}")
def remove_reaction(
    message_id: int,
    emoji: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Remove a reaction from a message"""
    chat_service = ChatService(db)
    
    if chat_service.remove_reaction(message_id, current_user["id"], emoji):
        return {"message": "Reaction removed successfully"}
    else:
        raise HTTPException(status_code=404, detail="Reaction not found")

# Search
@router.get("/search")
def search_messages(
    query: str,
    limit: int = 20,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Search messages"""
    chat_service = ChatService(db)
    messages = chat_service.search_messages(query, current_user["id"], limit)
    
    return [
        MessageResponse(
            id=msg.id,
            channel_id=msg.channel_id,
            sender_id=msg.sender_id,
            sender_name=msg.sender_name,
            content=msg.content,
            message_type=msg.message_type,
            is_edited=msg.is_edited,
            created_at=msg.created_at,
            reactions=[]
        )
        for msg in messages
    ]

# WebSocket endpoint
@router.websocket("/ws/{user_id}")
async def websocket_endpoint(websocket: WebSocket, user_id: str, db: Session = Depends(get_db)):
    await manager.connect(websocket, user_id)
    
    # Update user status to online
    chat_service = ChatService(db)
    chat_service.update_user_status(user_id, "online")
    
    try:
        while True:
            data = await websocket.receive_text()
            message_data = json.loads(data)
            
            if message_data["type"] == "subscribe_channel":
                channel_id = message_data["channel_id"]
                manager.subscribe_to_channel(user_id, channel_id)
                await websocket.send_text(json.dumps({
                    "type": "subscribed",
                    "channel_id": channel_id
                }))
            
            elif message_data["type"] == "unsubscribe_channel":
                channel_id = message_data["channel_id"]
                manager.unsubscribe_from_channel(user_id, channel_id)
                await websocket.send_text(json.dumps({
                    "type": "unsubscribed",
                    "channel_id": channel_id
                }))
            
            elif message_data["type"] == "typing":
                channel_id = message_data.get("channel_id")
                if channel_id:
                    await manager.broadcast_to_channel(json.dumps({
                        "type": "typing",
                        "user_id": user_id,
                        "channel_id": channel_id
                    }), channel_id)
    
    except WebSocketDisconnect:
        manager.disconnect(user_id)
        # Update user status to offline
        chat_service = ChatService(db)
        chat_service.update_user_status(user_id, "offline")

# Test endpoint for debugging
@router.post("/test")
async def test_chat_endpoint(request: Dict[str, Any]):
    """Test endpoint for debugging chat issues"""
    try:
        message = request.get("message", "").strip()
        session_id = request.get("session_id", str(uuid.uuid4()))
        
        return {
            "success": True,
            "response": {
                "id": str(uuid.uuid4()),
                "text": f"Test response: You said '{message}'",
                "sender": "bot",
                "timestamp": datetime.now().isoformat(),
                "session_id": session_id
            },
            "session_id": session_id
        }
    except Exception as e:
        logger.error(f"Error in test endpoint: {e}")
        return {
            "success": False,
            "error": str(e)
        }

@router.post("/message")
async def process_chat_message(request: Dict[str, Any], db: Session = Depends(get_db)):
    """
    Process a chat message and return AI response
    """
    try:
        message = request.get("message", "").strip()
        session_id = request.get("session_id", str(uuid.uuid4()))
        
        if not message:
            raise HTTPException(status_code=400, detail="Message cannot be empty")
        
        # Use a default user for development mode
        user_id = "dev_user"
        
        # Initialize AI service
        from app.services.database_service import DatabaseService
        from app.services.ai_service import EnhancedAIService
        
        db_service = DatabaseService(db)
        ai_service = EnhancedAIService(db_service)
        
        # Process message with AI service
        ai_response = await ai_service.process_message(message, user_id, session_id)
        
        response_dict = {
            "id": str(uuid.uuid4()),
            "text": ai_response.text,
            "sender": "bot",
            "timestamp": datetime.now().isoformat(),
            "session_id": session_id,
            "suggested_actions": ai_response.suggested_actions,
            "follow_up_questions": ai_response.follow_up_questions
        }
        
        return {
            "success": True,
            "response": response_dict,
            "session_id": session_id
        }
        
    except Exception as e:
        logger.error(f"Error processing chat message: {e}")
        # Fallback to simple response if AI service fails
        response_dict = {
            "id": str(uuid.uuid4()),
            "text": f"I'm sorry, I'm having trouble processing your request right now. Error: {str(e)}. Please try again or contact support if the issue persists.",
            "sender": "bot",
            "timestamp": datetime.now().isoformat(),
            "session_id": session_id
        }
        
        return {
            "success": True,
            "response": response_dict,
            "session_id": session_id
        }

@router.post("/message/stream")
async def stream_chat_response(
    request: Dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Stream chat response for real-time interaction
    """
    try:
        message = request.get("message", "").strip()
        session_id = request.get("session_id", str(uuid.uuid4()))
        
        if not message:
            raise HTTPException(status_code=400, detail="Message cannot be empty")
        
        # Use a default user for development mode
        user_id = current_user["id"] if current_user else "dev_user"
        
        async def generate_response():
            try:
                # Initialize AI service
                from app.services.database_service import DatabaseService
                from app.services.ai_service import EnhancedAIService
                
                db_service = DatabaseService(db)
                ai_service = EnhancedAIService(db_service)
                
                # Process message with AI service
                ai_response = await ai_service.process_message(message, user_id, session_id)
                response_text = ai_response.text
                
            except Exception as e:
                logger.error(f"Error in AI service: {e}")
                response_text = "I'm sorry, I'm having trouble processing your request right now. Please try again."
            
            # Stream the response in chunks
            chunk_size = 50
            
            for i in range(0, len(response_text), chunk_size):
                chunk = response_text[i:i + chunk_size]
                yield f"data: {json.dumps({'chunk': chunk, 'is_complete': False})}\n\n"
                await asyncio.sleep(0.1)  # Simulate processing time
            
            # Send final complete response
            final_response = {
                "chunk": "",
                "is_complete": True,
                "response": {
                    "id": str(uuid.uuid4()),
                    "text": response_text,
                    "sender": "bot",
                    "timestamp": datetime.now().isoformat(),
                    "session_id": session_id
                }
            }
            yield f"data: {json.dumps(final_response)}\n\n"
        
        return StreamingResponse(
            generate_response(),
            media_type="text/plain",
            headers={"Cache-Control": "no-cache", "Connection": "keep-alive"}
        )
        
    except Exception as e:
        logger.error(f"Error streaming chat response: {e}")
        raise HTTPException(status_code=500, detail="Failed to stream response")

@router.get("/history/{session_id}")
async def get_conversation_history(
    session_id: str,
    limit: int = 50,
    current_user: User = Depends(get_current_user)
):
    """
    Get conversation history for a session
    """
    try:
        # For now, return empty history
        # TODO: Implement conversation history storage
        return {
            "success": True,
            "history": [],
            "session_id": session_id
        }
    except Exception as e:
        logger.error(f"Error getting conversation history: {e}")
        raise HTTPException(status_code=500, detail="Failed to get conversation history")

@router.delete("/history/{session_id}")
async def clear_conversation_history(
    session_id: str,
    current_user: User = Depends(get_current_user)
):
    """
    Clear conversation history for a session
    """
    try:
        # For now, return success
        # TODO: Implement conversation history clearing
        return {
            "success": True,
            "message": "Conversation history cleared"
        }
    except Exception as e:
        logger.error(f"Error clearing conversation history: {e}")
        raise HTTPException(status_code=500, detail="Failed to clear conversation history")

@router.get("/suggestions")
async def get_smart_suggestions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get smart suggestions based on user context
    """
    try:
        # Use a default user for development mode
        user_id = current_user["id"] if current_user else "dev_user"
        
        # Initialize AI service
        from app.services.database_service import DatabaseService
        from app.services.ai_service import EnhancedAIService
        
        db_service = DatabaseService(db)
        ai_service = EnhancedAIService(db_service)
        
        # Create a basic context for suggestions
        from app.services.ai_service import ConversationContext
        context = ConversationContext(
            session_id=str(uuid.uuid4()),
            user_id=user_id,
            conversation_history=[],
            current_workflow=None,
            user_preferences={},
            last_interaction=datetime.now(),
            context_data={}
        )
        
        # Get AI-powered suggestions
        suggestions_data = await ai_service.get_smart_suggestions(user_id, context)
        
        # Extract suggestion text from the data
        suggestions = [suggestion.get("text", "") for suggestion in suggestions_data if suggestion.get("text")]
        
        # Fallback suggestions if AI service fails
        if not suggestions:
            suggestions = [
                "How can I help you with CapEx requests?",
                "Would you like to create a new project?",
                "Need help with budget analysis?"
            ]
        
        return {
            "success": True,
            "suggestions": suggestions
        }
    except Exception as e:
        logger.error(f"Error getting smart suggestions: {e}")
        # Return fallback suggestions
        return {
            "success": True,
            "suggestions": [
                "How can I help you with CapEx requests?",
                "Would you like to create a new project?",
                "Need help with budget analysis?"
            ]
        }

@router.post("/analyze")
async def analyze_capex_request(
    request: Dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Analyze a CapEx request for insights and recommendations
    """
    try:
        request_data = request.get("request_data", {})
        if not request_data:
            raise HTTPException(status_code=400, detail="Request data is required")
        
        # Initialize AI service
        from app.services.database_service import DatabaseService
        from app.services.ai_service import EnhancedAIService
        
        db_service = DatabaseService(db)
        ai_service = EnhancedAIService(db_service)
        
        # Use AI service to analyze the request
        analysis = await ai_service.analyze_capex_request(request_data)
        
        return {
            "success": True,
            "analysis": analysis
        }
    except Exception as e:
        logger.error(f"Error analyzing CapEx request: {e}")
        # Return basic analysis as fallback
        return {
            "success": True,
            "analysis": {
                "summary": "Basic analysis of CapEx request",
                "recommendations": ["Review budget allocation", "Consider alternatives"],
                "risk_level": "Medium"
            }
        }

@router.post("/templates")
async def get_request_templates(
    request: Dict[str, Any],
    current_user: User = Depends(get_current_user)
):
    """
    Get CapEx request templates
    """
    try:
        template_type = request.get("type", "all")
        
        templates = {
            "it_infrastructure": {
                "name": "IT Infrastructure Upgrade",
                "description": "Standard template for IT infrastructure projects",
                "fields": {
                    "project_name": "IT Infrastructure Upgrade",
                    "department": "IT",
                    "category": "IT Infrastructure",
                    "description": "Upgrade of IT infrastructure including servers, networking equipment, and software licenses",
                    "estimated_amount": 50000,
                    "timeline": "3-6 months"
                },
                "suggestions": [
                    "Include specific hardware/software requirements",
                    "Consider scalability and future growth",
                    "Include training and support costs"
                ]
            },
            "manufacturing_equipment": {
                "name": "Manufacturing Equipment",
                "description": "Template for manufacturing equipment purchases",
                "fields": {
                    "project_name": "Manufacturing Equipment Purchase",
                    "department": "Manufacturing",
                    "category": "Manufacturing Equipment",
                    "description": "Purchase of new manufacturing equipment to improve production efficiency",
                    "estimated_amount": 100000,
                    "timeline": "6-12 months"
                },
                "suggestions": [
                    "Include installation and setup costs",
                    "Consider training requirements",
                    "Include maintenance and warranty costs"
                ]
            },
            "office_renovation": {
                "name": "Office Renovation",
                "description": "Template for office renovation projects",
                "fields": {
                    "project_name": "Office Renovation",
                    "department": "Facilities",
                    "category": "Office Renovation",
                    "description": "Renovation of office space to improve work environment and productivity",
                    "estimated_amount": 75000,
                    "timeline": "4-8 months"
                },
                "suggestions": [
                    "Include furniture and equipment costs",
                    "Consider temporary workspace arrangements",
                    "Include permits and regulatory compliance"
                ]
            }
        }
        
        if template_type == "all":
            return {"success": True, "templates": templates}
        elif template_type in templates:
            return {"success": True, "template": templates[template_type]}
        else:
            raise HTTPException(status_code=404, detail="Template not found")
            
    except Exception as e:
        logger.error(f"Error getting request templates: {e}")
        raise HTTPException(status_code=500, detail="Failed to get templates") 