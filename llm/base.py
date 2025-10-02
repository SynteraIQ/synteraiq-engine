"""
Base LLM Provider Interface (production-ready skeleton)
"""

from __future__ import annotations

import asyncio
import time
import json
import hashlib
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, AsyncGenerator, Dict, List, Optional, Union, Literal, Callable

logger = logging.getLogger(__name__)


# --------------------------- enums & message types ---------------------------

class ModelCapability(Enum):
    CHAT = "chat"
    COMPLETION = "completion"
    EMBEDDING = "embedding"
    FUNCTION_CALLING = "function_calling"
    VISION = "vision"
    STREAMING = "streaming"


class ModelSize(Enum):
    SMALL = "small"      # Fast/cheap
    MEDIUM = "medium"    # Balanced
    LARGE = "large"      # Highest quality


Role = Literal["system", "user", "assistant"]


@dataclass
class FunctionCall:
    """Structured function call with validation."""
    name: str
    arguments: Dict[str, Any]
    
    def validate(self, function_schema: Optional[Dict] = None) -> bool:
        """Validate function call against schema if provided."""
        if not function_schema:
            return True
        # TODO: Add JSON schema validation
        return True


@dataclass
class LLMMessage:
    role: Role
    content: str
    name: Optional[str] = None
    function_call: Optional[FunctionCall] = None


# ------------------------------ request/response -----------------------------

@dataclass
class LLMRequest:
    # Either messages (chat) or prompt (completion)
    prompt: Optional[str] = None
    messages: Optional[List[LLMMessage]] = None

    # Common params
    model: Optional[str] = None
    temperature: float = 0.7
    max_tokens: Optional[int] = None
    top_p: float = 1.0
    stop: Optional[List[str]] = None

    # System prompt (will be prepended to messages)
    system_prompt: Optional[str] = None

    # Advanced
    functions: Optional[List[Dict[str, Any]]] = None
    response_format: Optional[Dict[str, Any]] = None  # e.g., {"type":"json_object"}

    # Router/observability hints (ignored by providers if unused)
    task: Optional[str] = None               # "creative" | "extraction" | ...
    priority: Optional[str] = None           # "quality" | "speed" | "cost"
    input_char_count: int = 0
    compliance_hint: Optional[str] = None    # "aws_only" | "azure_only" | "any"
    stream: bool = False

    # Metadata
    user_id: Optional[str] = None
    request_id: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_messages(self) -> List[LLMMessage]:
        """Normalize to chat messages."""
        msgs: List[LLMMessage] = []
        if self.system_prompt:
            msgs.append(LLMMessage(role="system", content=self.system_prompt))
        if self.messages:
            msgs.extend(self.messages)
        elif self.prompt:
            msgs.append(LLMMessage(role="user", content=self.prompt))
        return msgs


@dataclass
class LLMResponse:
    content: str
    model: str
    provider: str

    usage: Dict[str, int] = field(default_factory=dict)  # {"prompt": x, "completion": y, "total_tokens": z}
    response_time: float = 0.0
    finish_reason: Optional[str] = None  # "stop", "length", "tool_calls", etc.
    function_call: Optional[FunctionCall] = None

    # Extras
    confidence: float = 1.0
    metadata: Dict[str, Any] = field(default_factory=dict)
    cost_usd: float = 0.0
    cached: bool = False

    @property
    def total_tokens(self) -> int:
        return self.usage.get("total_tokens", self.usage.get("prompt", 0) + self.usage.get("completion", 0))

    @property
    def is_complete(self) -> bool:
        return self.finish_reason in (None, "stop")


# ----------------------------- base provider --------------------------------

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
        """Execute function with circuit breaker protection."""
        async with self._lock:
            # Check if circuit should be reset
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
        except Exception as e:
            async with self._lock:
                self.failure_count += 1
                self.last_failure_time = time.time()
                if self.failure_count >= self.failure_threshold:
                    self.state = "open"
                    logger.warning(f"Circuit breaker opened after {self.failure_count} failures")
            raise
    
    @property
    def is_healthy(self) -> bool:
        return self.state == "closed"


