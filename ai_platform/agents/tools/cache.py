"""Utilities for caching tool responses in Redis."""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from core_platform.services.redis import chat_cache as chat_cache_module

from .base import ToolContext, ToolInput, ToolOutput

logger = logging.getLogger(__name__)

CACHEABLE_TOOLS = {
    "get_budget_summary": {"include_user_scope": False},
    "get_department_budget": {"include_user_scope": False},
    "get_workspace_budget_summary": {"include_user_scope": False},
    "get_project_budget": {"include_user_scope": False},
    "list_workspace_projects": {"include_user_scope": False},
    "list_budget_movements": {"include_user_scope": False},
    "get_aop_project_status_summary": {"include_user_scope": False},
    # "list_aop_projects": {"include_user_scope": False},  # TEMPORARILY DISABLED for debugging
    "get_aop_upload_history": {"include_user_scope": False},
    "list_proposals": {"include_user_scope": True},
    "list_approvals": {"include_user_scope": True},
}


def build_tool_cache_payload(
    payload: ToolInput,
    context: ToolContext,
    *,
    include_user_scope: bool = True,
    extra: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Serialize tool input/context into a cache payload for hashing."""
    payload_dict = payload.model_dump(exclude_none=True) if hasattr(payload, "model_dump") else payload  # type: ignore[arg-type]

    cache_payload: Dict[str, Any] = {
        "input": payload_dict,
        "playbook_id": str(context.playbook_id) if context.playbook_id else None,
        "locale": context.locale,
    }
    if include_user_scope:
        cache_payload["user_id"] = str(context.user_id)
    if extra:
        cache_payload.update(extra)
    return cache_payload


async def get_cached_tool_response(
    *,
    tool_name: str,
    payload: Dict[str, Any],
    context: ToolContext,
) -> Optional[Dict[str, Any]]:
    """Return cached tool response if available."""
    if not chat_cache_module.tool_enabled:
        return None

    try:
        return await chat_cache_module.get_tool_result(
            tool_name=tool_name,
            payload=payload,
            account_id=context.account_id,
            workspace_id=context.workspace_id,
        )
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning(
            "tool_cache_read_failed",
            extra={
                "tool": tool_name,
                "error": str(exc),
            },
        )
        return None


async def set_cached_tool_response(
    *,
    tool_name: str,
    payload: Dict[str, Any],
    context: ToolContext,
    result: ToolOutput,
) -> None:
    """Persist tool output in cache (best-effort)."""
    if not chat_cache_module.tool_enabled:
        return

    try:
        await chat_cache_module.set_tool_result(
            tool_name=tool_name,
            payload=payload,
            account_id=context.account_id,
            workspace_id=context.workspace_id,
            result=result.model_dump(),
        )
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning(
            "tool_cache_write_failed",
            extra={
                "tool": tool_name,
                "error": str(exc),
            },
        )
