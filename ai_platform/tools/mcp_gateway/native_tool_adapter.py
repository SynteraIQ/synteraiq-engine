"""Adapter to expose native ToolRegistry tools via MCP."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from ai_platform.agents.tools.registry import ToolRegistry, ToolDescriptor
from ai_platform.agents.tools.base import ToolContext
from ai_platform.tools.mcp_gateway.config import get_settings

logger = logging.getLogger(__name__)


def _async_db_url(db_url: str) -> str:
    """Convert a sync postgres URL to asyncpg URL if needed."""
    if db_url.startswith("postgresql+asyncpg://"):
        return db_url
    if db_url.startswith("postgresql://"):
        return db_url.replace("postgresql://", "postgresql+asyncpg://", 1)
    return db_url


class NativeToolAdapter:
    """
    Thin wrapper around ToolRegistry to list/execute native tools for MCP.
    """

    def __init__(self) -> None:
        settings = get_settings()
        async_url = _async_db_url(settings.database_url)
        self._engine = create_async_engine(async_url, future=True)
        self._session_factory = sessionmaker(
            bind=self._engine, expire_on_commit=False, class_=AsyncSession
        )

    async def _registry(self) -> ToolRegistry:
        session = self._session_factory()
        return ToolRegistry(session)

    async def list_tools(self) -> List[ToolDescriptor]:
        registry = await self._registry()
        # ToolRegistry lacks async list; call directly
        return registry.list_all()

    async def execute(
        self,
        name: str,
        payload: Dict[str, Any],
        *,
        user_id: str,
        account_id: str,
        workspace_id: Optional[str] = None,
        playbook_id: Optional[str] = None,
        request_id: Optional[str] = None,
        locale: Optional[str] = None,
        row_context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        registry = await self._registry()
        context = ToolContext(
            user_id=user_id,
            account_id=account_id,
            workspace_id=workspace_id,
            playbook_id=playbook_id,
            request_id=request_id,
            locale=locale,
            row_context=row_context,
        )
        result = await registry.execute(name=name, payload=payload, context=context)
        return result
