"""
Simple OpenAI-only LLM client with optional streaming and function-calling support.

Handover build: no Anthropic/Bedrock adapters.
"""

from __future__ import annotations

from typing import Any, Dict, Optional, AsyncIterable

from .types import LLMRequest, LLMResponse
from .providers.openai import OpenAIProvider
from .provider_base import BaseLLMProvider


class SimpleLLMClient:
    """
    Single-provider client (OpenAI only). No routing/fallback/cache.
    """

    def __init__(
        self,
        *,
        provider: str,
        api_key: Optional[str] = None,
        provider_config: Optional[Dict[str, Any]] = None,
        provider_override: Optional[BaseLLMProvider] = None,
    ):
        self.provider_name = provider.lower()
        if self.provider_name != "openai":
            raise ValueError(
                "Only provider='openai' is supported; Anthropic and Bedrock were removed."
            )
        self.provider_config = provider_config or {}
        self.api_key = api_key
        self.provider: BaseLLMProvider = provider_override or self._init_provider()

    def _init_provider(self) -> BaseLLMProvider:
        if not self.api_key:
            raise ValueError("OPENAI_API_KEY required for provider=openai")
        return OpenAIProvider(self.api_key, self.provider_config)

    async def complete(self, request: LLMRequest) -> LLMResponse:
        """Non-streaming completion."""
        return await self.provider.chat(request)

    async def stream(self, request: LLMRequest) -> AsyncIterable[str]:
        """Streaming completion; yields text chunks."""
        async for chunk in self.provider.stream(request):
            yield chunk


def create_simple_client(
    provider: str,
    *,
    api_key: Optional[str] = None,
    provider_config: Optional[Dict[str, Any]] = None,
    provider_override: Optional[BaseLLMProvider] = None,
) -> SimpleLLMClient:
    """Factory for SimpleLLMClient (OpenAI only)."""
    return SimpleLLMClient(
        provider=provider,
        api_key=api_key,
        provider_config=provider_config,
        provider_override=provider_override,
    )


def create_simple_client_from_env(
    provider: Optional[str] = None,
    *,
    provider_config_extra: Optional[Dict[str, Any]] = None,
) -> SimpleLLMClient:
    """
    Build a SimpleLLMClient from environment variables.

    Requires ``OPENAI_API_KEY``. Optional ``LLM_PROVIDER`` must be ``openai`` if set.
    ``provider_config_extra`` is merged on top of env-derived config (e.g. default_model).
    """
    import os

    provider_name = (provider or os.getenv("LLM_PROVIDER") or "openai").lower()
    if provider_name != "openai":
        raise ValueError(
            "Only OpenAI is supported. Unset LLM_PROVIDER or set LLM_PROVIDER=openai "
            f"(got {provider_name!r})."
        )

    api_key = os.getenv("OPENAI_API_KEY")
    config: Dict[str, Any] = {}
    if provider_config_extra:
        config = {**config, **provider_config_extra}

    return create_simple_client("openai", api_key=api_key, provider_config=config)
