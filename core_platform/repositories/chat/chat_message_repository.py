"""
ChatMessage Repository - Data access layer for chat messages
"""

from typing import Any, Dict, List, Optional
from uuid import UUID
from datetime import datetime

from sqlalchemy import select, and_, desc, func
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.chat.chat_message import ChatMessage, MessageRole
from core_platform.repositories.base_repository import BaseRepository


class ChatMessageRepository(BaseRepository[ChatMessage]):
    """Repository for chat message data operations"""
    
    def __init__(self, session: AsyncSession):
        super().__init__(ChatMessage, session)
    
    async def get_by_session(
        self,
        session_id: UUID,
        limit: Optional[int] = None,
        offset: int = 0
    ) -> List[ChatMessage]:
        """
        Get messages for a chat session.
        
        Args:
            session_id: Chat session ID
            limit: Optional maximum results
            offset: Result offset
            
        Returns:
            List of messages ordered by created_at
        """
        stmt = select(ChatMessage).where(
            ChatMessage.chat_session_id == session_id
        )
        
        stmt = stmt.order_by(ChatMessage.created_at)
        
        if limit:
            stmt = stmt.limit(limit).offset(offset)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def get_latest_messages(
        self,
        session_id: UUID,
        count: int = 10
    ) -> List[ChatMessage]:
        """
        Get the latest N messages for a chat session.
        
        Args:
            session_id: Chat session ID
            count: Number of messages to retrieve
            
        Returns:
            List of latest messages ordered by created_at (oldest first)
        """
        stmt = select(ChatMessage).where(
            ChatMessage.chat_session_id == session_id
        )
        
        stmt = stmt.order_by(desc(ChatMessage.created_at))
        stmt = stmt.limit(count)
        
        result = await self.session.execute(stmt)
        messages = list(result.scalars().all())
        
        # Reverse to get oldest first (chronological order)
        return list(reversed(messages))
    
    async def count_by_session(
        self,
        session_id: UUID
    ) -> int:
        """
        Count messages in a chat session.
        
        Args:
            session_id: Chat session ID
            
        Returns:
            Count of messages
        """
        stmt = select(func.count()).select_from(ChatMessage).where(
            ChatMessage.chat_session_id == session_id
        )
        
        result = await self.session.execute(stmt)
        return result.scalar() or 0
    
    async def bulk_create_messages(
        self,
        messages_data: List[Dict[str, Any]]
    ) -> List[ChatMessage]:
        """
        Create multiple messages in bulk.
        
        Args:
            messages_data: List of message data dictionaries
            
        Returns:
            List of created messages
        """
        messages = [ChatMessage(**data) for data in messages_data]
        self.session.add_all(messages)
        await self.flush()
        return messages

