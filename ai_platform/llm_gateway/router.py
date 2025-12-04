"""
Intelligent LLM Router - Production-ready with all enhancements
Routes requests to optimal provider with caching, fallbacks, and self-healing
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import random
import time
from dataclasses import dataclass
from enum import Enum
from typing import Any, AsyncGenerator, Dict, List, Optional, Tuple

from .provider_base import BaseLLMProvider
from .types import LLMMessage, LLMRequest, LLMResponse
from .errors import ProviderError
from .config import ModelConfig


logger = logging.getLogger(__name__)


def _canonical_functions(functions: Optional[List[Dict[str, Any]]]) -> Optional[List[Dict[str, Any]]]:
    """Return a deterministic copy of functions for hashing/caching."""
    if not functions:
        return None
    try:
        return sorted((dict(func) for func in functions), key=lambda f: f.get("name", ""))
    except Exception:
        # Fallback to original to avoid breaking execution
        return functions


# ------------------------------ Task Taxonomy -------------------------------

class TaskType(Enum):
    """Types of tasks for routing decisions"""
    EXTRACTION = "extraction"          # Structured data extraction
    ANALYSIS = "analysis"              # Complex analysis & reasoning
    GENERATION = "generation"          # Content generation
    CLASSIFICATION = "classification"  # Classification tasks
    SUMMARIZATION = "summarization"    # Document summarization
    VALIDATION = "validation"          # Data validation
    CONVERSATION = "conversation"      # Conversational AI
    REASONING = "reasoning"            # Multi-step reasoning


@dataclass
class RoutingCriteria:
    """Criteria for routing decisions"""
    task_type: TaskType
    context_length: int
    required_accuracy: float = 0.9
    max_latency_ms: Optional[int] = None
    max_cost_usd: Optional[float] = None
    structured_output: bool = False
    streaming_required: bool = False
    compliance_hint: Optional[str] = "any"  # "any" | "aws_only" | "azure_only" | "eu_only"


@dataclass
class ProviderCapability:
    """Provider capabilities for routing decisions"""
    provider_name: str
    model_name: str
    max_context: int
    cost_per_1k_input: float
    cost_per_1k_output: float
    avg_latency_ms: int
    accuracy_score: float  # 0-1 score for task type
    supports_streaming: bool
    supports_json_mode: bool
    supports_function_calling: bool
    region: Optional[str] = None  # For compliance routing


# ------------------------------ Live Controls -------------------------------

class EWMA:
    """Exponentially Weighted Moving Average for latency tracking"""
    
    def __init__(self, alpha: float = 0.3):
        self.alpha = alpha
        self.value: Optional[float] = None
        self._lock = asyncio.Lock()
    
    async def add(self, x: float):
        """Add a new value"""
        async with self._lock:
            if self.value is None:
                self.value = x
            else:
                self.value = self.alpha * x + (1 - self.alpha) * self.value
    
    def get(self, default: float = 0.5) -> float:
        """Get current average"""
        return self.value if self.value is not None else default


class TTLCache:
    """Time-based cache with LRU eviction"""
    
    def __init__(self, ttl: int = 300, maxsize: int = 256):
        self.ttl = ttl
        self.maxsize = maxsize
        self._data: Dict[str, Tuple[float, LLMResponse]] = {}
        self._lock = asyncio.Lock()
        self._hits = 0
        self._misses = 0
    
    async def get(self, key: str) -> Optional[LLMResponse]:
        """Get cached response if valid"""
        # When cache is disabled, short-circuit to miss
        if self.maxsize <= 0:
            return None
        async with self._lock:
            item = self._data.get(key)
            if not item:
                self._misses += 1
                return None
            
            timestamp, response = item
            if time.time() - timestamp > self.ttl:
                # Expired
                del self._data[key]
                self._misses += 1
                return None
            
            # Return a copy with cached flag
            self._hits += 1
            cached_response = LLMResponse(
                content=response.content,
                model=response.model,
                provider=response.provider,
                usage=response.usage.copy(),
                response_time=response.response_time,
                finish_reason=response.finish_reason,
                function_call=response.function_call,
                confidence=response.confidence,
                metadata=response.metadata.copy(),
                cost_usd=response.cost_usd,
                cached=True
            )
            return cached_response
    
    async def set(self, key: str, value: LLMResponse):
        """Cache a response"""
        if self.maxsize <= 0:
            return
        async with self._lock:
            if len(self._data) >= self.maxsize:
                # Evict oldest
                oldest_key = min(self._data.items(), key=lambda x: x[1][0])[0]
                del self._data[oldest_key]
            
            self._data[key] = (time.time(), value)
    
    @property
    def hit_rate(self) -> float:
        """Cache hit rate"""
        total = self._hits + self._misses
        return self._hits / total if total > 0 else 0.0


class RequestDeduplicator:
    """Prevent duplicate in-flight requests"""
    
    def __init__(self):
        self._pending: Dict[str, asyncio.Future] = {}
        self._lock = asyncio.Lock()
    
    async def dedupe(self, key: str, coro):
        """Execute or wait for existing request"""
        async with self._lock:
            if key in self._pending:
                # Wait for existing request
                existing = self._pending[key]
        
        if key in self._pending:
            return await existing
        
        # Create new request
        try:
            future = asyncio.create_future()
        except AttributeError:
            # Fallback for older Python versions
            loop = asyncio.get_event_loop()
            future = loop.create_future()
        async with self._lock:
            self._pending[key] = future
        
        try:
            result = await coro()
            future.set_result(result)
            return result
        except Exception as e:
            future.set_exception(e)
            raise
        finally:
            async with self._lock:
                del self._pending[key]


# --------------------------- Provider Capabilities --------------------------

PROVIDER_CAPABILITIES: Dict[str, ProviderCapability] = {
    # Claude models (Anthropic supports JSON mode)
    "claude-3-5-sonnet-20241022": ProviderCapability(
        provider_name="claude",
        model_name="claude-3-5-sonnet-20241022",
        max_context=200_000,
        cost_per_1k_input=0.003,
        cost_per_1k_output=0.015,
        avg_latency_ms=2_000,
        accuracy_score=0.95,
        supports_streaming=True,
        supports_json_mode=True,
        supports_function_calling=True,
        region="us-east-1"
    ),
    "claude-3-5-haiku-20241022": ProviderCapability(
        provider_name="claude",
        model_name="claude-3-5-haiku-20241022",  # Fixed model name
        max_context=200_000,
        cost_per_1k_input=0.0008,
        cost_per_1k_output=0.004,
        avg_latency_ms=800,
        accuracy_score=0.85,
        supports_streaming=True,
        supports_json_mode=True,
        supports_function_calling=True,
        region="us-east-1"
    ),
    
    # OpenAI models
    "gpt-4o": ProviderCapability(
        provider_name="openai",
        model_name="gpt-4o",
        max_context=128_000,
        cost_per_1k_input=0.0025,
        cost_per_1k_output=0.010,
        avg_latency_ms=1_500,
        accuracy_score=0.93,
        supports_streaming=True,
        supports_json_mode=True,
        supports_function_calling=True,
        region="us-east-1"
    ),
    "gpt-4o-mini": ProviderCapability(
        provider_name="openai",
        model_name="gpt-4o-mini",
        max_context=128_000,
        cost_per_1k_input=0.00015,
        cost_per_1k_output=0.0006,
        avg_latency_ms=500,
        accuracy_score=0.80,
        supports_streaming=True,
        supports_json_mode=True,
        supports_function_calling=True,
        region="us-east-1"
    ),
}

# Task-specific model preferences
TASK_PREFERENCES: Dict[TaskType, List[str]] = {
    TaskType.EXTRACTION: ["claude-3-5-sonnet-20241022", "gpt-4o"],  # Best for structured data
    TaskType.ANALYSIS: ["claude-3-5-sonnet-20241022", "gpt-4o"],
    TaskType.GENERATION: ["gpt-4o", "claude-3-5-sonnet-20241022"],
    TaskType.CLASSIFICATION: ["gpt-4o-mini", "claude-3-5-haiku-20241022"],  # Fast & cheap
    TaskType.SUMMARIZATION: ["claude-3-5-haiku-20241022", "gpt-4o-mini"],
    TaskType.VALIDATION: ["gpt-4o-mini", "claude-3-5-haiku-20241022"],
    TaskType.CONVERSATION: ["gpt-4o", "claude-3-5-sonnet-20241022"],
    TaskType.REASONING: ["claude-3-5-sonnet-20241022", "gpt-4o"],  # Best reasoning
}


# ------------------------------ The Router ----------------------------------

class IntelligentRouter:
    """
    Production-ready router with caching, fallbacks, and self-healing.
    Features:
    - EWMA latency tracking for dynamic routing
    - TTL cache with smart eviction
    - JSON self-healing for structured outputs
    - Request deduplication
    - Parallel fallback support
    - Compliance-based routing
    - Cost optimization
    """
    
    def __init__(
        self,
        providers: Dict[str, BaseLLMProvider],
        model_config: Optional[ModelConfig] = None,
        cache_ttl: int = 300,
        cache_size: int = 256,
        enable_dedup: bool = True
    ):
        self.providers = providers
        self.model_config = model_config or ModelConfig()
        self.logger = logging.getLogger(__name__)
        
        # Metrics and tracking
        self._routing_history: List[Dict[str, Any]] = []
        self._provider_errors: Dict[str, List[Tuple[float, str]]] = {}
        
        # Live controls
        self.ewma: Dict[str, EWMA] = {name: EWMA() for name in providers.keys()}
        self.cache = TTLCache(ttl=cache_ttl, maxsize=cache_size)
        self.deduplicator = RequestDeduplicator() if enable_dedup else None
        
        # Start health monitor
        self._health_task: Optional[asyncio.Task] = None
    
    async def start(self):
        """Start background tasks"""
        if not self._health_task:
            self._health_task = asyncio.create_task(self._health_monitor())
    
    async def stop(self):
        """Stop background tasks"""
        if self._health_task:
            self._health_task.cancel()
            try:
                await self._health_task
            except asyncio.CancelledError:
                pass
    
    # ------------------------- Selection Logic --------------------------
    
    def _get_candidates(self, criteria: RoutingCriteria) -> List[ProviderCapability]:
        """Get viable provider candidates based on criteria"""
        
        # Get task-preferred models
        preferred_models = TASK_PREFERENCES.get(
            criteria.task_type,
            list(PROVIDER_CAPABILITIES.keys())
        )
        
        candidates: List[ProviderCapability] = []
        
        for model_name in preferred_models:
            cap = PROVIDER_CAPABILITIES.get(model_name)
            if not cap:
                continue
            
            # Check provider availability
            if cap.provider_name not in self.providers:
                continue
            
            provider = self.providers[cap.provider_name]
            
            # Check health
            if not provider.is_healthy:
                continue
            
            # Check compliance
            if criteria.compliance_hint != "any":
                if criteria.compliance_hint == "aws_only" and cap.provider_name != "claude":
                    continue
                if criteria.compliance_hint == "azure_only" and cap.provider_name != "openai":
                    continue
                if criteria.compliance_hint == "eu_only" and cap.region not in ["eu-west-1", "europe"]:
                    continue
            
            # Check context length
            if criteria.context_length > cap.max_context:
                continue
            
            # Check features
            if criteria.structured_output and not cap.supports_json_mode:
                continue
            if criteria.streaming_required and not cap.supports_streaming:
                continue
            
            candidates.append(cap)
        
        return candidates
    
    def _score_candidate(self, cap: ProviderCapability, criteria: RoutingCriteria) -> float:
        """Score a candidate provider based on criteria"""
        score = 0.0
        
        # 1. Accuracy (40% weight)
        required_accuracy = max(0.01, criteria.required_accuracy)
        accuracy_score = min(1.0, cap.accuracy_score / required_accuracy)
        score += accuracy_score * 0.40
        
        # 2. Cost (30% weight)
        if criteria.max_cost_usd:
            estimated_cost = self._estimate_cost(criteria, cap)
            if estimated_cost <= criteria.max_cost_usd:
                cost_score = 1.0 - (estimated_cost / criteria.max_cost_usd)
                score += cost_score * 0.30
        else:
            # Normalize cost across all models
            max_cost = max(
                c.cost_per_1k_input + c.cost_per_1k_output
                for c in PROVIDER_CAPABILITIES.values()
            )
            model_cost = cap.cost_per_1k_input + cap.cost_per_1k_output
            cost_score = 1.0 - (model_cost / max_cost)
            score += cost_score * 0.30
        
        # 3. Latency (20% weight) - Use EWMA if available
        ewma_latency = self.ewma[cap.provider_name].get(default=cap.avg_latency_ms / 1000.0)
        actual_latency_ms = int(ewma_latency * 1000)
        
        if criteria.max_latency_ms:
            if actual_latency_ms <= criteria.max_latency_ms:
                latency_score = 1.0 - (actual_latency_ms / criteria.max_latency_ms)
                score += latency_score * 0.20
        else:
            max_latency = max(c.avg_latency_ms for c in PROVIDER_CAPABILITIES.values())
            latency_score = 1.0 - (actual_latency_ms / max_latency)
            score += latency_score * 0.20
        
        # 4. Features (10% weight)
        feature_score = 0.0
        if criteria.structured_output and cap.supports_json_mode:
            feature_score += 0.5
        if cap.supports_function_calling:
            feature_score += 0.3
        if cap.supports_streaming:
            feature_score += 0.2
        score += feature_score * 0.10
        
        return score
    
    def _estimate_cost(self, criteria: RoutingCriteria, cap: ProviderCapability) -> float:
        """Estimate cost for a request"""
        # Better token estimation (0.75 tokens per char)
        input_tokens = int(criteria.context_length * 0.75)
        
        # Estimate output tokens based on task type
        output_tokens = 500  # Default
        if criteria.task_type == TaskType.EXTRACTION:
            output_tokens = 200
        elif criteria.task_type == TaskType.GENERATION:
            output_tokens = 1000
        elif criteria.task_type == TaskType.SUMMARIZATION:
            output_tokens = max(200, int(criteria.context_length * 0.1))
        elif criteria.task_type == TaskType.CLASSIFICATION:
            output_tokens = 50
        
        input_cost = (input_tokens / 1000.0) * cap.cost_per_1k_input
        output_cost = (output_tokens / 1000.0) * cap.cost_per_1k_output
        
        return input_cost + output_cost
    
    def route(
        self,
        criteria: RoutingCriteria,
        fallback_model: Optional[str] = None
    ) -> Tuple[BaseLLMProvider, str]:
        """Select optimal provider and model"""
        
        candidates = self._get_candidates(criteria)
        
        # Use fallback if no candidates
        if not candidates:
            if fallback_model and fallback_model in PROVIDER_CAPABILITIES:
                cap = PROVIDER_CAPABILITIES[fallback_model]
                provider = self.providers.get(cap.provider_name)
                if provider:
                    return provider, cap.model_name
            
            # Last resort default
            return self._get_default_provider()
        
        # Score and rank candidates
        scored = [
            (self._score_candidate(cap, criteria), cap)
            for cap in candidates
        ]
        scored.sort(key=lambda x: x[0], reverse=True)
        
        # Select best
        score, best_cap = scored[0]
        
        # Log routing decision
        self._log_routing(criteria, best_cap, score)
        
        return self.providers[best_cap.provider_name], best_cap.model_name
    
    def _get_default_provider(self) -> Tuple[BaseLLMProvider, str]:
        """Get default provider as last resort"""
        if "claude" in self.providers:
            return self.providers["claude"], "claude-3-5-sonnet-20241022"
        if "openai" in self.providers:
            return self.providers["openai"], "gpt-4o-mini"
        
        # Absolute last resort
        provider_name = next(iter(self.providers))
        return self.providers[provider_name], "gpt-4o-mini"
    
    def _log_routing(self, criteria: RoutingCriteria, cap: ProviderCapability, score: float):
        """Log routing decision for analytics"""
        decision = {
            "timestamp": time.time(),
            "task_type": criteria.task_type.value,
            "context_length": criteria.context_length,
            "selected_model": cap.model_name,
            "provider": cap.provider_name,
            "score": score,
            "estimated_cost": self._estimate_cost(criteria, cap),
            "estimated_latency_ms": int(self.ewma[cap.provider_name].get(cap.avg_latency_ms / 1000) * 1000),
        }
        self._routing_history.append(decision)
        
        self.logger.info(
            f"Routed {criteria.task_type.value} → {cap.model_name} "
            f"(score={score:.2f}, cost=${decision['estimated_cost']:.4f})"
        )
    
    # ------------------------- Execution Logic --------------------------
    
    def _cache_key(self, request: LLMRequest, model_name: str) -> str:
        """Generate cache key for request"""
        payload = {
            "model": model_name,
            "system": request.system_prompt,
            "messages": [
                {"role": m.role, "content": m.content}
                for m in (request.messages or [])
            ],
            "prompt": request.prompt,
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
            "top_p": request.top_p,
            "stop": request.stop,
            "json_mode": bool(request.response_format),
            "functions": _canonical_functions(request.functions),
        }
        
        # Use SHA256 for consistent hashing
        payload_str = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(payload_str.encode()).hexdigest()
    
    async def chat(
        self,
        criteria: RoutingCriteria,
        request: LLMRequest,
        enable_fallback: bool = True,
        max_retries: int = 3
    ) -> LLMResponse:
        """
        Execute request with caching, fallbacks, and self-healing.
        
        Features:
        - Response caching
        - Request deduplication
        - JSON self-healing for structured outputs
        - Automatic fallback to other providers
        - Cost tracking
        """
        
        # Get ranked candidates
        candidates = self._get_candidates(criteria)
        if not candidates:
            provider, model = self._get_default_provider()
            candidates = [PROVIDER_CAPABILITIES.get(model, 
                ProviderCapability(
                    provider.name, model, 128_000, 0, 0, 1000, 0.5, 
                    True, True, True
                )
            )]
        
        scored = [
            (self._score_candidate(cap, criteria), cap)
            for cap in candidates
        ]
        scored.sort(key=lambda x: x[0], reverse=True)
        
        # Try providers in order
        last_error: Optional[Exception] = None
        attempts = 0
        
        for score, cap in scored:
            if not enable_fallback and attempts > 0:
                break
            
            if attempts >= max_retries:
                break
            
            attempts += 1
            provider = self.providers[cap.provider_name]
            model_name = cap.model_name
            
            # Check cache
            cache_key = self._cache_key(request, model_name)
            if not request.stream:
                cached = await self.cache.get(cache_key)
                if cached:
                    self.logger.info(f"Cache hit for {model_name}")
                    return cached
            
            # Deduplicate if enabled
            if self.deduplicator and not request.stream:
                try:
                    return await self.deduplicator.dedupe(
                        cache_key,
                        lambda: self._execute_request(
                            provider, model_name, request, criteria, cap
                        )
                    )
                except Exception as e:
                    last_error = e
                    continue
            
            # Direct execution
            try:
                response = await self._execute_request(
                    provider, model_name, request, criteria, cap
                )
                
                # Cache successful response
                if not request.stream:
                    await self.cache.set(cache_key, response)
                
                return response
                
            except Exception as e:
                last_error = e
                self._record_error(cap.provider_name, str(e))
                
                # Small delay before fallback
                if enable_fallback and attempts < len(scored):
                    await asyncio.sleep(0.1 + random.random() * 0.2)
                continue
        
        # All providers failed
        raise ProviderError(f"All providers failed. Last error: {last_error}")
    
    async def _execute_request(
        self,
        provider: BaseLLMProvider,
        model_name: str,
        request: LLMRequest,
        criteria: RoutingCriteria,
        cap: ProviderCapability
    ) -> LLMResponse:
        """Execute request with JSON self-healing"""
        
        start_time = time.perf_counter()
        
        # Set model in request
        request.model = model_name
        
        try:
            # Execute request
            response = await provider.chat(request)

            # JSON self-healing only for structured mode (skip for natural conversations)
            # NEW: Check response_mode to allow natural text responses without JSON enforcement
            response_mode = request.response_mode or request.metadata.get("response_mode", "auto")
            if response_mode != "natural" and (request.response_format or criteria.structured_output):
                response = await self._ensure_valid_json(
                    provider, request, response
                )
            
            # Track latency
            latency = time.perf_counter() - start_time
            await self.ewma[cap.provider_name].add(latency)
            
            # Log success
            self.logger.debug(
                f"{cap.provider_name}/{model_name} completed in {latency:.2f}s"
            )
            
            return response
            
        except Exception as e:
            # Track failure latency
            latency = time.perf_counter() - start_time
            await self.ewma[cap.provider_name].add(latency * 2)  # Penalize failures
            raise
    
    async def _ensure_valid_json(
        self,
        provider: BaseLLMProvider,
        request: LLMRequest,
        response: LLMResponse
    ) -> LLMResponse:
        """Ensure response contains valid JSON, with one self-heal attempt"""
        from ai_platform.llm_gateway.parser.json_parser import JSONParser
        
        json_parser = JSONParser()
        
        # Try to parse JSON using the robust parser
        parse_result = json_parser.parse(response.content)
        if parse_result.success:
            response.metadata["json"] = parse_result.data
            if parse_result.metadata and parse_result.metadata.get("auto_fixed"):
                response.metadata["json_auto_fixed"] = True
            return response
        
        # If parser found JSON but couldn't fix it, log the error
        self.logger.warning(
            f"JSON parse failed: {parse_result.error}",
            extra={
                "response_preview": response.content[:500],
                "response_full": response.content,  # Log full content for debugging
                "error": parse_result.error,
            }
        )
        
        # Self-heal attempt
        self.logger.warning("Invalid JSON response, attempting self-heal")
        
        # Create follow-up request
        heal_messages = list(request.messages) if request.messages else []
        if request.prompt:
            heal_messages.append(LLMMessage(role="user", content=request.prompt))
        
        heal_messages.extend([
            LLMMessage(role="assistant", content=response.content),
            LLMMessage(
                role="user",
                content="The previous response was not valid JSON. "
                        "Please provide ONLY valid JSON matching the schema, "
                        "with no additional text or markdown. "
                        "CRITICAL: Ensure all strings are properly quoted and closed, "
                        "all commas are present between object properties, "
                        "and all braces/brackets are properly matched. "
                        "Return ONLY the raw JSON object, nothing else."
            )
        ])
        
        heal_request = LLMRequest(
            messages=heal_messages,
            model=request.model,
            temperature=0.1,  # Lower temperature for correction
            max_tokens=request.max_tokens,
            response_format={"type": "json_object"} if provider.name == "openai" else None
        )
        
        # Try once more
        try:
            healed_response = await provider.chat(heal_request)
            
            # Try parsing the healed response
            healed_parse_result = json_parser.parse(healed_response.content)
            if healed_parse_result.success:
                healed_response.metadata["json"] = healed_parse_result.data
                healed_response.metadata["self_healed"] = True
                return healed_response
            else:
                self.logger.error(
                    f"JSON self-heal failed: {healed_parse_result.error}",
                    extra={
                        "original_error": parse_result.error,
                        "original_content": response.content,  # Log full original content
                        "healed_preview": healed_response.content[:500],
                        "healed_content": healed_response.content,  # Log full healed content
                    }
                )
        except Exception as e:
            self.logger.error(
                f"JSON self-heal request failed: {e}",
                extra={"original_error": parse_result.error},
                exc_info=True
            )
        
        # Give up - return original response but mark it as invalid
        response.metadata["json_parse_error"] = parse_result.error
        self.logger.error(
            f"JSON self-heal failed, returning original response with parse error",
            extra={
                "error": parse_result.error,
                "response_preview": response.content[:500]
            }
        )
        return response
    
    async def stream(
        self,
        criteria: RoutingCriteria,
        request: LLMRequest,
        enable_fallback: bool = True
    ) -> AsyncGenerator[str, None]:
        """Stream response with fallback support"""
        
        # Get candidates
        candidates = self._get_candidates(criteria)
        scored = [
            (self._score_candidate(cap, criteria), cap)
            for cap in candidates
        ]
        scored.sort(key=lambda x: x[0], reverse=True)
        
        last_error = None
        
        for score, cap in scored:
            provider = self.providers[cap.provider_name]
            request.model = cap.model_name
            
            try:
                start_time = time.perf_counter()
                
                async for chunk in provider.stream(request):
                    yield chunk
                
                # Track successful latency
                latency = time.perf_counter() - start_time
                await self.ewma[cap.provider_name].add(latency)
                return
                
            except Exception as e:
                last_error = e
                self._record_error(cap.provider_name, str(e))
                
                if not enable_fallback:
                    raise
                
                # Small delay before fallback
                await asyncio.sleep(0.1 + random.random() * 0.2)
                continue
        
        raise ProviderError(f"All providers failed (streaming): {last_error}")
    
    # ------------------------- Monitoring --------------------------
    
    async def _health_monitor(self):
        """Periodic health checks for providers"""
        while True:
            try:
                await asyncio.sleep(30)  # Check every 30 seconds
                
                for name, provider in self.providers.items():
                    try:
                        # Quick health check
                        is_healthy = await asyncio.wait_for(
                            provider.health_check(),
                            timeout=5.0
                        )
                        
                        if not is_healthy:
                            self.logger.warning(f"Provider {name} health check failed")
                            
                    except asyncio.TimeoutError:
                        self.logger.warning(f"Provider {name} health check timed out")
                    except Exception as e:
                        self.logger.error(f"Provider {name} health check error: {e}")
                        
            except asyncio.CancelledError:
                break
            except Exception as e:
                self.logger.error(f"Health monitor error: {e}")
                await asyncio.sleep(60)  # Back off on error
    
    def _record_error(self, provider_name: str, error: str):
        """Record provider error for tracking"""
        if provider_name not in self._provider_errors:
            self._provider_errors[provider_name] = []
        
        self._provider_errors[provider_name].append((time.time(), error))
        
        # Keep only last 10 errors
        self._provider_errors[provider_name] = self._provider_errors[provider_name][-10:]
    
    def get_routing_stats(self) -> Dict[str, Any]:
        """Get routing statistics"""
        if not self._routing_history:
            return {
                "total_requests": 0,
                "cache_hit_rate": self.cache.hit_rate,
            }
        
        stats = {
            "total_requests": len(self._routing_history),
            "cache_hit_rate": self.cache.hit_rate,
            "by_task_type": {},
            "by_model": {},
            "by_provider": {},
            "avg_cost": 0.0,
            "avg_latency": 0.0,
            "errors": self._provider_errors,
        }
        
        for decision in self._routing_history:
            task = decision["task_type"]
            model = decision["selected_model"]
            provider = decision["provider"]
            
            stats["by_task_type"][task] = stats["by_task_type"].get(task, 0) + 1
            stats["by_model"][model] = stats["by_model"].get(model, 0) + 1
            stats["by_provider"][provider] = stats["by_provider"].get(provider, 0) + 1
            stats["avg_cost"] += decision["estimated_cost"]
            stats["avg_latency"] += decision["estimated_latency_ms"]
        
        n = len(self._routing_history)
        stats["avg_cost"] /= n
        stats["avg_latency"] /= n
        
        return stats
    
    async def parallel_chat(
        self,
        criteria: RoutingCriteria,
        request: LLMRequest,
        max_parallel: int = 2
    ) -> LLMResponse:
        """
        Execute request on multiple providers in parallel.
        Returns first successful response.
        """
        
        # Get top candidates
        candidates = self._get_candidates(criteria)
        scored = [
            (self._score_candidate(cap, criteria), cap)
            for cap in candidates
        ]
        scored.sort(key=lambda x: x[0], reverse=True)
        
        # Take top N
        top_candidates = scored[:max_parallel]
        
        if not top_candidates:
            # Fallback to serial execution
            return await self.chat(criteria, request)
        
        # Create parallel tasks
        tasks = []
        for score, cap in top_candidates:
            provider = self.providers[cap.provider_name]
            req_copy = LLMRequest(**request.__dict__)
            req_copy.model = cap.model_name
            
            task = asyncio.create_task(
                self._execute_request(
                    provider, cap.model_name, req_copy, criteria, cap
                )
            )
            tasks.append((task, cap))
        
        # Race them
        done, pending = await asyncio.wait(
            [t for t, _ in tasks],
            return_when=asyncio.FIRST_COMPLETED
        )
        
        # Cancel pending
        for task in pending:
            task.cancel()
        
        # Get result
        completed_task = done.pop()
        
        try:
            return completed_task.result()
        except Exception as e:
            # All failed, try remaining
            if pending:
                for task in pending:
                    try:
                        await task
                        return task.result()
                    except:
                        continue
            
            raise ProviderError(f"All parallel providers failed: {e}")
