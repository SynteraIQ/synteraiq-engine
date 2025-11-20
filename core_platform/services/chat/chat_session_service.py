"""
Chat Session Service - Business logic for chat session management
"""

from __future__ import annotations
from typing import Optional, List, Dict, Any, TYPE_CHECKING
from uuid import UUID
from datetime import datetime
import asyncio

from sqlalchemy.ext.asyncio import AsyncSession

if TYPE_CHECKING:
    from core_platform.repositories.chat.chat_session_repository import ChatSessionRepository
    from core_platform.repositories.chat.chat_message_repository import ChatMessageRepository

from core_platform.entities.chat.chat_session import ChatSession
from core_platform.entities.chat.chat_message import ChatMessage, MessageRole
from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.exceptions.business import ValidationException, ResourceNotFoundException
from core_platform.utils.logging import get_logger
from ai_platform.llm_gateway import create_llm_client
from ai_platform.llm_gateway.client import LLMClient

logger = get_logger(__name__)

_chat_llm_client: Optional[LLMClient] = None


def _get_chat_llm_client() -> LLMClient:
    global _chat_llm_client
    if _chat_llm_client is None:
        _chat_llm_client = create_llm_client(
            enable_routing=True,
            enable_cache=True,
            openai_config={"default_model": "gpt-4o-mini"}
        )
    return _chat_llm_client


