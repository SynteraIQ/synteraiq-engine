"""
Enhanced Base Agent Class - Production-ready foundation for all AI agents

🔒 LOCKED FILE - PRODUCTION READY
================================
This file has been reviewed and locked. Do not modify without team approval.
Last review: 2024-01-15
Reviewer: System Architecture Team

Key Features:
- Async-safe TTL caching with LRU eviction
- Circuit breaker pattern with monotonic timing
- Request-scoped dependency injection
- OpenTelemetry tracing support
- Prometheus metrics export
- Middleware pipeline (sync/async)
- Batch processing with concurrency control
- Structured logging with request IDs
- Priority-based request processing
- Cache bypass capability
"""

import asyncio
import hashlib
import json
import logging
import time
import uuid
from abc import ABC, abstractmethod
from collections import defaultdict
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple, Union, Mapping, Awaitable
from enum import Enum

from ..agent_types import AgentType

# Type aliases for middleware (defined after classes are declared)
PreProcessor = Callable[["AgentRequest"], Union["AgentRequest", Awaitable["AgentRequest"]]]
PostProcessor = Callable[["AgentResponse"], Union["AgentResponse", Awaitable["AgentResponse"]]]


class Priority(Enum):
    """Request priority levels"""
    LOW = 1
    NORMAL = 2
    HIGH = 3
    CRITICAL = 4


@dataclass
class AgentRequest:
    """Request structure for agent processing"""
    context: Union[str, Dict[str, Any], Mapping[str, Any]]  # Flexible context type
    task_type: str
    parameters: Dict[str, Any]
    metadata: Optional[Dict[str, Any]] = None
    priority: Priority = Priority.NORMAL  # Add priority support
    request_id: Optional[str] = None  # Add request tracking
    
    def get_context_as_dict(self) -> Dict[str, Any]:
        """Helper to get context as dictionary"""
        if isinstance(self.context, str):
            return {"text": self.context}
        elif isinstance(self.context, Mapping):
            return dict(self.context)
        return self.context
    
    def get_context_as_str(self) -> str:
        """Helper to get context as string"""
        if isinstance(self.context, str):
            return self.context
        elif isinstance(self.context, (dict, Mapping)):
            return json.dumps(dict(self.context))
        return str(self.context)


@dataclass
class AgentResponse:
    """Response structure from agent processing"""
    result: Any
    confidence: float
    reasoning: str
    metadata: Optional[Dict[str, Any]] = None
    processing_time: Optional[float] = None
    error: Optional[str] = None
    cached: bool = False
    request_id: Optional[str] = None  # Link to request
    warnings: Optional[List[str]] = None  # Add warnings
    
    def is_successful(self) -> bool:
        """Check if response is successful"""
        return self.error is None and self.result is not None
    
    def add_warning(self, warning: str):
        """Add a warning to the response"""
        if self.warnings is None:
            self.warnings = []
        self.warnings.append(warning)


@dataclass
class AgentCapability:
    """Describes what an agent can do"""
    name: str
    description: str
    input_schema: Dict[str, Any]
    output_schema: Dict[str, Any]
    supports_batch: bool = False
    max_batch_size: int = 10  # Add batch size limit
    timeout: Optional[float] = None  # Add timeout support
    required_dependencies: Optional[List[str]] = None  # Add dependency requirements


class TTLCache:
    """Async-safe TTL cache implementation"""
    
    def __init__(self, maxsize: int = 100, ttl: int = 3600):
        self.maxsize = maxsize
        self.ttl = ttl
        self._cache: Dict[str, Tuple[Any, float]] = {}
        self._lock = asyncio.Lock()
        
    async def aget(self, key: str) -> Optional[Any]:
        """Get item from cache if not expired (async-safe)"""
        async with self._lock:
            if key in self._cache:
                value, timestamp = self._cache[key]
                if time.monotonic() - timestamp < self.ttl:
                    return value
                else:
                    del self._cache[key]
            return None
    
    async def aset(self, key: str, value: Any):
        """Set item in cache with current timestamp (async-safe)"""
        async with self._lock:
            # Simple LRU: remove oldest if at capacity
            if len(self._cache) >= self.maxsize:
                oldest_key = min(self._cache.keys(), 
                               key=lambda k: self._cache[k][1])
                del self._cache[oldest_key]
            self._cache[key] = (value, time.monotonic())
    
    async def aclear(self):
        """Clear all cache entries (async-safe)"""
        async with self._lock:
            self._cache.clear()


