"""
Base Executor - Abstract base class for all executors

Provides:
- One-time async initialization
- Input/output validation hooks (and optional external validators)
- Retries with exponential backoff + jitter
- Step-aware timeout
- Step/context-aware caching with TTL + bounded size
- Structured logging and metrics
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import random
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple

# If you reference orchestrator.plan.Step in type hints, avoid import cycles by using strings or local protocols.
try:
    from ..plan import Step  # when used from orchestrator/executors
except Exception:  # pragma: no cover - allow reuse outside package
    Step = Any  # type: ignore

logger = logging.getLogger(__name__)


# --------------------------------------------------------------------------- config & metrics

@dataclass
class ExecutorConfig:
    """Configuration for executors."""
    name: str = "base_executor"
    version: str = "v1"
    enable_metrics: bool = True
    enable_caching: bool = True
    cache_ttl: int = 300  # seconds
    cache_max_items: int = 1000
    cache_context_keys: List[str] = field(default_factory=list)  # only these context keys influence cache
    timeout: float = 30.0  # default if step.timeout is absent
    max_retries: int = 3
    backoff_factor: float = 0.5  # seconds base for exponential backoff
    backoff_max: float = 8.0
    jitter: float = 0.25
    validate_input: bool = True
    validate_output: bool = True
    input_validator: Optional[Callable[[Dict[str, Any]], None]] = None  # raise on invalid
    output_validator: Optional[Callable[[Any], None]] = None  # raise on invalid
    log_level: str = "INFO"
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ExecutorMetrics:
    """Metrics collected by executors."""
    total_executions: int = 0
    successful_executions: int = 0
    failed_executions: int = 0
    total_duration: float = 0.0
    min_duration: float = float("inf")
    max_duration: float = 0.0
    avg_duration: float = 0.0
    cache_hits: int = 0
    cache_misses: int = 0
    last_execution: Optional[datetime] = None
    error_counts: Dict[str, int] = field(default_factory=dict)

    def record_execution(self, duration: float, success: bool, error: Optional[str] = None):
        self.total_executions += 1
        self.total_duration += duration
        self.min_duration = min(self.min_duration, duration)
        self.max_duration = max(self.max_duration, duration)
        self.avg_duration = self.total_duration / self.total_executions
        self.last_execution = datetime.utcnow()
        if success:
            self.successful_executions += 1
        else:
            self.failed_executions += 1
            if error:
                self.error_counts[error] = self.error_counts.get(error, 0) + 1

    def record_cache_hit(self):
        self.cache_hits += 1

    def record_cache_miss(self):
        self.cache_misses += 1

    def get_success_rate(self) -> float:
        return 0.0 if self.total_executions == 0 else (self.successful_executions / self.total_executions) * 100.0

    def get_cache_hit_rate(self) -> float:
        total = self.cache_hits + self.cache_misses
        return 0.0 if total == 0 else (self.cache_hits / total) * 100.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_executions": self.total_executions,
            "successful_executions": self.successful_executions,
            "failed_executions": self.failed_executions,
            "success_rate": self.get_success_rate(),
            "total_duration": self.total_duration,
            "min_duration": 0 if self.min_duration == float("inf") else self.min_duration,
            "max_duration": self.max_duration,
            "avg_duration": self.avg_duration,
            "cache_hits": self.cache_hits,
            "cache_misses": self.cache_misses,
            "cache_hit_rate": self.get_cache_hit_rate(),
            "last_execution": self.last_execution.isoformat() if self.last_execution else None,
            "top_errors": sorted(self.error_counts.items(), key=lambda x: x[1], reverse=True)[:5],
        }


# --------------------------------------------------------------------------- base executor

class BaseExecutor(ABC):
    """
    Abstract base for all executors.

    Contract:
        await execute(step: Step, context: Dict[str, Any]) -> Any

    Subclasses implement:
        - async _initialize()                  # optional heavy setup
        - async _execute_impl(step, context, input_data)   # core logic
        - optional _transform_input/_transform_output/_validate_input/_validate_output
    """

    def __init__(self, config: Optional[ExecutorConfig] = None):
        self.config = config or ExecutorConfig()
        self.metrics = ExecutorMetrics()
        self._cache: Dict[str, Tuple[Any, float]] = {}
        self._initialized = False

        # Configure logging
        self.logger = logging.getLogger(f"orchestrator.executor.{self.config.name}")
        self.logger.setLevel(getattr(logging, self.config.log_level.upper(), logging.INFO))

    # ------------------------------ lifecycle ------------------------------

    async def initialize(self):
        if self._initialized:
            return
        self.logger.info(
            "executor.initialize",
            extra={"executor": self.config.name, "version": self.config.version},
        )
        await self._initialize()
        self._initialized = True
        self.logger.info(
            "executor.initialized",
            extra={"executor": self.config.name, "version": self.config.version},
        )

    @abstractmethod
    async def _initialize(self):
        """Subclass-specific initialization."""
        ...

    # ------------------------------- execute -------------------------------

    async def execute(self, step: Step, context: Dict[str, Any]) -> Any:
        """
        Run one step with retries, timeout, caching, validation and metrics.
        
        This is the main entry point that runner.py calls, passing Step and context.
        We maintain backward compatibility while adding the new hardened features.
        """
        await self.initialize()

        # Prepare inputs from step.params
        input_data: Dict[str, Any] = dict(getattr(step, "params", {}) or {})
        correlation_id = context.get("correlation_id") or context.get("run_id") or input_data.get("request_id")

        # Input validation (lightweight + optional external)
        if self.config.validate_input:
            self._validate_input(input_data)
            if self.config.input_validator:
                self.config.input_validator(input_data)

        # Cache lookup
        cache_key = None
        if self.config.enable_caching:
            cache_key = self._get_cache_key(step, input_data, context)
            cached = self._get_cached_result(cache_key)
            if cached is not None:
                self.metrics.record_cache_hit()
                self.logger.info(
                    "executor.cache_hit",
                    extra={"executor": self.config.name, "step": getattr(step, "id", None), "cid": correlation_id},
                )
                return cached
            else:
                self.metrics.record_cache_miss()

        # Transform input
        input_data = await self._transform_input(input_data, context)

        # Retry loop
        attempt = 0
        start = time.perf_counter()
        last_err: Optional[BaseException] = None
        effective_timeout = getattr(step, "timeout", None) or self.config.timeout

        while attempt < max(1, self.config.max_retries):
            try:
                # Timeout wrapper
                if effective_timeout:
                    raw = await asyncio.wait_for(
                        self._execute_impl(step, context, input_data=input_data),
                        timeout=effective_timeout
                    )
                else:
                    raw = await self._execute_impl(step, context, input_data=input_data)

                # Transform + validate output
                output = await self._transform_output(raw, context)
                if self.config.validate_output:
                    self._validate_output(output)
                    if self.config.output_validator:
                        self.config.output_validator(output)

                # Cache
                if self.config.enable_caching and cache_key:
                    self._cache_result(cache_key, output)

                # Metrics
                duration = time.perf_counter() - start
                self.metrics.record_execution(duration, True)

                # Log
                self.logger.info(
                    "executor.success",
                    extra={
                        "executor": self.config.name,
                        "step": getattr(step, "id", None),
                        "attempt": attempt + 1,
                        "duration_s": round(duration, 4),
                        "cid": correlation_id,
                    },
                )
                return output

            except asyncio.TimeoutError as e:
                last_err = e
                duration = time.perf_counter() - start
                self.metrics.record_execution(duration, False, "timeout")
                self.logger.error(
                    "executor.timeout",
                    extra={
                        "executor": self.config.name, 
                        "step": getattr(step, "id", None),
                        "attempt": attempt + 1, 
                        "timeout_s": effective_timeout, 
                        "cid": correlation_id
                    },
                )
            except Exception as e:  # noqa: BLE001
                last_err = e
                # Do not count duration twice across attempts; only at final we record one duration above.
                self.logger.warning(
                    "executor.attempt_failed",
                    extra={
                        "executor": self.config.name, 
                        "step": getattr(step, "id", None),
                        "attempt": attempt + 1, 
                        "error": type(e).__name__, 
                        "cid": correlation_id
                    },
                )

            attempt += 1
            if attempt >= max(1, self.config.max_retries):
                duration = time.perf_counter() - start
                self.metrics.record_execution(duration, False, type(last_err).__name__ if last_err else "error")
                self.logger.error(
                    "executor.failed",
                    extra={
                        "executor": self.config.name, 
                        "step": getattr(step, "id", None),
                        "attempts": attempt, 
                        "error": str(last_err), 
                        "cid": correlation_id
                    },
                )
                raise last_err  # bubble to runner for skip logic

            # backoff + jitter
            sleep_s = min(
                self.config.backoff_max,
                (self.config.backoff_factor * (2 ** (attempt - 1))) + random.random() * self.config.jitter
            )
            await asyncio.sleep(sleep_s)

    # ------------------------------- hooks --------------------------------

    @abstractmethod
    async def _execute_impl(self, step: Step, context: Dict[str, Any], *, input_data: Dict[str, Any]) -> Any:
        """
        Subclass core logic. Raise to trigger retry.
        
        Note: This replaces the old _execute method. Subclasses now receive:
        - step: The Step object
        - context: Execution context
        - input_data: Transformed params from step
        """
        pass

    def _validate_input(self, input_data: Dict[str, Any]):
        """Validate input data (override in subclasses)"""
        if not isinstance(input_data, dict):
            raise ValueError(f"Input must be a dictionary, got {type(input_data)}")

    def _validate_output(self, output: Any):
        """Validate output data (override in subclasses)"""
        # Override for tighter constraints; or supply config.output_validator
        pass

    async def _transform_input(self, input_data: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        """Transform input before execution (override in subclasses)"""
        return input_data

    async def _transform_output(self, output: Any, context: Dict[str, Any]) -> Any:
        """Transform output after execution (override in subclasses)"""
        return output

    # ------------------------------- cache --------------------------------

    def _get_cache_key(self, step: Step, input_data: Dict[str, Any], context: Dict[str, Any]) -> str:
        """Generate cache key for input"""
        # Only include selected context keys to avoid over-busting the cache
        ctx_subset = {k: context.get(k) for k in self.config.cache_context_keys}
        payload = {
            "executor": self.config.name,
            "version": self.config.version,
            "step": getattr(step, "id", None),
            "kind": getattr(step, "kind", None).value if getattr(step, "kind", None) else None,
            "params": input_data,
            "ctx": ctx_subset,
        }
        raw = json.dumps(payload, sort_keys=True, default=str, ensure_ascii=False)
        return hashlib.blake2b(raw.encode(), digest_size=16).hexdigest()

    def _get_cached_result(self, cache_key: str) -> Optional[Any]:
        """Get cached result if available and not expired"""
        ent = self._cache.get(cache_key)
        if not ent:
            return None
        result, ts = ent
        if time.time() - ts < self.config.cache_ttl:
            return result
        # expired
        self._cache.pop(cache_key, None)
        return None

    def _cache_result(self, cache_key: str, result: Any):
        """Cache execution result"""
        self._cache[cache_key] = (result, time.time())
        # simple size bound eviction: remove oldest
        if len(self._cache) > self.config.cache_max_items:
            oldest_key = min(self._cache.items(), key=lambda kv: kv[1][1])[0]
            self._cache.pop(oldest_key, None)

    def clear_cache(self):
        """Clear the cache"""
        self._cache.clear()
        self.logger.info("executor.cache_cleared", extra={"executor": self.config.name})

    # ------------------------------- metrics ------------------------------

    def get_metrics(self) -> Dict[str, Any]:
        """Get executor metrics"""
        return self.metrics.to_dict()

    def reset_metrics(self):
        """Reset metrics"""
        self.metrics = ExecutorMetrics()
        self.logger.info("executor.metrics_reset", extra={"executor": self.config.name})

    # ------------------------------- health --------------------------------

    async def health_check(self) -> Dict[str, Any]:
        """Perform health check"""
        return {
            "name": self.config.name,
            "version": self.config.version,
            "initialized": self._initialized,
            "metrics": self.get_metrics(),
            "cache_size": len(self._cache),
            "config": {
                "timeout": self.config.timeout,
                "max_retries": self.config.max_retries,
                "cache_ttl": self.config.cache_ttl,
            },
        }

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(name={self.config.name}, initialized={self._initialized})"


# --------------------------------------------------------------------------- example concrete executor

class DummyExecutor(BaseExecutor):
    """Example executor for testing and scaffolding.

    Usage
    -----
    from orchestrator.plan import Step, NodeKind
    step = Step(id="dummy", kind=NodeKind.TOOL, params={"message": "hello"})
    executor = DummyExecutor()
    out = await executor.execute(step, context={})
    """

    async def _initialize(self):
        """No-op initialization"""
        pass

    async def _execute_impl(self, step: Step, context: Dict[str, Any], *, input_data: Dict[str, Any]) -> Any:
        """Execute dummy operation"""
        await asyncio.sleep(0.1)  # simulate work
        return {"result": f"Processed: {input_data.get('message', 'empty')}"}