class BaseLLMProvider(ABC):
    """
    Abstract base for providers. Subclasses implement `complete()` and, if needed,
    override `chat()`/`stream()`/`embed()`. This class provides:
      - token-bucket rate limiting
      - retry helper with exponential backoff + jitter
      - rough token & cost estimation helpers
      - unified signatures used by the router
    """

    name: str = "base"
    capabilities: List[ModelCapability]
    models: Dict[ModelSize, str]              # size → model name mapping
    pricing: Dict[str, Dict[str, float]]      # {model: {"in": $, "out": $} per 1k tokens}

    def __init__(self, api_key: str, config: Optional[Dict[str, Any]] = None):
        self.api_key = api_key
        self.config = config or {}
        self.capabilities = []
        self.models = {}
        self.pricing = self.config.get("pricing", {})
        
        # Rate limiting
        rps = float(self.config.get("rps", 0)) or None
        burst = int(self.config.get("burst", 5))
        self._bucket: Optional[TokenBucket] = TokenBucket(rps, burst) if rps else None
        
        # Circuit breaker
        failure_threshold = self.config.get("circuit_breaker_threshold", 5)
        recovery_timeout = self.config.get("circuit_breaker_timeout", 60)
        self._circuit_breaker = CircuitBreaker(failure_threshold, recovery_timeout)
        
        # Observability hooks
        self._pre_call_hooks: List[Callable] = []
        self._post_call_hooks: List[Callable] = []
        self._error_hooks: List[Callable] = []

    # ----- abstract / overridable -----

    @abstractmethod
    async def _complete_impl(self, request: LLMRequest) -> LLMResponse:
        """Implementation of completion call - override this in subclasses."""
        ...
    
    async def complete(self, request: LLMRequest, timeout: float = 30.0) -> LLMResponse:
        """Complete with observability, rate limiting, circuit breaker, and timeout."""
        start_time = time.time()
        
        # Pre-call hooks
        for hook in self._pre_call_hooks:
            await hook(request)
        
        try:
            # Rate limiting
            await self._throttle()
            
            # Execute with timeout, circuit breaker and retries
            async with asyncio.timeout(timeout):
                response = await self._circuit_breaker.call(
                    self._with_retries,
                    lambda: self._complete_impl(request)
                )
            
            # Calculate response time and cost
            response.response_time = time.time() - start_time
            if response.usage:
                response.cost_usd = self.estimate_cost(
                    model=response.model,
                    prompt_tokens=response.usage.get("prompt", 0),
                    completion_tokens=response.usage.get("completion", 0)
                )
            
            # Post-call hooks
            for hook in self._post_call_hooks:
                await hook(request, response)
            
            # Log success
            logger.debug(f"{self.name} completed in {response.response_time:.2f}s, tokens: {response.total_tokens}")
            
            return response
            
        except asyncio.TimeoutError:
            logger.error(f"{self.name} timed out after {timeout}s")
            raise ProviderError(f"Request timed out after {timeout}s")
            
        except Exception as e:
            # Error hooks
            for hook in self._error_hooks:
                await hook(request, e)
            
            logger.error(f"{self.name} failed: {str(e)}")
            raise

    # Not abstract on purpose: default chat → complete
    async def chat(self, request: LLMRequest) -> LLMResponse:
        return await self.complete(request)

    # Streaming with proper implementation check
    async def stream(self, request: LLMRequest) -> AsyncGenerator[str, None]:
        """Stream response chunks. Override _stream_impl in subclasses for real streaming."""
        if hasattr(self, '_stream_impl'):
            async for chunk in self._stream_impl(request):
                yield chunk
        else:
            # Fallback: non-streaming behavior
            logger.warning(f"{self.name} doesn't implement streaming, falling back to complete()")
            resp = await self.complete(request)
            yield resp.content

    @abstractmethod
    async def embed(self, text: Union[str, List[str]]) -> Union[List[float], List[List[float]]]:
        raise NotImplementedError(f"{self.name} does not support embeddings")

    # ----- helpers for subclasses/router -----

    def supports(self, capability: ModelCapability) -> bool:
        return capability in self.capabilities

    def get_model_for_size(self, size: ModelSize) -> Optional[str]:
        return self.models.get(size, next(iter(self.models.values()), None))

    async def _throttle(self):
        if self._bucket:
            await self._bucket.acquire(1)

    async def _with_retries(self, coro_factory, attempts: int = 3, base_delay: float = 0.25):
        """Retry wrapper with exponential backoff + jitter."""
        last_exc = None
        for i in range(attempts):
            try:
                return await coro_factory()
            except Exception as e:
                last_exc = e
                if i < attempts - 1:
                    jitter = base_delay * (2 ** i) * (0.5 + 0.5 * (i % 2))
                    await asyncio.sleep(jitter)
        raise last_exc

    def estimate_tokens_from_messages(self, messages: List[LLMMessage], model: Optional[str] = None) -> int:
        """Estimate tokens with model-aware calculation."""
        # TODO: Override in provider subclasses with proper tokenizer (tiktoken for OpenAI, etc.)
        # Better default: ~0.75 tokens per character for English text
        char_count = sum(len(m.content) for m in messages)
        return int(char_count * 0.75)

    def estimate_tokens_from_text(self, text: str, model: Optional[str] = None) -> int:
        """Estimate tokens for text. Override in subclasses for accurate counting."""
        # More accurate default for English text
        return int(len(text) * 0.75)

    def estimate_cost(self, *, model: Optional[str], prompt_tokens: int, completion_tokens: int) -> float:
        """Estimate USD cost using provider pricing map."""
        if not model or model not in self.pricing:
            return 0.0
        p = self.pricing[model]
        return (prompt_tokens / 1000.0) * p.get("in", 0.0) + (completion_tokens / 1000.0) * p.get("out", 0.0)

    @staticmethod
    def cache_key(request: LLMRequest) -> str:
        """Generate stable cache key using SHA256 for performance."""
        payload = {
            "model": request.model,
            "temp": request.temperature,
            "max": request.max_tokens,
            "top_p": request.top_p,
            "stop": request.stop,
            "system": request.system_prompt,
            "messages": [{"role": m.role, "content": m.content} for m in (request.messages or [])],
            "prompt": request.prompt,
            "resp_fmt": request.response_format,
        }
        payload_str = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(payload_str.encode()).hexdigest()
    
    async def health_check(self) -> bool:
        """Check if provider is healthy and accessible."""
        try:
            test_request = LLMRequest(
                prompt="test",
                max_tokens=1,
                temperature=0
            )
            await self.complete(test_request)
            return True
        except Exception as e:
            logger.warning(f"{self.name} health check failed: {e}")
            return False
    
    @property
    def is_healthy(self) -> bool:
        """Check circuit breaker health status."""
        return self._circuit_breaker.is_healthy
    
    def add_pre_call_hook(self, hook: Callable):
        """Add a pre-call observability hook."""
        self._pre_call_hooks.append(hook)
    
    def add_post_call_hook(self, hook: Callable):
        """Add a post-call observability hook."""
        self._post_call_hooks.append(hook)
    
    def add_error_hook(self, hook: Callable):
        """Add an error observability hook."""
        self._error_hooks.append(hook)


# ------------------------------ exceptions ----------------------------------

class LLMError(Exception): ...
class RateLimitError(LLMError): ...
class InvalidRequestError(LLMError): ...
class ProviderError(LLMError): ...
