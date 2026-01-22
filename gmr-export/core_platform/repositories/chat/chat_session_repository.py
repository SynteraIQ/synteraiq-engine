"""
ChatSession Repository - Data access layer for chat sessions
"""

from typing import Any, Dict, List, Optional
from uuid import UUID
from datetime import datetime

from sqlalchemy import select, and_, desc, func, String
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from core_platform.entities.chat.chat_session import ChatSession
from core_platform.repositories.base_repository import BaseRepository


class ChatSessionRepository(BaseRepository[ChatSession]):
    """Repository for chat session data operations"""

    def __init__(self, session: AsyncSession):
        super().__init__(ChatSession, session)

    async def get_by_id_with_messages(
        self,
        session_id: UUID,
        limit_messages: Optional[int] = None
    ) -> Optional[ChatSession]:
        """
        Get chat session by ID with its messages.

        Args:
            session_id: Chat session ID
            limit_messages: Optional limit for number of messages to load

        Returns:
            Chat session with messages if found
        """
        stmt = select(ChatSession).where(ChatSession.id == session_id)
        stmt = stmt.options(selectinload(ChatSession.messages))

        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_user(
        self,
        user_id: UUID,
        workspace_id: Optional[UUID] = None,
        limit: int = 50,
        offset: int = 0,
        context_type: Optional[str] = None,
        context_id: Optional[str] = None,
    ) -> List[ChatSession]:
        """
        Get chat sessions by user with optional workspace/context filters.

        Args:
            user_id: User ID
            workspace_id: Optional workspace ID filter
            limit: Maximum results
            offset: Result offset
            context_type: Optional context type (e.g., "proposal")
            context_id: Optional context identifier

        Returns:
            List of chat sessions ordered by most recent
        """
        stmt = select(ChatSession).where(ChatSession.user_id == user_id)

        if workspace_id:
            stmt = stmt.where(ChatSession.workspace_id == workspace_id)

        if context_type:
            stmt = stmt.where(
                ChatSession.context_metadata.isnot(None),
                ChatSession.context_metadata['context_type'].cast(String) == context_type,
            )

        if context_id:
            stmt = stmt.where(
                ChatSession.context_metadata.isnot(None),
                ChatSession.context_metadata['context_id'].cast(String) == context_id,
            )

        stmt = stmt.order_by(desc(ChatSession.updated_at))
        stmt = stmt.limit(limit).offset(offset)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_by_context(
        self,
        user_id: UUID,
        workspace_id: Optional[UUID],
        context_type: str,
        context_id: str,
    ) -> Optional[ChatSession]:
        """
        Get a chat session for a specific user/context combination.
        """
        stmt = select(ChatSession).where(ChatSession.user_id == user_id)

        if workspace_id:
            stmt = stmt.where(ChatSession.workspace_id == workspace_id)

        stmt = stmt.where(
            ChatSession.context_metadata.isnot(None),
            ChatSession.context_metadata['context_type'].cast(String) == context_type,
            ChatSession.context_metadata['context_id'].cast(String) == context_id,
        ).order_by(desc(ChatSession.updated_at)).limit(1)

        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_playbook(
        self,
        user_id: UUID,
        workspace_id: Optional[UUID],
        playbook_id: str,
    ) -> Optional[ChatSession]:
        """
        Get a chat session for a specific user/playbook combination.

        Args:
            user_id: User ID
            workspace_id: Optional workspace ID (None for account-level unified sessions)
            playbook_id: Playbook identifier (e.g., "capex", "platform", "unified")

        Returns:
            Chat session if found, None otherwise
        """
        stmt = select(ChatSession).where(ChatSession.user_id == user_id)

        if workspace_id:
            stmt = stmt.where(ChatSession.workspace_id == workspace_id)
        else:
            # For account-level sessions (unified), workspace_id must be None
            stmt = stmt.where(ChatSession.workspace_id.is_(None))

        stmt = stmt.where(
            ChatSession.context_metadata.isnot(None),
            ChatSession.context_metadata['playbook_id'].cast(String) == playbook_id,
        ).order_by(desc(ChatSession.updated_at)).limit(1)

        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_page_context(
        self,
        user_id: UUID,
        workspace_id: Optional[UUID],
        playbook_id: str,
        page_path: Optional[str] = None,
    ) -> Optional[ChatSession]:
        """
        Get a chat session for a specific user/playbook/page combination.

        This method provides page-scoped session isolation, ensuring that sessions
        on different pages (e.g., /capex/aop-projects vs /capex/proposals) are
        kept separate.

        Args:
            user_id: User ID
            workspace_id: Optional workspace ID (None for account-level sessions)
            playbook_id: Playbook identifier (e.g., "capex", "platform", "unified")
            page_path: Optional page path (e.g., "/capex/aop-projects"). If None,
                       falls back to playbook-level session (general chat)

        Returns:
            Chat session if found, None otherwise
        """
        stmt = select(ChatSession).where(ChatSession.user_id == user_id)

        if workspace_id:
            stmt = stmt.where(ChatSession.workspace_id == workspace_id)
        else:
            # For account-level sessions, workspace_id must be None
            stmt = stmt.where(ChatSession.workspace_id.is_(None))

        # Must have context_metadata with playbook_id
        stmt = stmt.where(
            ChatSession.context_metadata.isnot(None),
            ChatSession.context_metadata['playbook_id'].cast(String) == playbook_id,
        )

        # If page_path is provided, filter by it
        if page_path:
            stmt = stmt.where(
                ChatSession.context_metadata['page_path'].cast(String) == page_path
            )
        else:
            # For general playbook sessions (no page_path), filter out sessions with page_path
            # In PostgreSQL JSONB, accessing a non-existent key returns NULL
            # So we check if page_path is NULL (which includes non-existent keys)
            stmt = stmt.where(
                ChatSession.context_metadata['page_path'].is_(None)
            )

        stmt = stmt.order_by(desc(ChatSession.updated_at)).limit(1)

        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_workspace(
        self,
        workspace_id: UUID,
        user_id: Optional[UUID] = None,
        limit: int = 50,
        offset: int = 0
    ) -> List[ChatSession]:
        """
        Get chat sessions by workspace with optional user filter.

        Args:
            workspace_id: Workspace ID
            user_id: Optional user ID filter
            limit: Maximum results
            offset: Result offset

        Returns:
            List of chat sessions
        """
        stmt = select(ChatSession).where(ChatSession.workspace_id == workspace_id)

        if user_id:
            stmt = stmt.where(ChatSession.user_id == user_id)

        stmt = stmt.order_by(desc(ChatSession.updated_at))
        stmt = stmt.limit(limit).offset(offset)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def update_title(
        self,
        session_id: UUID,
        title: str
    ) -> Optional[ChatSession]:
        """
        Update the title of a chat session.

        Args:
            session_id: Chat session ID
            title: New title

        Returns:
            Updated chat session if found
        """
        session = await self.get_by_id(session_id)
        if session:
            session.title = title
            session.updated_at = datetime.utcnow()
            await self.flush()
        return session

    async def count_by_user(
        self,
        user_id: UUID,
        workspace_id: Optional[UUID] = None
    ) -> int:
        """
        Count chat sessions for a user.

        Args:
            user_id: User ID
            workspace_id: Optional workspace ID filter

        Returns:
            Count of chat sessions
        """
        stmt = select(func.count()).select_from(ChatSession).where(
            ChatSession.user_id == user_id
        )

        if workspace_id:
            stmt = stmt.where(ChatSession.workspace_id == workspace_id)

        result = await self.session.execute(stmt)
        return result.scalar() or 0

