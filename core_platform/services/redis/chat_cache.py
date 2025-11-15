"""Chat response caching helpers."""

from __future__ import annotations

import asyncio
import hashlib
import json
from datetime import datetime
from typing import Any, Dict, Optional

from core_platform.config import settings
from core_platform.utils.logging import get_logger

from .base_redis_client import BaseRedisClient
from .client_manager import get_shared_redis_client
from .config import get_key_config

logger = get_logger(__name__)

CHAT_CACHE_VERSION = "1.0"


def _canonical_json(payload: Any) -> str:
    """Serialize payload to a stable JSON string for hashing."""
    try:
        return json.dumps(payload, sort_keys=True, default=str, separators=(",", ":"))
    except TypeError:
        return json.dumps(str(payload), separators=(",", ":"))


def _hash_payload(payload: Any) -> str:
    """Return a SHA-256 hash for the given payload."""
    normalized = _canonical_json(payload)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


class ChatCache:
    """Encapsulates chat-response caching (tool + LLM layers)."""

    def __init__(self) -> None:
        self._client: Optional[BaseRedisClient] = None
        self._lock = asyncio.Lock()
        self.key_config = get_key_config()
        self.namespace = getattr(settings, "CHAT_CACHE_NAMESPACE", "chat")
        self.cache_enabled = getattr(settings, "CHAT_CACHE_ENABLED", True)
        self.tool_enabled = getattr(settings, "CHAT_TOOL_CACHE_ENABLED", True)
        self.llm_enabled = getattr(settings, "CHAT_LLM_CACHE_ENABLED", False)
        self.tool_ttl = max(0, getattr(settings, "CHAT_CACHE_TOOL_TTL", 300))
        self.llm_ttl = max(0, getattr(settings, "CHAT_CACHE_LLM_TTL", 0))

    async def _get_client(self) -> Optional[BaseRedisClient]:
        if self._client is not None:
            return self._client

        async with self._lock:
            if self._client is None:
                try:
                    self._client = await get_shared_redis_client()
                except Exception as exc:  # pragma: no cover - defensive
                    logger.error("Failed to initialize shared Redis client", exc_info=True, extra={"error": str(exc)})
                    return None
        return self._client

    def _prefix(self) -> str:
        return getattr(self.key_config, "chat_prefix", self.namespace)

    def _format_scope(self, value: Optional[Any], *, wildcard: bool = False) -> str:
        if value is None:
            return "*" if wildcard else "global"
        return str(value)

    def _build_key(self, *parts: Optional[str]) -> str:
        separator = self.key_config.separator
        tokens = [self._prefix()]
        for part in parts:
            if part is None:
                continue
            tokens.append(str(part))
        return separator.join(tokens)

    async def get_tool_result(
        self,
        *,
        tool_name: str,
        payload: Dict[str, Any],
        account_id: Optional[Any],
        workspace_id: Optional[Any],
    ) -> Optional[Dict[str, Any]]:
        if not (self.cache_enabled and self.tool_enabled and self.tool_ttl > 0):
            return None

        client = await self._get_client()
        if client is None:
            return None

        payload_hash = _hash_payload(payload or {})
        key = self._build_key(
            "tool",
            tool_name,
            self._format_scope(account_id),
            self._format_scope(workspace_id),
            payload_hash,
        )

        cached = await client.get(key)
        if cached:
            logger.info(
                "CACHE_HIT",
                extra={
                    "kind": "tool",
                    "tool": tool_name,
                    "key": key,
                    "account_id": str(account_id) if account_id else None,
                    "workspace_id": str(workspace_id) if workspace_id else None,
                },
            )
            return cached.get("data") if isinstance(cached, dict) else cached

        logger.info(
            "CACHE_MISS",
            extra={
                "kind": "tool",
                "tool": tool_name,
                "key": key,
                "account_id": str(account_id) if account_id else None,
                "workspace_id": str(workspace_id) if workspace_id else None,
            },
        )
        return None

    async def set_tool_result(
        self,
        *,
        tool_name: str,
        payload: Dict[str, Any],
        account_id: Optional[Any],
        workspace_id: Optional[Any],
        result: Dict[str, Any],
    ) -> bool:
        if not (self.cache_enabled and self.tool_enabled and self.tool_ttl > 0):
            return False

        client = await self._get_client()
        if client is None:
            return False

        payload_hash = _hash_payload(payload or {})
        key = self._build_key(
            "tool",
            tool_name,
            self._format_scope(account_id),
            self._format_scope(workspace_id),
            payload_hash,
        )

        cache_entry = {
            "version": CHAT_CACHE_VERSION,
            "type": "tool",
            "tool": tool_name,
            "account_id": str(account_id) if account_id else None,
            "workspace_id": str(workspace_id) if workspace_id else None,
            "payload_hash": payload_hash,
            "data": result,
            "created_at": datetime.utcnow().isoformat(),
        }

        stored = await client.set(key, cache_entry, ttl=self.tool_ttl)
        if stored:
            logger.info(
                "CACHE_STORE",
                extra={
                    "kind": "tool",
                    "tool": tool_name,
                    "key": key,
                    "ttl": self.tool_ttl,
                },
            )
        return stored

    async def get_llm_response(
        self,
        *,
        playbook_id: Optional[Any],
        account_id: Optional[Any],
        workspace_id: Optional[Any],
        message: str,
        context_snapshot: Dict[str, Any],
    ) -> Optional[Dict[str, Any]]:
        if not (self.cache_enabled and self.llm_enabled and self.llm_ttl > 0):
            return None

        client = await self._get_client()
        if client is None:
            return None

        prompt_hash = _hash_payload({
            "message": message,
            "context": context_snapshot,
        })

        key = self._build_key(
            "llm",
            self._format_scope(playbook_id),
            self._format_scope(account_id),
            self._format_scope(workspace_id),
            prompt_hash,
        )

        cached = await client.get(key)
        if cached:
            logger.info(
                "CACHE_HIT",
                extra={
                    "kind": "llm",
                    "key": key,
                    "playbook_id": str(playbook_id) if playbook_id else None,
                },
            )
            return cached.get("data") if isinstance(cached, dict) else cached

        logger.info(
            "CACHE_MISS",
            extra={
                "kind": "llm",
                "key": key,
                "playbook_id": str(playbook_id) if playbook_id else None,
            },
        )
        return None

    async def set_llm_response(
        self,
        *,
        playbook_id: Optional[Any],
        account_id: Optional[Any],
        workspace_id: Optional[Any],
        message: str,
        context_snapshot: Dict[str, Any],
        response_payload: Dict[str, Any],
    ) -> bool:
        if not (self.cache_enabled and self.llm_enabled and self.llm_ttl > 0):
            return False

        client = await self._get_client()
        if client is None:
            return False

        prompt_hash = _hash_payload({
            "message": message,
            "context": context_snapshot,
        })

        key = self._build_key(
            "llm",
            self._format_scope(playbook_id),
            self._format_scope(account_id),
            self._format_scope(workspace_id),
            prompt_hash,
        )

        cache_entry = {
            "version": CHAT_CACHE_VERSION,
            "type": "llm",
            "playbook_id": str(playbook_id) if playbook_id else None,
            "account_id": str(account_id) if account_id else None,
            "workspace_id": str(workspace_id) if workspace_id else None,
            "prompt_hash": prompt_hash,
            "data": response_payload,
            "created_at": datetime.utcnow().isoformat(),
        }

        stored = await client.set(key, cache_entry, ttl=self.llm_ttl)
        if stored:
            logger.info(
                "CACHE_STORE",
                extra={
                    "kind": "llm",
                    "key": key,
                    "ttl": self.llm_ttl,
                },
            )
        return stored

    async def invalidate_tool_cache(
        self,
        *,
        tool_name: Optional[str] = None,
        account_id: Optional[Any] = None,
        workspace_id: Optional[Any] = None,
    ) -> int:
        client = await self._get_client()
        if client is None:
            return 0

        pattern = self._build_key(
            "tool",
            tool_name or "*",
            self._format_scope(account_id, wildcard=True),
            self._format_scope(workspace_id, wildcard=True),
            "*",
        )
        keys = await client.scan_keys(pattern)
        if not keys:
            return 0
        deleted = await client.delete(*keys)
        if deleted:
            logger.info(
                "CACHE_EVICT",
                extra={
                    "kind": "tool",
                    "pattern": pattern,
                    "count": deleted,
                },
            )
        return deleted

    async def invalidate_llm_cache(
        self,
        *,
        playbook_id: Optional[Any] = None,
        account_id: Optional[Any] = None,
        workspace_id: Optional[Any] = None,
    ) -> int:
        client = await self._get_client()
        if client is None:
            return 0

        pattern = self._build_key(
            "llm",
            self._format_scope(playbook_id, wildcard=True),
            self._format_scope(account_id, wildcard=True),
            self._format_scope(workspace_id, wildcard=True),
            "*",
        )
        keys = await client.scan_keys(pattern)
        if not keys:
            return 0
        deleted = await client.delete(*keys)
        if deleted:
            logger.info(
                "CACHE_EVICT",
                extra={
                    "kind": "llm",
                    "pattern": pattern,
                    "count": deleted,
                },
            )
        return deleted


chat_cache = ChatCache()

__all__ = ["ChatCache", "chat_cache"]
