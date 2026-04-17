"""Tool response caching — disabled in handover (no external cache)."""

from __future__ import annotations

from typing import Any, Dict, Optional


class ToolResponseCache:
    """Placeholder matching the old chat_cache tool API."""

    def __init__(self) -> None:
        self.tool_enabled = False
        self.cache_enabled = False

    async def get_tool_result(
        self,
        *,
        tool_name: str,
        payload: Dict[str, Any],
        account_id: Optional[Any],
        workspace_id: Optional[Any],
    ) -> Optional[Dict[str, Any]]:
        del tool_name, payload, account_id, workspace_id
        return None

    async def set_tool_result(
        self,
        *,
        tool_name: str,
        payload: Dict[str, Any],
        account_id: Optional[Any],
        workspace_id: Optional[Any],
        result: Dict[str, Any],
    ) -> None:
        del tool_name, payload, account_id, workspace_id, result


tool_response_cache = ToolResponseCache()
