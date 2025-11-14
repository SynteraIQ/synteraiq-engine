"""Shared Redis client manager for reusing BaseRedisClient instances."""

from __future__ import annotations

import asyncio
from typing import Optional

from core_platform.utils.logging import get_logger

from .base_redis_client import BaseRedisClient

logger = get_logger(__name__)

_shared_client: Optional[BaseRedisClient] = None
_client_lock = asyncio.Lock()


async def get_shared_redis_client(force_reinitialize: bool = False) -> BaseRedisClient:
    """Return a process-wide Redis client instance."""
    global _shared_client

    if (
        _shared_client is not None
        and not force_reinitialize
        and _shared_client._initialized  # type: ignore[attr-defined]
    ):
        return _shared_client

    async with _client_lock:
        if _shared_client is None or force_reinitialize:
            if _shared_client and force_reinitialize:
                try:
                    await _shared_client.close()
                except Exception as exc:  # pragma: no cover
                    logger.warning("Failed to close existing Redis client", exc_info=True, extra={"error": str(exc)})
            _shared_client = BaseRedisClient()

        if not _shared_client._initialized:
            initialized = await _shared_client.initialize()
            if not initialized:
                raise RuntimeError("Failed to initialize shared Redis client")

    return _shared_client


async def shutdown_shared_redis_client() -> None:
    """Close the shared client (useful for graceful shutdown or tests)."""
    global _shared_client
    async with _client_lock:
        if _shared_client:
            try:
                await _shared_client.close()
            finally:
                _shared_client = None


def get_cached_shared_client() -> Optional[BaseRedisClient]:
    """Return the cached client if already initialized."""
    if _shared_client and _shared_client._initialized:
        return _shared_client
    return None
