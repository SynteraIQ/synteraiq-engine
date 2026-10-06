"""
Chat-oriented LLM gateway: wraps SimpleLLMClient with LLMExecutorRequest.execute / complete
and a router-compatible streaming shim so core chat does not import the full LLMClient graph.
"""

from __future__ import annotations

import logging
import time
from typing import Any, AsyncGenerator, Dict, Optional

from .parser.base import OutputFormat
from .prompts import DefaultPromptRegistry
from .prompts.registry import DEFAULT_MAX_TOKENS, DEFAULT_TEMPERATURES
from .simple_client import SimpleLLMClient, create_simple_client_from_env
from .types import (
    LLMExecutorRequest,
    LLMMessage,
    LLMRequest,
    LLMResponse,
    ModelSize,
)

logger = logging.getLogger(__name__)


class _SimpleRouterShim:
    """Mimics ``IntelligentRouter.stream(criteria, request)`` for ChatService streaming."""

    def __init__(self, inner: SimpleLLMClient) -> None:
        self._inner = inner

    async def stream(
        self,
        criteria: Any,
        request: LLMRequest,
        enable_fallback: bool = True,
    ) -> AsyncGenerator[str, None]:
        del criteria, enable_fallback
        async for chunk in self._inner.stream(request):
            yield chunk


class ChatSimpleGateway:
    """
    Single-provider chat LLM: same call shape as ``LLMClient`` for chat paths, without
    router metrics, vector memory, or response cache.
    """

    def __init__(self, inner: SimpleLLMClient) -> None:
        self._inner = inner
        self.router = _SimpleRouterShim(inner)
        self._prompt_registry = DefaultPromptRegistry()

    async def execute(self, request: LLMExecutorRequest) -> Dict[str, Any]:
        start_time = time.time()
        try:
            prompt = request.prompt
            if request.template_name:
                tmpl = self._prompt_registry.get_template(request.template_name)
                prompt = tmpl.format(**(request.template_vars or {}))
            if not prompt:
                raise ValueError("No prompt or template provided")

            task = (request.task_type or "conversation").lower()
            ctx = request.context or {}
            max_tokens = ctx.get("max_tokens", DEFAULT_MAX_TOKENS.get(task, 500))
            temperature = ctx.get("temperature", DEFAULT_TEMPERATURES.get(task, 0.5))

            messages: list[LLMMessage] = []
            if request.system_prompt:
                messages.append(LLMMessage(role="system", content=request.system_prompt))
            messages.append(LLMMessage(role="user", content=prompt))
            llm_request = LLMRequest(
                messages=messages,
                system_prompt=request.system_prompt,
                model=None,
                temperature=temperature,
                max_tokens=max_tokens,
                functions=request.functions,
                response_format=(
                    {"type": "json_object"}
                    if request.output_format == OutputFormat.JSON and not request.functions
                    else None
                ),
                stream=False,
                user_id=request.user_id,
                request_id=request.conversation_id,
                tool_choice=ctx.get("tool_choice", "auto"),
                response_mode=ctx.get("response_mode", "auto"),
                metadata={
                    "task_type": request.task_type,
                    "user_id": request.user_id,
                },
            )

            response = await self._inner.complete(llm_request)
            latency_ms = int((time.time() - start_time) * 1000)
            prompt_tokens = response.usage.get("prompt", 0)
            completion_tokens = response.usage.get("completion", 0)

            return {
                "success": True,
                "content": response.content,
                "function_call": (
                    {
                        "name": response.function_call.name,
                        "arguments": response.function_call.arguments,
                    }
                    if response.function_call
                    else None
                ),
                "parsed": None,
                "model": response.model,
                "provider": response.provider,
                "tokens": {
                    "input": prompt_tokens,
                    "output": completion_tokens,
                    "total": response.total_tokens,
                },
                "cost": response.cost_usd,
                "latency_ms": latency_ms,
                "cached": getattr(response, "cached", False),
                "self_healed": response.metadata.get("self_healed", False),
            }
        except Exception as e:
            logger.error("ChatSimpleGateway execution failed: %s", e, exc_info=True)
            latency_ms = int((time.time() - start_time) * 1000)
            return {
                "success": False,
                "error": str(e),
                "content": None,
                "parsed": None,
                "cached": False,
                "latency_ms": latency_ms,
            }

    async def complete(
        self,
        prompt: str,
        model_size: Optional[ModelSize] = None,
        **kwargs: Any,
    ) -> LLMResponse:
        del model_size
        request = LLMExecutorRequest(
            task_type="generation",
            prompt=prompt,
            cache_enabled=kwargs.get("cache", True),
        )
        result = await self.execute(request)
        return LLMResponse(
            content=result.get("content") or "",
            model=result.get("model", "unknown"),
            provider=result.get("provider", "unknown"),
            usage={
                "prompt": result.get("tokens", {}).get("input", 0),
                "completion": result.get("tokens", {}).get("output", 0),
            },
            response_time=result.get("latency_ms", 0) / 1000.0,
            metadata={"cached": result.get("cached", False)},
            cost_usd=result.get("cost", 0.0) or 0.0,
        )


def create_chat_llm_client(
    *,
    provider: Optional[str] = None,
    enable_routing: bool = True,
    enable_cache: bool = True,
    openai_config: Optional[Dict[str, Any]] = None,
    **_: Any,
) -> ChatSimpleGateway:
    """
    Factory for chat services. ``enable_routing`` / ``enable_cache`` are accepted for
    backward compatibility with ``create_llm_client`` call sites; the simple stack has
    no multi-provider router or response cache.
    """
    del enable_routing, enable_cache
    inner = create_simple_client_from_env(
        provider,
        provider_config_extra=openai_config,
    )
    return ChatSimpleGateway(inner)
