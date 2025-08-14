"""
Observability for Orchestrator

Provides metrics, tracing, and monitoring capabilities for
production orchestration pipelines.
"""

import time
import json
import logging
from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import Any, Dict, List, Optional, Callable
from collections import defaultdict, deque
import asyncio
from contextlib import asynccontextmanager

logger = logging.getLogger(__name__)

# --- add near the top of observability.py ---
def _safe_size(x: Any) -> int:
    try:
        return len(json.dumps(x, default=str))
    except Exception:
        try:
            return len(str(x))
        except Exception:
            return 0

@dataclass
class StepMetrics:
    """Metrics for a single step execution"""
    step_id: str
    step_name: str
    executor_type: str
    start_time: float
    end_time: Optional[float] = None
    duration_ms: Optional[float] = None
    status: str = "pending"
    error: Optional[str] = None
    cache_hit: bool = False
    retry_count: int = 0
    input_size: int = 0
    output_size: int = 0

    def complete(self, status: str, error: Optional[str] = None):
        """Mark step as complete"""
        self.end_time = time.time()
        self.duration_ms = (self.end_time - self.start_time) * 1000
        self.status = status
        self.error = error


@dataclass
class PlanMetrics:
    """Metrics for a complete plan execution"""
    plan_id: str
    plan_name: str
    run_id: str
    start_time: float = field(default_factory=time.time)
    end_time: Optional[float] = None
    duration_ms: Optional[float] = None
    total_steps: int = 0
    completed_steps: int = 0
    failed_steps: int = 0
    cached_steps: int = 0
    total_retries: int = 0
    status: str = "running"
    step_metrics: List[StepMetrics] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def complete(self, status: str):
        """Mark plan as complete"""
        self.end_time = time.time()
        self.duration_ms = (self.end_time - self.start_time) * 1000
        self.status = status

        # Aggregate step metrics
        for step in self.step_metrics:
            if step.status == "success":
                self.completed_steps += 1
            elif step.status in ("failed", "error"):
                self.failed_steps += 1
            if step.cache_hit:
                self.cached_steps += 1
            self.total_retries += step.retry_count

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization"""
        return asdict(self)


class MetricsCollector:
    """Collects and aggregates orchestration metrics"""

    def __init__(self, max_history: int = 1000):
        self.max_history = max_history
        self._active_plans: Dict[str, PlanMetrics] = {}
        self._completed_plans: deque = deque(maxlen=max_history)
        self._step_durations: defaultdict = defaultdict(lambda: deque(maxlen=100))
        self._executor_errors: defaultdict = defaultdict(int)
        self._start_time = time.time()

    def start_plan(self, plan_id: str, plan_name: str, run_id: str, metadata: Optional[Dict] = None) -> PlanMetrics:
        """Start tracking a plan execution"""
        metrics = PlanMetrics(
            plan_id=plan_id,
            plan_name=plan_name,
            run_id=run_id,
            metadata=metadata or {}
        )
        self._active_plans[run_id] = metrics
        return metrics

    def complete_plan(self, run_id: str, status: str):
        """Complete tracking a plan execution"""
        if run_id in self._active_plans:
            metrics = self._active_plans.pop(run_id)
            metrics.complete(status)
            self._completed_plans.append(metrics)

            # Update aggregate metrics
            for step in metrics.step_metrics:
                if step.duration_ms:
                    self._step_durations[step.executor_type].append(step.duration_ms)
                if step.error:
                    self._executor_errors[step.executor_type] += 1

    def record_step(self, run_id: str, step_metrics: StepMetrics):
        """Record step metrics"""
        if run_id in self._active_plans:
            self._active_plans[run_id].step_metrics.append(step_metrics)
            self._active_plans[run_id].total_steps += 1

    def get_summary(self) -> Dict[str, Any]:
        """Get metrics summary"""
        total_plans = len(self._completed_plans)
        if total_plans == 0:
            return {"status": "no_data"}

        successful = sum(1 for p in self._completed_plans if p.status == "completed")
        failed = sum(1 for p in self._completed_plans if p.status == "failed")

        # Calculate percentiles
        all_durations = [p.duration_ms for p in self._completed_plans if p.duration_ms]
        if all_durations:
            all_durations.sort()
            p50 = all_durations[len(all_durations) // 2]
            p95 = all_durations[int(len(all_durations) * 0.95)]
            p99 = all_durations[int(len(all_durations) * 0.99)]
        else:
            p50 = p95 = p99 = 0

        return {
            "uptime_seconds": time.time() - self._start_time,
            "total_plans": total_plans,
            "successful_plans": successful,
            "failed_plans": failed,
            "success_rate": (successful / total_plans * 100) if total_plans > 0 else 0,
            "active_plans": len(self._active_plans),
            "duration_percentiles_ms": {
                "p50": p50,
                "p95": p95,
                "p99": p99,
            },
            "executor_errors": dict(self._executor_errors),
            "cache_hit_rate": self._calculate_cache_hit_rate(),
        }

    def _calculate_cache_hit_rate(self) -> float:
        """Calculate overall cache hit rate"""
        total_steps = sum(len(p.step_metrics) for p in self._completed_plans)
        cached_steps = sum(p.cached_steps for p in self._completed_plans)
        return (cached_steps / total_steps * 100) if total_steps > 0 else 0


class TracingContext:
    """Context manager for distributed tracing"""

    def __init__(self, trace_id: Optional[str] = None):
        self.trace_id = trace_id or self._generate_trace_id()
        self.spans: List[Dict[str, Any]] = []
        self.current_span: Optional[Dict[str, Any]] = None

    @staticmethod
    def _generate_trace_id() -> str:
        """Generate a unique trace ID"""
        import uuid
        return str(uuid.uuid4())

    @asynccontextmanager
    async def span(self, name: str, attributes: Optional[Dict[str, Any]] = None):
        """Create a new span in the trace"""
        span = {
            "name": name,
            "start_time": time.time(),
            "attributes": attributes or {},
            "parent": self.current_span["name"] if self.current_span else None,
        }

        parent = self.current_span
        self.current_span = span

        try:
            yield span
        finally:
            span["end_time"] = time.time()
            span["duration_ms"] = (span["end_time"] - span["start_time"]) * 1000
            self.spans.append(span)
            self.current_span = parent

    def export(self) -> Dict[str, Any]:
        """Export trace data"""
        return {
            "trace_id": self.trace_id,
            "spans": self.spans,
            "total_duration_ms": sum(s.get("duration_ms", 0) for s in self.spans),
        }


class AlertManager:
    """Manages alerts for orchestration issues"""

    def __init__(self, alert_handlers: Optional[List[Callable]] = None):
        self.alert_handlers = alert_handlers or []
        self.alert_history: deque = deque(maxlen=100)

    async def alert(self, level: str, message: str, context: Optional[Dict[str, Any]] = None):
        """Send an alert"""
        alert = {
            "timestamp": datetime.utcnow().isoformat(),
            "level": level,
            "message": message,
            "context": context or {},
        }

        self.alert_history.append(alert)

        # Call registered handlers
        for handler in self.alert_handlers:
            try:
                if asyncio.iscoroutinefunction(handler):
                    await handler(alert)
                else:
                    handler(alert)
            except Exception as e:
                logger.error(f"Alert handler failed: {e}")

    def add_handler(self, handler: Callable):
        """Add an alert handler"""
        self.alert_handlers.append(handler)

    def get_recent_alerts(self, count: int = 10) -> List[Dict[str, Any]]:
        """Get recent alerts"""
        return list(self.alert_history)[-count:]


# Global instances for easy access
_metrics_collector = MetricsCollector()
_alert_manager = AlertManager()


def get_metrics_collector() -> MetricsCollector:
    """Get the global metrics collector"""
    return _metrics_collector


def get_alert_manager() -> AlertManager:
    """Get the global alert manager"""
    return _alert_manager


# Decorators for easy instrumentation
# --- replace instrument_step() with this version ---
def instrument_step(executor_type: str):
    """Decorator to instrument step execution."""
    def decorator(func):
        async def wrapper(self, step, context, **kwargs):
            # context can be a dict or an ExecutionContext-like object
            run_id = None
            if isinstance(context, dict):
                run_id = context.get("run_id")
                input_size = _safe_size(step.params)
            else:
                run_id = getattr(context, "run_id", None)
                input_size = _safe_size(getattr(step, "params", {}))

            metrics = StepMetrics(
                step_id=step.id,
                step_name=step.name,
                executor_type=executor_type,
                start_time=time.time(),
                input_size=input_size
            )

            try:
                result = await func(self, step, context, **kwargs)
                metrics.complete("success")
                metrics.output_size = _safe_size(result)
                # best-effort cache flag: accept dict-ish outputs with 'cached' or metadata
                try:
                    if isinstance(result, dict):
                        if result.get("cached") or result.get("metadata", {}).get("cached"):
                            metrics.cache_hit = True
                except Exception:
                    pass
                return result
            except Exception as e:
                metrics.complete("failed", str(e))
                raise
            finally:
                if run_id:
                    _metrics_collector.record_step(run_id, metrics)
        return wrapper
    return decorator