class ChatSessionService(BaseService):
    """
    Service for managing chat sessions and messages.

    Features:
    - Create and manage chat sessions
    - Store chat messages
    - Generate session titles using LLM
    - List and search sessions
    """

    def __init__(
        self,
        session: Optional[AsyncSession] = None,
        current_user_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
        session_id: Optional[str] = None,
        chat_session_repo: Optional['ChatSessionRepository'] = None,
        chat_message_repo: Optional['ChatMessageRepository'] = None
    ):
        super().__init__(session, current_user_id, request_id, session_id)
        self._chat_session_repo = chat_session_repo
        self._chat_message_repo = chat_message_repo

    async def _get_chat_session_repo(self) -> 'ChatSessionRepository':
        """Get or create chat session repository instance."""
        if not self._chat_session_repo:
            from core_platform.repositories.chat.chat_session_repository import ChatSessionRepository
            self._chat_session_repo = ChatSessionRepository(self.session)
        return self._chat_session_repo

    async def _get_chat_message_repo(self) -> 'ChatMessageRepository':
        """Get or create chat message repository instance."""
        if not self._chat_message_repo:
            from core_platform.repositories.chat.chat_message_repository import ChatMessageRepository
            self._chat_message_repo = ChatMessageRepository(self.session)
        return self._chat_message_repo

    def get_service_name(self) -> str:
        """Get service name for logging."""
        return "ChatSessionService"

    async def create_session(
        self,
        user_id: UUID,
        workspace_id: Optional[UUID] = None,
        title: Optional[str] = None,
        context_metadata: Optional[Dict[str, Any]] = None
    ) -> ChatSession:
        """
        Create a new chat session.

        Args:
            user_id: User ID who owns the session
            workspace_id: Workspace ID
            title: Optional title (can be generated later)
            context_metadata: Optional context metadata

        Returns:
            Created chat session
        """
        if workspace_id:
            logger.info(f"Creating chat session for user {user_id} in workspace {workspace_id}")
        else:
            logger.info(f"Creating account-level chat session for user {user_id}")

        session_repo = await self._get_chat_session_repo()

        chat_session = await session_repo.create(
            user_id=user_id,
            workspace_id=workspace_id,  # Can be None for account-level sessions
            title=title,
            context_metadata=context_metadata or {},
            created_by=self.current_user_id,
            updated_by=self.current_user_id
        )

        # Flush to make the session available in this transaction
        # The endpoint's session dependency will commit at the end
        await session_repo.flush()

        logger.info(f"Created chat session {chat_session.id}")
        return chat_session

    async def add_message(
        self,
        session_id: UUID,
        role: str,
        content: str,
        citation_metadata: Optional[Dict[str, Any]] = None
    ) -> ChatMessage:
        """
        Add a message to a chat session.

        Args:
            session_id: Chat session ID
            role: Message role (user, assistant, system)
            content: Message content
            citation_metadata: Optional citation metadata

        Returns:
            Created message
        """
        logger.debug(f"Adding {role} message to session {session_id}")

        message_repo = await self._get_chat_message_repo()

        message = await message_repo.create(
            chat_session_id=session_id,
            role=role,
            content=content,
            citation_metadata=citation_metadata,
            created_by=self.current_user_id,
            updated_by=self.current_user_id
        )

        # Update session's updated_at timestamp
        session_repo = await self._get_chat_session_repo()
        chat_session = await session_repo.get_by_id(session_id)
        if chat_session:
            chat_session.updated_at = datetime.utcnow()

        # Flush to make changes available in this transaction
        # The endpoint's session dependency will commit at the end
        await message_repo.flush()

        logger.debug(f"Added message {message.id} to session {session_id}")
        return message

    async def generate_session_title(
        self,
        session_id: UUID,
        first_message: str
    ) -> Optional[str]:
        """
        Generate a title for a chat session based on the first message.
        Uses LLM to create a concise, descriptive title.

        Args:
            session_id: Chat session ID
            first_message: First user message

        Returns:
            Generated title or None if generation fails
        """
        try:
            logger.info(f"Generating title for session {session_id}")

            llm_client = _get_chat_llm_client()

            # Create a prompt to generate a concise title
            prompt = f"""Generate a concise, descriptive title (max 50 characters) for a conversation that starts with this question:

"{first_message[:500]}"

Respond with ONLY the title, nothing else."""

            # Use the complete method
            response = await llm_client.complete(prompt=prompt, cache=False)

            title = response.content.strip()[:500]  # Limit to 500 chars (DB constraint)

            # Update the session with the generated title
            # Note: This runs async/background, needs its own session
            from core_platform.db.async_session import AsyncSessionLocal
            from core_platform.repositories.chat.chat_session_repository import ChatSessionRepository

            async with AsyncSessionLocal() as new_session:  # type: ignore
                try:
                    repo = ChatSessionRepository(new_session)
                    await repo.update_title(session_id, title)
                    await new_session.commit()
                except Exception as title_update_error:
                    await new_session.rollback()
                    logger.error(f"Failed to update title in background: {title_update_error}")
                    raise

            logger.info(f"Generated title for session {session_id}: {title}")
            return title

        except Exception as e:
            logger.error(f"Failed to generate title for session {session_id}: {e}")
            return None

    async def get_session_with_messages(
        self,
        session_id: UUID,
        limit_messages: Optional[int] = None
    ) -> Optional[ChatSession]:
        """
        Get a chat session with its messages.

        Args:
            session_id: Chat session ID
            limit_messages: Optional limit for number of messages

        Returns:
            Chat session with messages or None if not found
        """
        session_repo = await self._get_chat_session_repo()
        return await session_repo.get_by_id_with_messages(session_id, limit_messages)

    async def list_user_sessions(
        self,
        user_id: UUID,
        workspace_id: Optional[UUID] = None,
        limit: int = 50,
        offset: int = 0,
        context_type: Optional[str] = None,
        context_id: Optional[str] = None,
    ) -> List[ChatSession]:
        """
        List chat sessions for a user.

        Args:
            user_id: User ID
            workspace_id: Optional workspace ID filter
            limit: Maximum results
            offset: Result offset
            context_type: Optional context type filter
            context_id: Optional context identifier filter

        Returns:
            List of chat sessions
        """
        session_repo = await self._get_chat_session_repo()
        return await session_repo.get_by_user(
            user_id=user_id,
            workspace_id=workspace_id,
            limit=limit,
            offset=offset,
            context_type=context_type,
            context_id=context_id,
        )

    async def get_or_create_context_session(
        self,
        user_id: UUID,
        workspace_id: Optional[UUID],
        context_type: str,
        context_id: str,
        *,
        title: Optional[str] = None,
        context_metadata: Optional[Dict[str, Any]] = None
    ) -> ChatSession:
        """
        Find an existing context session or create a new one.
        """
        session_repo = await self._get_chat_session_repo()
        existing = await session_repo.get_by_context(
            user_id=user_id,
            workspace_id=workspace_id,
            context_type=context_type,
            context_id=context_id,
        )
        if existing:
            return existing

        metadata = dict(context_metadata or {})
        metadata.update({
            "context_type": context_type,
            "context_id": context_id,
        })
        if title:
            metadata.setdefault("context_title", title)

        session_title = title or f"{context_type.title()} • {context_id}"

        return await self.create_session(
            user_id=user_id,
            workspace_id=workspace_id,
            title=session_title,
            context_metadata=metadata,
        )

    async def get_or_create_playbook_session(
        self,
        user_id: UUID,
        workspace_id: Optional[UUID],
        account_id: UUID,
        playbook_id: str,
        *,
        title: Optional[str] = None,
    ) -> ChatSession:
        """
        Find an existing playbook session or create a new one.

        Args:
            user_id: User ID who owns the session
            workspace_id: Optional workspace ID (None for account-level unified sessions)
            account_id: Account ID for metadata
            playbook_id: Playbook identifier (e.g., "capex", "platform", "unified")
            title: Optional session title

        Returns:
            Existing or newly created chat session
        """
        session_repo = await self._get_chat_session_repo()
        existing = await session_repo.get_by_playbook(
            user_id=user_id,
            workspace_id=workspace_id,
            playbook_id=playbook_id,
        )
        if existing:
            return existing

        # Create new session with playbook_id in metadata
        metadata = {
            "playbook_id": playbook_id,
            "account_id": str(account_id),
        }

        # Generate default title based on playbook_id
        if not title:
            if playbook_id == "unified":
                title = "General Chat"
            elif playbook_id == "platform":
                title = "Platform Chat"
            elif playbook_id == "capex":
                title = "CapEx Chat"
            else:
                title = f"{playbook_id.title()} Chat"

        return await self.create_session(
            user_id=user_id,
            workspace_id=workspace_id,
            title=title,
            context_metadata=metadata,
        )

    async def get_or_create_page_session(
        self,
        user_id: UUID,
        workspace_id: Optional[UUID],
        account_id: UUID,
        playbook_id: str,
        *,
        page_path: Optional[str] = None,
        page_type: Optional[str] = None,
        agent_type: Optional[str] = None,
        title: Optional[str] = None,
    ) -> ChatSession:
        """
        Find an existing page-scoped session or create a new one.

        This method provides page-level session isolation, ensuring that sessions
        on different pages (e.g., /capex/aop-projects vs /capex/proposals) are
        kept separate. If page_path is None, falls back to general playbook session.

        Args:
            user_id: User ID who owns the session
            workspace_id: Optional workspace ID (None for account-level sessions)
            account_id: Account ID for metadata
            playbook_id: Playbook identifier (e.g., "capex", "platform", "unified")
            page_path: Optional page path (e.g., "/capex/aop-projects"). If None,
                      creates a general playbook session (no page scoping)
            page_type: Optional page type (e.g., "list", "detail", "general")
            agent_type: Optional agent type for this session
            title: Optional session title (auto-generated if not provided)

        Returns:
            Existing or newly created chat session
        """
        session_repo = await self._get_chat_session_repo()
        
        # Try to find existing page-scoped session
        existing = await session_repo.get_by_page_context(
            user_id=user_id,
            workspace_id=workspace_id,
            playbook_id=playbook_id,
            page_path=page_path,
        )
        if existing:
            return existing

        # Create new session with page context in metadata
        metadata: Dict[str, Any] = {
            "playbook_id": playbook_id,
            "account_id": str(account_id),
        }
        
        # Add page context if provided
        if page_path:
            metadata["page_path"] = page_path
        if page_type:
            metadata["page_type"] = page_type
        if agent_type:
            metadata["agent_type"] = agent_type

        # Generate default title based on playbook and page
        if not title:
            if page_path:
                # Extract page name from path (e.g., "/capex/aop-projects" -> "AOP Projects")
                page_name = page_path.split("/")[-1].replace("-", " ").title()
                if playbook_id == "capex":
                    title = f"CapEx: {page_name}"
                elif playbook_id == "platform":
                    title = f"Platform: {page_name}"
                else:
                    title = f"{playbook_id.title()}: {page_name}"
            else:
                # General playbook session (no page_path)
                if playbook_id == "unified":
                    title = "General Chat"
                elif playbook_id == "platform":
                    title = "Platform Chat"
                elif playbook_id == "capex":
                    title = "CapEx Chat"
                else:
                    title = f"{playbook_id.title()} Chat"

        return await self.create_session(
            user_id=user_id,
            workspace_id=workspace_id,
            title=title,
            context_metadata=metadata,
        )

    async def update_session_title(
        self,
        session_id: UUID,
        title: str,
        user_id: Optional[UUID] = None
    ) -> Optional[ChatSession]:
        """
        Update the title of a chat session.

        Args:
            session_id: Chat session ID
            title: New title
            user_id: Optional user ID for authorization check

        Returns:
            Updated chat session or None if not found
        """
        logger.info(f"Updating title for session {session_id}")

        session_repo = await self._get_chat_session_repo()

        # Get session to verify ownership if user_id provided
        if user_id:
            chat_session = await session_repo.get_by_id(session_id)
            if not chat_session:
                raise ResourceNotFoundException(f"Chat session {session_id} not found", resource_type="chat_session")
            if chat_session.user_id != user_id:
                raise ValidationException("Not authorized to update this session")

        updated_session = await session_repo.update_title(session_id, title)
        # Flush to make changes available in this transaction
        # The endpoint's session dependency will commit at the end
        await session_repo.flush()

        logger.info(f"Updated title for session {session_id}")
        return updated_session

    async def delete_session(
        self,
        session_id: UUID,
        user_id: Optional[UUID] = None
    ) -> bool:
        """
        Delete a chat session and all its messages.

        Args:
            session_id: Chat session ID
            user_id: Optional user ID for authorization check

        Returns:
            True if deleted, False if not found
        """
        logger.info(f"Deleting session {session_id}")

        session_repo = await self._get_chat_session_repo()

        # Get session to verify ownership if user_id provided
        if user_id:
            chat_session = await session_repo.get_by_id(session_id)
            if not chat_session:
                return False
            if chat_session.user_id != user_id:
                raise ValidationException("Not authorized to delete this session")

        await session_repo.delete_by_id(session_id)
        # Flush to make changes available in this transaction
        # The endpoint's session dependency will commit at the end
        await session_repo.flush()

        logger.info(f"Deleted session {session_id}")
        return True

    async def get_messages_for_session(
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
            List of messages
        """
        message_repo = await self._get_chat_message_repo()
        return await message_repo.get_by_session(session_id, limit, offset)

