"""
Simple single-provider LLM client with optional streaming and function-calling support.

Intended as a minimal path for UX (e.g., WebSocket streaming) without router/cache layers.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, Optional, AsyncIterable

from .types import LLMRequest, LLMResponse
from .providers.openai import OpenAIProvider
from .providers.claude import ClaudeProvider
from .providers.bedrock import BedrockProvider
from .provider_base import BaseLLMProvider
from .errors import ProviderError


class SimpleLLMClient:
    """
    Single-provider client. Provider selection is explicit; no routing/fallback/cache.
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
        self.provider_config = provider_config or {}
        self.api_key = api_key
        self.provider: BaseLLMProvider = provider_override or self._init_provider()

    def _init_provider(self) -> BaseLLMProvider:
        if self.provider_name == "openai":
            if not self.api_key:
                raise ValueError("OPENAI_API_KEY required for provider=openai")
            return OpenAIProvider(self.api_key, self.provider_config)

        if self.provider_name == "claude":
            if not self.api_key:
                raise ValueError("CLAUDE_API_KEY required for provider=claude")
            return ClaudeProvider(self.api_key, self.provider_config)

        if self.provider_name == "bedrock":
            # Bedrock uses config for creds/region; api_key is optional.
            return BedrockProvider(config=self.provider_config)

        raise ValueError(f"Unsupported provider: {self.provider_name}")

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
    """
    Factory for SimpleLLMClient.
    """
    return SimpleLLMClient(
        provider=provider,
        api_key=api_key,
        provider_config=provider_config,
        provider_override=provider_override,
    )


def create_simple_client_from_env(provider: Optional[str] = None) -> SimpleLLMClient:
    """
    Build a SimpleLLMClient from environment variables.

    Supported providers:
    - openai (OPENAI_API_KEY)
    - claude (CLAUDE_API_KEY or ANTHROPIC_API_KEY)
    - bedrock (AWS creds + BEDROCK_REGION/AWS_REGION)
    """
    import os

    provider_name = (provider or os.getenv("LLM_PROVIDER") or "openai").lower()
    api_key = None
    config: Dict[str, Any] = {}

    if provider_name == "openai":
        api_key = os.getenv("OPENAI_API_KEY")
    elif provider_name == "claude":
        api_key = os.getenv("CLAUDE_API_KEY") or os.getenv("ANTHROPIC_API_KEY")
    elif provider_name == "bedrock":
        # Collect region and optional creds
        region = os.getenv("BEDROCK_REGION") or os.getenv("AWS_REGION")
        if region:
            config["region"] = region
        for env_key, cfg_key in (
            ("AWS_ACCESS_KEY_ID", "aws_access_key_id"),
            ("AWS_SECRET_ACCESS_KEY", "aws_secret_access_key"),
            ("AWS_SESSION_TOKEN", "aws_session_token"),
        ):
            if os.getenv(env_key):
                config[cfg_key] = os.getenv(env_key)
    else:
        raise ValueError(f"Unsupported provider from env: {provider_name}")

    return create_simple_client(provider_name, api_key=api_key, provider_config=config)
