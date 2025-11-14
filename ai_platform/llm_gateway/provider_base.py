"""Provider base classes and helpers."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
from typing import Any, AsyncGenerator, Callable, Dict, List, Optional, Union

from .errors import ProviderError, LLMError
from .types import LLMRequest, LLMResponse, ModelCapability, ModelSize, LLMMessage

logger = logging.getLogger(__name__)


class TokenBucket:
    """Simple token bucket (rate limiter)."""

    def __init__(self, rate_per_sec: float, burst: int):
        self.rate = rate_per_sec
        self.capacity = burst
        self.tokens = burst
        self.updated = time.monotonic()
        self._lock = asyncio.Lock()

    async def acquire(self, n: int = 1):
        async with self._lock:
            now = time.monotonic()
            elapsed = now - self.updated
            self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)
            self.updated = now
            while self.tokens < n:
                await asyncio.sleep(max(0.0, (n - self.tokens) / self.rate))
                now = time.monotonic()
                elapsed = now - self.updated
                self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)
                self.updated = now
            self.tokens -= n


class CircuitBreaker:
    """Circuit breaker pattern for provider resilience."""

    def __init__(self, failure_threshold: int = 5, recovery_timeout: float = 60):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.failure_count = 0
        self.last_failure_time: Optional[float] = None
        self.state = "closed"  # closed, open, half-open
        self._lock = asyncio.Lock()

    async def call(self, func: Callable, *args, **kwargs):
        async with self._lock:
            if self.state == "open":
                if self.last_failure_time and (time.time() - self.last_failure_time) > self.recovery_timeout:
                    self.state = "half-open"
                    self.failure_count = 0
                else:
                    raise ProviderError(f"Circuit breaker is open (failures: {self.failure_count})")

        try:
            result = await func(*args, **kwargs)
            async with self._lock:
                if self.state == "half-open":
                    self.state = "closed"
                self.failure_count = 0
            return result
        except Exception:
            async with self._lock:
                self.failure_count += 1
                self.last_failure_time = time.time()
                if self.failure_count >= self.failure_threshold:
                    self.state = "open"
                    logger.warning("Circuit breaker opened after %s failures", self.failure_count)
            raise

    @property
    def is_healthy(self) -> bool:
        return self.state == "closed"


class BaseLLMProvider:
    """Abstract base class for provider implementations."""

    name: str = "base"
    capabilities: List[ModelCapability]
    models: Dict[ModelSize, str]
    pricing: Dict[str, Dict[str, float]]

    def __init__(self, api_key: str, config: Optional[Dict[str, Any]] = None):
        self.api_key = api_key
        self.config = config or {}
        self.capabilities = []
        self.models = {}
        self.pricing = self.config.get("pricing", {})
        rps = float(self.config.get("rps", 0)) or None
        burst = int(self.config.get("burst", 5))
        self._bucket: Optional[TokenBucket] = TokenBucket(rps, burst) if rps else None
        failure_threshold = self.config.get("circuit_breaker_threshold", 5)
        recovery_timeout = self.config.get("circuit_breaker_timeout", 60)
        self._circuit_breaker = CircuitBreaker(failure_threshold, recovery_timeout)
        self._pre_call_hooks: List[Callable] = []
        self._post_call_hooks: List[Callable] = []
        self._error_hooks: List[Callable] = []

    async def _complete_impl(self, request: LLMRequest) -> LLMResponse:
        raise NotImplementedError

    async def complete(self, request: LLMRequest, timeout: float = 30.0) -> LLMResponse:
        start_time = time.time()
        for hook in self._pre_call_hooks:
            await hook(request)
        try:
            await self._throttle()
            async with asyncio.timeout(timeout):
                response = await self._circuit_breaker.call(
                    self._with_retries,
                    lambda: self._complete_impl(request),
                )
            response.response_time = time.time() - start_time
            if response.usage:
                response.cost_usd = self.estimate_cost(
                    model=response.model,
                    prompt_tokens=response.usage.get("prompt", 0),
                    completion_tokens=response.usage.get("completion", 0),
                )
            for hook in self._post_call_hooks:
                await hook(request, response)
            logger.debug("%s completed in %.2fs, tokens: %s", self.name, response.response_time, response.total_tokens)
            return response
        except asyncio.TimeoutError as exc:
            logger.error("%s timed out after %ss", self.name, timeout)
            raise ProviderError(f"Request timed out after {timeout}s") from exc
        except Exception as exc:
            for hook in self._error_hooks:
                await hook(request, exc)
            logger.error("%s failed: %s", self.name, exc)
            raise

    async def chat(self, request: LLMRequest) -> LLMResponse:
        return await self.complete(request)

    async def stream(self, request: LLMRequest) -> AsyncGenerator[str, None]:
        if hasattr(self, "_stream_impl"):
            async for chunk in self._stream_impl(request):
                yield chunk
        else:
            logger.warning("%s does not implement streaming; falling back to complete()", self.name)
            resp = await self.complete(request)
            yield resp.content

    async def embed(self, text: Union[str, List[str]]) -> Union[List[float], List[List[float]]]:
        raise NotImplementedError(f"{self.name} does not support embeddings")

    def supports(self, capability: ModelCapability) -> bool:
        return capability in self.capabilities

    def get_model_for_size(self, size: ModelSize) -> Optional[str]:
        return self.models.get(size, next(iter(self.models.values()), None))

    async def _throttle(self):
        if self._bucket:
            await self._bucket.acquire(1)

    async def _with_retries(self, coro_factory, attempts: int = 3, base_delay: float = 0.25):
        last_exc = None
        for i in range(attempts):
            try:
                return await coro_factory()
            except Exception as exc:
                last_exc = exc
                if i < attempts - 1:
                    jitter = base_delay * (2 ** i) * (0.5 + 0.5 * (i % 2))
                    await asyncio.sleep(jitter)
        raise last_exc

    def estimate_tokens_from_messages(self, messages: List[LLMMessage], model: Optional[str] = None) -> int:
        char_count = sum(len(m.content) for m in messages)
        return int(char_count * 0.75)

    def estimate_tokens_from_text(self, text: str, model: Optional[str] = None) -> int:
        return int(len(text) * 0.75)

    def estimate_cost(self, *, model: Optional[str], prompt_tokens: int, completion_tokens: int) -> float:
        if not model or model not in self.pricing:
            return 0.0
        pricing = self.pricing[model]
        return (prompt_tokens / 1000.0) * pricing.get("in", 0.0) + (completion_tokens / 1000.0) * pricing.get("out", 0.0)

    @staticmethod
    def cache_key(request: LLMRequest) -> str:
        payload = {
            "model": request.model,
            "temp": request.temperature,
            "max": request.max_tokens,
            "top_p": request.top_p,
            "stop": request.stop,
            "system": request.system_prompt,
            "messages": [
                {"role": message.role, "content": message.content}
                for message in (request.messages or [])
            ],
            "prompt": request.prompt,
            "resp_fmt": request.response_format,
        }
        payload_str = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(payload_str.encode()).hexdigest()

    async def health_check(self) -> bool:
        try:
            test_request = LLMRequest(prompt="test", max_tokens=1, temperature=0)
            await self.complete(test_request)
            return True
        except Exception as exc:
            logger.warning("%s health check failed: %s", self.name, exc)
            return False

    @property
    def is_healthy(self) -> bool:
        return self._circuit_breaker.is_healthy

    def add_pre_call_hook(self, hook: Callable):
        self._pre_call_hooks.append(hook)

    def add_post_call_hook(self, hook: Callable):
        self._post_call_hooks.append(hook)

    def add_error_hook(self, hook: Callable):
        self._error_hooks.append(hook)


__all__ = [
    "TokenBucket",
    "CircuitBreaker",
    "BaseLLMProvider",
]
