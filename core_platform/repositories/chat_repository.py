"""
Repository for chat-related database operations.

Handles CRUD operations for chat sessions, messages, and context.
"""

from typing import Optional, List, Dict, Any
from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy import select, and_, or_, desc, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError

from ..entities.chat import ChatSession, ChatMessage, ChatContext, ChatAgentConfig
from ..exceptions import (
    ResourceNotFoundException,
    DuplicateResourceException,
    DatabaseException
)
from ..utils.logging import get_logger

logger = get_logger(__name__)


class ChatRepository:
    """
    Repository for chat-related database operations.
    
    Provides methods for managing chat sessions, messages, and context.
    """
    
    def __init__(self, session: AsyncSession):
        """
        Initialize repository with database session.
        
        Args:
            session: Async database session
        """
        self.session = session
    
    # Session operations
    
    async def create_session(
        self,
        user_id: UUID,
        account_id: Optional[UUID],
        agent_type: str = "general",
        metadata: Optional[Dict[str, Any]] = None
    ) -> ChatSession:
        """
        Create a new chat session.
        
        Args:
            user_id: ID of the user
            account_id: ID of the account
            agent_type: Type of agent for this session
            metadata: Optional metadata
            
        Returns:
            Created chat session
        """
        try:
            chat_session = ChatSession(
                user_id=user_id,
                account_id=account_id,
                agent_type=agent_type,
                status="active",
                last_activity=datetime.now(timezone.utc),
                message_count=0,
                meta_data=metadata
            )
            
            self.session.add(chat_session)
            await self.session.flush()
            
            logger.info(f"Created chat session {chat_session.id} for user {user_id}")
            return chat_session
            
        except IntegrityError as e:
            logger.error(f"Integrity error creating session: {e}")
            raise DuplicateResourceException("Failed to create chat session")
        except Exception as e:
            logger.error(f"Error creating session: {e}")
            raise DatabaseException(f"Failed to create chat session: {str(e)}")
    
    async def get_session(self, session_id: UUID) -> Optional[ChatSession]:
        """
        Get a chat session by ID.
        
        Args:
            session_id: ID of the session
            
        Returns:
            Chat session or None
        """
        try:
            query = select(ChatSession).where(ChatSession.id == session_id)
            result = await self.session.execute(query)
            return result.scalar_one_or_none()
            
        except Exception as e:
            logger.error(f"Error getting session: {e}")
            raise DatabaseException(f"Failed to get session: {str(e)}")
    
    async def get_user_sessions(
        self,
        user_id: UUID,
        agent_type: Optional[str] = None,
        status: Optional[str] = None,
        limit: int = 10,
        offset: int = 0
    ) -> List[ChatSession]:
        """
        Get chat sessions for a user.
        
        Args:
            user_id: ID of the user
            agent_type: Optional filter by agent type
            status: Optional filter by status
            limit: Maximum number of sessions
            offset: Offset for pagination
            
        Returns:
            List of chat sessions
        """
        try:
            query = select(ChatSession).where(ChatSession.user_id == user_id)
            
            if agent_type:
                query = query.where(ChatSession.agent_type == agent_type)
            
            if status:
                query = query.where(ChatSession.status == status)
            
            query = query.order_by(desc(ChatSession.last_activity))
            query = query.limit(limit).offset(offset)
            
            result = await self.session.execute(query)
            return result.scalars().all()
            
        except Exception as e:
            logger.error(f"Error getting user sessions: {e}")
            raise DatabaseException(f"Failed to get user sessions: {str(e)}")
    
    async def update_session_activity(
        self,
        session_id: UUID,
        increment_count: int = 1
    ) -> ChatSession:
        """
        Update session last activity and message count.
        
        Args:
            session_id: ID of the session
            increment_count: Number to increment message count by
            
        Returns:
            Updated session
        """
        try:
            session = await self.get_session(session_id)
            if not session:
                raise ResourceNotFoundException(f"Session {session_id} not found")
            
            session.last_activity = datetime.now(timezone.utc)
            session.message_count = (session.message_count or 0) + increment_count
            
            await self.session.flush()
            return session
            
        except ResourceNotFoundException:
            raise
        except Exception as e:
            logger.error(f"Error updating session activity: {e}")
            raise DatabaseException(f"Failed to update session: {str(e)}")
    
    # Message operations
    
    async def create_message(
        self,
        session_id: UUID,
        user_id: UUID,
        role: str,
        content: str,
        agent_type: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> ChatMessage:
        """
        Create a new chat message.
        
        Args:
            session_id: ID of the session
            user_id: ID of the user
            role: Role (user or assistant)
            content: Message content
            agent_type: Type of agent
            metadata: Optional metadata
            
        Returns:
            Created message
        """
        try:
            message = ChatMessage(
                session_id=session_id,
                user_id=user_id,
                role=role,
                content=content,
                agent_type=agent_type,
                meta_data=metadata
            )
            
            self.session.add(message)
            await self.session.flush()
            
            # Update session activity
            await self.update_session_activity(session_id, 1)
            
            logger.debug(f"Created {role} message in session {session_id}")
            return message
            
        except Exception as e:
            logger.error(f"Error creating message: {e}")
            raise DatabaseException(f"Failed to create message: {str(e)}")
    
    async def get_session_messages(
        self,
        session_id: UUID,
        limit: Optional[int] = None,
        offset: int = 0
    ) -> List[ChatMessage]:
        """
        Get messages for a session.
        
        Args:
            session_id: ID of the session
            limit: Optional limit on messages
            offset: Offset for pagination
            
        Returns:
            List of messages
        """
        try:
            query = select(ChatMessage).where(
                ChatMessage.session_id == session_id
            ).order_by(ChatMessage.created_at)
            
            if limit:
                query = query.limit(limit).offset(offset)
            
            result = await self.session.execute(query)
            return result.scalars().all()
            
        except Exception as e:
            logger.error(f"Error getting session messages: {e}")
            raise DatabaseException(f"Failed to get messages: {str(e)}")
    
    async def delete_session_messages(self, session_id: UUID) -> int:
        """
        Delete all messages in a session.
        
        Args:
            session_id: ID of the session
            
        Returns:
            Number of messages deleted
        """
        try:
            messages = await self.get_session_messages(session_id)
            count = len(messages)
            
            for message in messages:
                await self.session.delete(message)
            
            await self.session.flush()
            
            logger.info(f"Deleted {count} messages from session {session_id}")
            return count
            
        except Exception as e:
            logger.error(f"Error deleting messages: {e}")
            raise DatabaseException(f"Failed to delete messages: {str(e)}")
    
    # Context operations
    
    async def create_context(
        self,
        user_id: UUID,
        description: str,
        files: List[Dict[str, Any]],
        agent_type: Optional[str] = None,
        expires_at: Optional[datetime] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> ChatContext:
        """
        Create a new chat context.
        
        Args:
            user_id: ID of the user
            description: Description of the context
            files: List of file details
            agent_type: Target agent type
            expires_at: When context expires
            metadata: Optional metadata
            
        Returns:
            Created context
        """
        try:
            context = ChatContext(
                user_id=user_id,
                description=description,
                files=files,
                agent_type=agent_type,
                status="active",
                expires_at=expires_at,
                meta_data=metadata
            )
            
            self.session.add(context)
            await self.session.flush()
            
            logger.info(f"Created context {context.id} for user {user_id}")
            return context
            
        except Exception as e:
            logger.error(f"Error creating context: {e}")
            raise DatabaseException(f"Failed to create context: {str(e)}")
    
    async def get_context(self, context_id: UUID) -> Optional[ChatContext]:
        """
        Get a chat context by ID.
        
        Args:
            context_id: ID of the context
            
        Returns:
            Chat context or None
        """
        try:
            query = select(ChatContext).where(ChatContext.id == context_id)
            result = await self.session.execute(query)
            return result.scalar_one_or_none()
            
        except Exception as e:
            logger.error(f"Error getting context: {e}")
            raise DatabaseException(f"Failed to get context: {str(e)}")
    
    async def get_user_contexts(
        self,
        user_id: UUID,
        agent_type: Optional[str] = None,
        status: str = "active",
        limit: int = 10
    ) -> List[ChatContext]:
        """
        Get contexts for a user.
        
        Args:
            user_id: ID of the user
            agent_type: Optional filter by agent type
            status: Filter by status
            limit: Maximum number of contexts
            
        Returns:
            List of contexts
        """
        try:
            query = select(ChatContext).where(
                and_(
                    ChatContext.user_id == user_id,
                    ChatContext.status == status
                )
            )
            
            if agent_type:
                query = query.where(ChatContext.agent_type == agent_type)
            
            query = query.order_by(desc(ChatContext.created_at)).limit(limit)
            
            result = await self.session.execute(query)
            return result.scalars().all()
            
        except Exception as e:
            logger.error(f"Error getting user contexts: {e}")
            raise DatabaseException(f"Failed to get contexts: {str(e)}")
    
    # Agent configuration operations
    
    async def get_agent_config(self, agent_id: str) -> Optional[ChatAgentConfig]:
        """
        Get agent configuration.
        
        Args:
            agent_id: ID of the agent
            
        Returns:
            Agent configuration or None
        """
        try:
            query = select(ChatAgentConfig).where(
                ChatAgentConfig.agent_id == agent_id
            )
            result = await self.session.execute(query)
            return result.scalar_one_or_none()
            
        except Exception as e:
            logger.error(f"Error getting agent config: {e}")
            raise DatabaseException(f"Failed to get agent config: {str(e)}")
    
    async def get_active_agents(self) -> List[ChatAgentConfig]:
        """
        Get all active agent configurations.
        
        Returns:
            List of active agent configurations
        """
        try:
            query = select(ChatAgentConfig).where(
                ChatAgentConfig.is_active == True
            ).order_by(ChatAgentConfig.name)
            
            result = await self.session.execute(query)
            return result.scalars().all()
            
        except Exception as e:
            logger.error(f"Error getting active agents: {e}")
            raise DatabaseException(f"Failed to get agents: {str(e)}")
    
    async def create_or_update_agent_config(
        self,
        agent_id: str,
        name: str,
        system_prompt: str,
        description: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 1000,
        capabilities: Optional[List[str]] = None,
        domain: Optional[str] = None,
        requires_permission: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> ChatAgentConfig:
        """
        Create or update agent configuration.
        
        Args:
            agent_id: ID of the agent
            name: Name of the agent
            system_prompt: System prompt for the agent
            description: Optional description
            temperature: Temperature setting
            max_tokens: Max tokens setting
            capabilities: List of capabilities
            domain: Business domain
            requires_permission: Permission required
            metadata: Optional metadata
            
        Returns:
            Agent configuration
        """
        try:
            config = await self.get_agent_config(agent_id)
            
            if config:
                # Update existing
                config.name = name
                config.system_prompt = system_prompt
                config.description = description
                config.temperature = temperature
                config.max_tokens = max_tokens
                config.capabilities = capabilities
                config.domain = domain
                config.requires_permission = requires_permission
                config.metadata = metadata
            else:
                # Create new
                config = ChatAgentConfig(
                    agent_id=agent_id,
                    name=name,
                    description=description,
                    system_prompt=system_prompt,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    capabilities=capabilities,
                    is_active=True,
                    requires_permission=requires_permission,
                    domain=domain,
                    meta_data=metadata
                )
                self.session.add(config)
            
            await self.session.flush()
            
            logger.info(f"Saved agent config for {agent_id}")
            return config
            
        except Exception as e:
            logger.error(f"Error saving agent config: {e}")
            raise DatabaseException(f"Failed to save agent config: {str(e)}")
    
    # Statistics operations
    
    async def get_user_chat_stats(self, user_id: UUID) -> Dict[str, Any]:
        """
        Get chat statistics for a user.
        
        Args:
            user_id: ID of the user
            
        Returns:
            Dictionary with statistics
        """
        try:
            # Count sessions
            session_count_query = select(func.count()).select_from(ChatSession).where(
                ChatSession.user_id == user_id
            )
            session_count = await self.session.scalar(session_count_query)
            
            # Count messages
            message_count_query = select(func.count()).select_from(ChatMessage).where(
                ChatMessage.user_id == user_id
            )
            message_count = await self.session.scalar(message_count_query)
            
            # Get agent usage
            agent_usage_query = select(
                ChatSession.agent_type,
                func.count(ChatSession.id).label("count")
            ).where(
                ChatSession.user_id == user_id
            ).group_by(ChatSession.agent_type)
            
            result = await self.session.execute(agent_usage_query)
            agent_usage = {row.agent_type: row.count for row in result}
            
            return {
                "total_sessions": session_count or 0,
                "total_messages": message_count or 0,
                "agent_usage": agent_usage,
                "average_messages_per_session": (
                    (message_count / session_count) if session_count > 0 else 0
                )
            }
            
        except Exception as e:
            logger.error(f"Error getting user stats: {e}")
            raise DatabaseException(f"Failed to get stats: {str(e)}")