class CircuitBreaker:
    """Thread-safe circuit breaker pattern implementation"""
    
    def __init__(self, failure_threshold: int = 5, recovery_timeout: int = 60):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.failure_count = 0
        self.last_failure_time = None
        self.state = "closed"  # closed, open, half-open
        self._lock = asyncio.Lock()
        
    async def is_open(self) -> bool:
        """Check if circuit is open (async-safe)"""
        async with self._lock:
            if self.state == "open":
                if (self.last_failure_time and 
                    time.monotonic() - self.last_failure_time > self.recovery_timeout):
                    self.state = "half-open"
                    return False
                return True
            return False
    
    async def record_success(self):
        """Record successful call (async-safe)"""
        async with self._lock:
            self.failure_count = 0
            self.state = "closed"
    
    async def record_failure(self):
        """Record failed call (async-safe)"""
        async with self._lock:
            self.failure_count += 1
            self.last_failure_time = time.monotonic()
            if self.failure_count >= self.failure_threshold:
                self.state = "open"
    
    async def __aenter__(self):
        """Context manager entry"""
        if await self.is_open():
            raise Exception("Circuit breaker is open")
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit"""
        if exc_type:
            await self.record_failure()
        else:
            await self.record_success()
        return False


class BaseAgent(ABC):
    """
    Enhanced abstract base class for all agents in the system
    """
    
    def __init__(
        self, 
        name: str, 
        agent_type: AgentType, 
        description: str,
        config: Optional[Dict[str, Any]] = None
    ):
        # Core attributes
        self.name = name
        self.agent_type = agent_type
        self.description = description
        self.capabilities: List[AgentCapability] = []
        self.logger = logging.getLogger(f"agent.{name}")
        
        # Configuration
        self.config = config or {}
        
        # Initialization state
        self._initialized = False
        
        # Performance tracking
        self._last_duration: Optional[float] = None
        self._current_task: Optional[str] = None
        self._metrics = defaultdict(lambda: {
            'count': 0,
            'total_time': 0.0,
            'errors': 0,
            'cache_hits': 0,
            'latencies': []
        })
        
        # Caching
        self._cache_enabled = self.config.get('cache_enabled', False)
        self._cache = TTLCache(
            maxsize=self.config.get('cache_maxsize', 100),
            ttl=self.config.get('cache_ttl', 3600)
        )
        
        # Retry configuration
        self._max_retries = self.config.get('max_retries', 3)
        self._retry_delay = self.config.get('retry_delay', 1.0)
        
        # Circuit breaker
        self._circuit_breaker = CircuitBreaker(
            failure_threshold=self.config.get('circuit_breaker_threshold', 5),
            recovery_timeout=self.config.get('circuit_breaker_timeout', 60)
        )
        
        # Dependencies injection
        self._dependencies: Dict[str, Any] = {}
        
        # Middleware pipeline (support both sync and async)
        self._pre_processors: List[PreProcessor] = []
        self._post_processors: List[PostProcessor] = []
        
        # Batch processing support
        self._supports_batch = self.config.get('supports_batch', False)
        self._batch_size = self.config.get('batch_size', 10)
    
    # ============================================================================
    # Core Abstract Methods
    # ============================================================================
    
    @abstractmethod
    async def _setup(self):
        """Setup agent-specific resources"""
        pass
    
    @abstractmethod
    async def process(self, request: AgentRequest) -> AgentResponse:
        """
        Process a request and return a response
        
        Args:
            request: The agent request containing context and parameters
            
        Returns:
            AgentResponse with results and metadata
        """
        pass
    
    # ============================================================================
    # Initialization
    # ============================================================================
    
    async def initialize(self):
        """Initialize the agent with any required resources"""
        if not self._initialized:
            await self._setup()
            self._initialized = True
            self.logger.info(f"Agent {self.name} initialized")
    
    # ============================================================================
    # Timing and Performance
    # ============================================================================
    
    @asynccontextmanager
    async def _timed(self):
        """Context manager for timing operations"""
        t0 = time.perf_counter()
        try:
            yield
        finally:
            self._last_duration = time.perf_counter() - t0
            self._update_metrics()
    
    def _update_metrics(self):
        """Update performance metrics"""
        if self._last_duration is not None:
            for key in ('overall', getattr(self, '_current_task', 'overall')):
                m = self._metrics[key]
                m['count'] += 1
                m['total_time'] += self._last_duration
                m['latencies'].append(self._last_duration)
    
    def get_metrics(self) -> Dict[str, Any]:
        """Get performance metrics with percentiles"""
        import statistics
        import math
        
        out = {}
        for k, v in self._metrics.items():
            out[k] = dict(v)
            if v['count']:
                out[k]['avg_time'] = v['total_time'] / v['count']
                lat = sorted(v['latencies'])  # Sort for percentile calculation
                out[k]['p50'] = statistics.median(lat)
                if len(lat) > 1:
                    idx = max(0, min(len(lat) - 1, math.ceil(0.95 * len(lat)) - 1))
                    out[k]['p95'] = lat[idx]
                else:
                    out[k]['p95'] = lat[0]
                # Don't include raw latencies in output
                del out[k]['latencies']
        return out
    
    def dump_metrics(self) -> Dict[str, float]:
        """Dump metrics in Prometheus-friendly format (flat key-value pairs)"""
        flat = {}
        for task, metrics in self._metrics.items():
            prefix = f"agent_{self.name}_{task}".replace("-", "_").replace(".", "_")
            flat[f"{prefix}_total"] = metrics['count']
            flat[f"{prefix}_errors_total"] = metrics['errors']
            flat[f"{prefix}_cache_hits_total"] = metrics['cache_hits']
            flat[f"{prefix}_duration_seconds_sum"] = metrics['total_time']
            if metrics['count'] > 0:
                flat[f"{prefix}_duration_seconds_avg"] = metrics['total_time'] / metrics['count']
        
        # Add agent status metrics
        flat[f"agent_{self.name}_initialized"] = 1 if self._initialized else 0
        flat[f"agent_{self.name}_circuit_breaker_open"] = 1 if self._circuit_breaker.state == "open" else 0
        
        return flat
    
    # ============================================================================
    # Response Helper
    # ============================================================================
    
    def response(
        self,
        *,
        result: Any,
        confidence: float = 0.7,
        reasoning: str = "",
        metadata: Optional[Dict[str, Any]] = None,
        error: Optional[str] = None,
        cached: bool = False,
        request_id: Optional[str] = None,
        warnings: Optional[List[str]] = None
    ) -> AgentResponse:
        """Helper to create standardized responses"""
        response = AgentResponse(
            result=result,
            confidence=confidence,
            reasoning=reasoning,
            metadata=metadata or {},
            processing_time=getattr(self, "_last_duration", None),
            error=error,
            cached=cached,
            request_id=request_id,
            warnings=warnings
        )
        
        # Add low confidence warning automatically
        if confidence < 0.5 and not error:
            response.add_warning(f"Low confidence: {confidence:.2%}")
        
        return response
    
    # ============================================================================
    # Caching
    # ============================================================================
    
    def _get_cache_key(self, request: AgentRequest) -> str:
        """Generate robust cache key from request"""
        
        def _normalize(o):
            """Normalize objects for consistent cache key generation"""
            from datetime import datetime
            if isinstance(o, (bytes, bytearray)): 
                return o.decode(errors="ignore")
            if isinstance(o, datetime): 
                return o.isoformat()
            if isinstance(o, set): 
                return sorted(o)
            if isinstance(o, dict): 
                return {k: _normalize(v) for k, v in sorted(o.items())}
            if isinstance(o, (list, tuple)): 
                return [_normalize(v) for v in o]
            return o
        
        # Build cache key payload
        payload = {
            "agent": self.name,
            "type": str(self.agent_type),
            "task": request.task_type,
            "params": _normalize(request.parameters),
            "ctx": _normalize(request.context),
            "model": self.config.get("model_id"),  # if using LLMs
            "version": self.config.get("version", "1.0.0"),
        }
        
        # Serialize with fallback to str for any remaining non-serializable objects
        raw = json.dumps(payload, separators=(",", ":"), sort_keys=True, default=str)
        
        # blake2b is faster/stronger than md5 and available in stdlib
        return hashlib.blake2b(raw.encode(), digest_size=16).hexdigest()
    
    async def _get_cached_response(self, request: AgentRequest) -> Optional[AgentResponse]:
        """Get cached response if available (async-safe)"""
        from dataclasses import replace
        
        if not self._cache_enabled:
            return None
            
        cache_key = self._get_cache_key(request)
        cached = await self._cache.aget(cache_key)
        
        if cached:
            # Track cache hits per task
            self._metrics['overall']['cache_hits'] += 1
            self._metrics[request.task_type]['cache_hits'] += 1
            self.logger.debug("Cache hit for task %s", request.task_type)
            # Return a safe copy with cached flag set
            return replace(cached, cached=True)
            
        return None
    
    async def _cache_response(self, request: AgentRequest, response: AgentResponse):
        """Cache a response (async-safe)"""
        if self._cache_enabled and not response.error:
            cache_key = self._get_cache_key(request)
            await self._cache.aset(cache_key, response)
            self.logger.debug("Cached response for: %s", request.task_type)
    
    async def clear_cache(self):
        """Clear all cache entries (async-safe)"""
        await self._cache.aclear()
        self.logger.info("Cache cleared for agent: %s", self.name)
    
    # ============================================================================
    # Retry Logic
    # ============================================================================
    
    async def _process_with_retry(self, request: AgentRequest) -> AgentResponse:
        """Process with retry logic"""
        import random
        
        last_error = None
        # Prefer capability-specific timeout when available
        try:
            cap_timeout = next(
                (
                    cap.timeout
                    for cap in self.capabilities
                    if cap.name.lower() == request.task_type.lower() and cap.timeout
                ),
                None,
            )
        except Exception:
            cap_timeout = None
        timeout_s = cap_timeout or self.config.get("timeout_s", 60)
        
        for attempt in range(self._max_retries):
            try:
                if await self._circuit_breaker.is_open():
                    return self.response(
                        result=None,
                        confidence=0,
                        reasoning="Circuit breaker is open",
                        error="Service temporarily unavailable",
                        metadata={"circuit_breaker": "open"},
                    )
                async with self._circuit_breaker:
                    # hard timeout per attempt
                    resp = await asyncio.wait_for(self.process(request), timeout=timeout_s)
                if not resp.error:
                    return resp
                last_error = resp.error
            except asyncio.CancelledError:
                raise
            except Exception as e:
                last_error = str(e)
                self.logger.warning("Attempt %s/%s failed: %s", attempt+1, self._max_retries, e)
                if attempt < self._max_retries - 1:
                    # exponential backoff with jitter
                    delay = self._retry_delay * (2 ** attempt)
                    jitter = self.config.get("retry_jitter", 0.3) * delay
                    await asyncio.sleep(delay + (jitter * (2*random.random()-1)))
        
        # Track errors per task
        self._metrics['overall']['errors'] += 1
        if hasattr(self, '_current_task') and self._current_task:
            self._metrics[self._current_task]['errors'] += 1
        
        return self.response(result=None, confidence=0,
            reasoning=f"Failed after {self._max_retries} attempts", error=last_error)
    
    # ============================================================================
    # Middleware
    # ============================================================================
    
    async def _run_mw(self, fn: Callable, x: Union[AgentRequest, AgentResponse]) -> Union[AgentRequest, AgentResponse]:
        """Run middleware function (sync or async)"""
        return await fn(x) if asyncio.iscoroutinefunction(fn) else fn(x)
    
    def add_pre_processor(self, processor: PreProcessor):
        """Add a pre-processor to the pipeline"""
        self._pre_processors.append(processor)
    
    def add_post_processor(self, processor: PostProcessor):
        """Add a post-processor to the pipeline"""
        self._post_processors.append(processor)
    
    async def _process_with_middleware(self, request: AgentRequest) -> AgentResponse:
        """Process request through middleware pipeline"""
        # Pre-processing
        for p in self._pre_processors:
            try:
                request = await self._run_mw(p, request)
            except Exception as e:
                # Do not fail the whole request due to a pre-processor
                self.logger.warning("Pre-processor %s failed: %s", getattr(p, "__name__", str(p)), e)
        
        # Main processing with timing and retry
        async with self._timed():
            response = await self._process_with_retry(request)
        
        # Post-processing
        for p in self._post_processors:
            try:
                response = await self._run_mw(p, response)
            except Exception as e:
                # Do not fail the whole request due to a post-processor
                self.logger.warning("Post-processor %s failed: %s", getattr(p, "__name__", str(p)), e)
        
        return response
    
    # ============================================================================
    # Dependency Injection
    # ============================================================================
    
    def inject(self, name: str, dependency: Any):
        """Inject a dependency"""
        self._dependencies[name] = dependency
        self.logger.debug(f"Injected dependency: {name}")
    
    def get_dependency(self, name: str, default: Any = None) -> Any:
        """Get an injected dependency with optional default"""
        return self._dependencies.get(name, default)
    
    @contextmanager
    def use_dependencies(self, **deps):
        """Temporarily inject dependencies for request scope"""
        old = {k: self._dependencies.get(k) for k in deps}
        try:
            for k, v in deps.items():
                self._dependencies[k] = v
            yield self
        finally:
            for k, v in old.items():
                if v is None:
                    self._dependencies.pop(k, None)
                else:
                    self._dependencies[k] = v
    
    @asynccontextmanager
    async def ause_dependencies(self, **deps):
        """Async version of use_dependencies for async contexts"""
        old = {k: self._dependencies.get(k) for k in deps}
        try:
            for k, v in deps.items():
                self._dependencies[k] = v
            yield self
        finally:
            for k, v in old.items():
                if v is None:
                    self._dependencies.pop(k, None)
                else:
                    self._dependencies[k] = v
    
    # ============================================================================
    # Batch Processing
    # ============================================================================
    
    async def process_batch(
        self, 
        requests: List[AgentRequest]
    ) -> List[AgentResponse]:
        """Process multiple requests in batch with concurrency control"""
        # Sort by priority (higher priority first)
        sorted_requests = sorted(
            requests, 
            key=lambda r: r.priority.value if r.priority else Priority.NORMAL.value,
            reverse=True
        )
        
        if self._supports_batch and hasattr(self, '_batch_process'):
            # Use optimized batch processing if available
            capability = next(
                (cap for cap in self.capabilities if cap.supports_batch),
                None
            )
            max_batch = capability.max_batch_size if capability else self._batch_size
            
            if len(sorted_requests) <= max_batch:
                return await self._batch_process(sorted_requests)
            else:
                # Process in chunks
                responses = []
                for i in range(0, len(sorted_requests), max_batch):
                    chunk = sorted_requests[i:i + max_batch]
                    chunk_responses = await self._batch_process(chunk)
                    responses.extend(chunk_responses)
                return responses
        else:
            # Concurrent processing with bounded concurrency
            limit = asyncio.Semaphore(self._batch_size)
            
            async def worker(req: AgentRequest) -> AgentResponse:
                async with limit:
                    return await self.execute(req)
            
            return await asyncio.gather(*(worker(r) for r in sorted_requests))
    
    # ============================================================================
    # Validation
    # ============================================================================
    
    def can_handle(self, task_type: str) -> bool:
        """Check if this agent can handle a specific task type (case-insensitive)"""
        names = getattr(self, "_cap_names", None)
        if names is None:
            names = {cap.name.lower() for cap in self.capabilities}
            self._cap_names = names
        return task_type.lower() in names
    
    def add_capability(self, capability: AgentCapability):
        """Add a capability to this agent"""
        self.capabilities.append(capability)
        # Invalidate cached names
        self._cap_names = None
    
    async def validate_request(self, request: AgentRequest) -> bool:
        """Validate that the request can be processed"""
        if not self.can_handle(request.task_type):
            self.logger.warning(f"Cannot handle task type: {request.task_type}")
            return False
        
        # Find matching capability (case-insensitive)
        task_lc = request.task_type.lower()
        capability = next(
            (cap for cap in self.capabilities if cap.name.lower() == task_lc),
            None
        )
        
        if capability:
            # Validate required parameters
            for param in capability.input_schema:
                if param not in request.parameters:
                    self.logger.warning(f"Missing required parameter: {param}")
                    return False
                # Additional type validation could be added here
        
        return True
    
    # ============================================================================
    # Utility Methods
    # ============================================================================
    
    def _new_req_id(self) -> str:
        """Generate a short unique request ID"""
        return uuid.uuid4().hex[:12]
    
    # ============================================================================
    # Main Execution Entry Point
    # ============================================================================
    
    async def execute(self, request: AgentRequest) -> AgentResponse:
        """
        Main entry point for agent execution with all enhancements
        
        This method orchestrates:
        - Initialization check
        - Request validation
        - Cache lookup
        - Middleware processing
        - Retry logic
        - Circuit breaker
        - Metrics collection
        
        Args:
            request: The agent request to process
            
        Returns:
            AgentResponse with results or error
        """
        # Generate request ID if not provided
        req_id = request.request_id or self._new_req_id()
        request.request_id = req_id
        
        # Set current task for metrics tracking
        self._current_task = request.task_type
        
        # Create structured logging context
        extra = {"req_id": req_id, "agent": self.name, "task": request.task_type}
        log = logging.LoggerAdapter(self.logger, extra)
        log.info("Start")
        
        # OpenTelemetry tracing (if tracer injected)
        tracer = self.get_dependency("tracer")
        if tracer:
            with tracer.start_as_current_span(f"agent.{self.name}.{request.task_type}") as span:
                for k, v in {
                    "agent": self.name,
                    "task": request.task_type,
                    "req_id": req_id,
                    "priority": request.priority.name if request.priority else "NORMAL",
                }.items():
                    try:
                        span.set_attribute(k, v)
                    except Exception:
                        pass
                return await self._execute_core(request, req_id, extra, log)
        else:
            return await self._execute_core(request, req_id, extra, log)
    
    async def _execute_core(self, request: AgentRequest, req_id: str, extra: Dict[str, Any], log: logging.LoggerAdapter) -> AgentResponse:
        """Core execution logic (extracted for tracing wrapper)"""
        # Ensure agent is initialized
        if not self._initialized:
            await self.initialize()
        
        # Validate request
        if not await self.validate_request(request):
            log.warning("Validation failed")
            return self.response(
                result=None,
                confidence=0,
                reasoning="Invalid request",
                error=f"Request validation failed for task: {request.task_type}",
                request_id=req_id
            )
        
        # Check cache (unless bypassed)
        bypass_cache = (request.metadata or {}).get("bypass_cache", False)
        if not bypass_cache:
            cached_response = await self._get_cached_response(request)
            if cached_response:
                cached_response.request_id = req_id
                log.info("Cache hit")
                return cached_response
        elif self._cache_enabled:
            log.debug("Cache bypassed")
        
        try:
            # Get capability for timeout (case-insensitive)
            capability = next(
                (cap for cap in self.capabilities if cap.name.lower() == request.task_type.lower()),
                None
            )
            
            # Process with timeout if specified
            if capability and capability.timeout:
                response = await asyncio.wait_for(
                    self._process_with_middleware(request),
                    timeout=capability.timeout
                )
            else:
                response = await self._process_with_middleware(request)
            
            # Add request ID to response
            response.request_id = req_id
            
            # Cache successful responses
            if response.is_successful():
                await self._cache_response(request, response)
            
            # Log completion
            log.info("Done | ms=%d", int(1000 * (getattr(self, "_last_duration", 0))))
            
            return response
            
        except asyncio.TimeoutError:
            log.error("Timeout | ms=%d", int(1000 * (getattr(self, "_last_duration", 0))))
            self._metrics['overall']['errors'] += 1
            self._metrics[request.task_type]['errors'] += 1
            return self.response(
                result=None,
                confidence=0,
                reasoning="Request timed out",
                error=f"Processing exceeded timeout limit",
                request_id=req_id
            )
        except Exception as e:
            log.error("Failed: %s | ms=%d", e, int(1000 * (getattr(self, "_last_duration", 0))))
            self._metrics['overall']['errors'] += 1
            self._metrics[request.task_type]['errors'] += 1
            return self.response(
                result=None,
                confidence=0,
                reasoning="Execution failed",
                error=str(e),
                request_id=req_id
            )
    
    def log_processing(self, message: str, level: str = "info", **kwargs):
        """Log processing information with structured context"""
        log_method = getattr(self.logger, level, self.logger.info)
        extra = {
            "agent": self.name,
            "task": getattr(self, '_current_task', None),
            **kwargs
        }
        log_method(message, extra=extra)
    
    def get_status(self) -> Dict[str, Any]:
        """Get agent status information"""
        return {
            'name': self.name,
            'type': str(self.agent_type),
            'initialized': self._initialized,
            'capabilities': [cap.name for cap in self.capabilities],
            'cache_enabled': self._cache_enabled,
            'circuit_breaker_state': self._circuit_breaker.state,
            'metrics': self.get_metrics()
        }
    
    async def reset(self):
        """Reset agent state safely"""
        # Clear current task
        self._current_task = None
        
        # Clear cache safely
        try:
            await self.clear_cache()
        except Exception as e:
            self.logger.warning("Error clearing cache during reset: %s", e)
        
        # Reset circuit breaker
        try:
            async with self._circuit_breaker._lock:
                self._circuit_breaker.failure_count = 0
                self._circuit_breaker.state = "closed"
                self._circuit_breaker.last_failure_time = None
        except Exception as e:
            self.logger.warning("Error resetting circuit breaker: %s", e)
        
        # Clear metrics
        self._metrics.clear()
        
        # Invalidate cached capability names
        self._cap_names = None
        
        self.logger.info("Agent %s state reset", self.name)