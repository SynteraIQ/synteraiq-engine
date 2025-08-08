"""
Monitoring utilities for workflow and step execution.

Provides logging, tracing, and observability for workflow operations.
Ready for OpenTelemetry integration.
"""

import logging
import json
import time
from typing import Dict, Any, Optional, List, Union
from datetime import datetime, timezone
from functools import wraps
from contextlib import contextmanager
from enum import Enum

# Configure logger
logger = logging.getLogger(__name__)

# OpenTelemetry imports (optional - only if installed)
try:
    from opentelemetry import trace
    from opentelemetry.trace import Status, StatusCode
    from opentelemetry.trace.propagation import set_span_in_context
    OTEL_AVAILABLE = True
    tracer = trace.get_tracer(__name__)
except ImportError:
    OTEL_AVAILABLE = False
    tracer = None


class LogLevel(str, Enum):
    """Log levels for monitoring."""
    DEBUG = "debug"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class MetricType(str, Enum):
    """Types of metrics to track."""
    COUNTER = "counter"
    GAUGE = "gauge"
    HISTOGRAM = "histogram"
    SUMMARY = "summary"


def log_step_result(
    step_result: Dict[str, Any],
    level: str = "info",
    include_outputs: bool = False,
    include_timing: bool = True
) -> None:
    """
    Log the result of a workflow step execution.
    
    Args:
        step_result: Step result dictionary containing:
            - step_id: Step identifier
            - step_name: Human-readable name
            - status: Execution status
            - duration_ms: Execution time
            - outputs: Step outputs (optional)
            - error: Error message if failed
        level: Log level (debug, info, warning, error)
        include_outputs: Whether to include outputs in log
        include_timing: Whether to include timing information
    """
    step_id = step_result.get("step_id", "unknown")
    step_name = step_result.get("step_name", step_id)
    status = step_result.get("status", "unknown")
    duration_ms = step_result.get("duration_ms", 0)
    error = step_result.get("error")
    
    # Build log message
    log_data = {
        "event": "step_completed",
        "step_id": step_id,
        "step_name": step_name,
        "status": status,
        "timestamp": datetime.now(timezone.utc).isoformat()
    }
    
    if include_timing:
        log_data["duration_ms"] = duration_ms
        log_data["duration_seconds"] = duration_ms / 1000.0
    
    if include_outputs and "outputs" in step_result:
        log_data["outputs"] = step_result["outputs"]
    
    if error:
        log_data["error"] = error
        level = "error"  # Override level for errors
    
    # Log at appropriate level
    log_func = getattr(logger, level.lower(), logger.info)
    log_func(
        f"Step '{step_name}' completed with status '{status}' in {duration_ms}ms",
        extra={"structured": log_data}
    )
    
    # Send to OpenTelemetry if available
    if OTEL_AVAILABLE and tracer:
        with tracer.start_as_current_span(f"step.{step_id}") as span:
            span.set_attributes(log_data)
            if error:
                span.set_status(Status(StatusCode.ERROR, error))
            else:
                span.set_status(Status(StatusCode.OK))


def trace_workflow_start(
    workflow_name: str,
    workflow_id: str,
    context: Optional[Dict[str, Any]] = None,
    metadata: Optional[Dict[str, Any]] = None
) -> Optional[Any]:
    """
    Trace the start of a workflow execution.
    
    Args:
        workflow_name: Name of the workflow
        workflow_id: Unique workflow execution ID
        context: Workflow execution context
        metadata: Additional metadata to log
        
    Returns:
        Span object if OpenTelemetry is available, None otherwise
    """
    log_data = {
        "event": "workflow_started",
        "workflow_name": workflow_name,
        "workflow_id": workflow_id,
        "timestamp": datetime.now(timezone.utc).isoformat()
    }
    
    if context:
        log_data["context"] = context
    
    if metadata:
        log_data["metadata"] = metadata
    
    logger.info(
        f"Workflow '{workflow_name}' started (ID: {workflow_id})",
        extra={"structured": log_data}
    )
    
    # Start OpenTelemetry span if available
    if OTEL_AVAILABLE and tracer:
        span = tracer.start_span(f"workflow.{workflow_name}")
        span.set_attributes({
            "workflow.name": workflow_name,
            "workflow.id": workflow_id,
            "workflow.start_time": log_data["timestamp"]
        })
        return span
    
    return None


def trace_workflow_end(
    workflow_name: str,
    workflow_id: str,
    status: str,
    duration_ms: Optional[float] = None,
    outputs: Optional[Dict[str, Any]] = None,
    error: Optional[str] = None,
    span: Optional[Any] = None
) -> None:
    """
    Trace the end of a workflow execution.
    
    Args:
        workflow_name: Name of the workflow
        workflow_id: Unique workflow execution ID
        status: Final status (completed, failed, cancelled)
        duration_ms: Total execution time in milliseconds
        outputs: Workflow outputs
        error: Error message if failed
        span: OpenTelemetry span from trace_workflow_start
    """
    log_data = {
        "event": "workflow_completed",
        "workflow_name": workflow_name,
        "workflow_id": workflow_id,
        "status": status,
        "timestamp": datetime.now(timezone.utc).isoformat()
    }
    
    if duration_ms:
        log_data["duration_ms"] = duration_ms
        log_data["duration_seconds"] = duration_ms / 1000.0
    
    if outputs:
        log_data["outputs_summary"] = {
            "keys": list(outputs.keys()),
            "count": len(outputs)
        }
    
    if error:
        log_data["error"] = error
    
    level = "error" if error else "info"
    log_func = getattr(logger, level)
    
    log_func(
        f"Workflow '{workflow_name}' {status} (ID: {workflow_id})",
        extra={"structured": log_data}
    )
    
    # End OpenTelemetry span if provided
    if span and OTEL_AVAILABLE:
        span.set_attributes(log_data)
        if error:
            span.set_status(Status(StatusCode.ERROR, error))
        else:
            span.set_status(Status(StatusCode.OK))
        span.end()


@contextmanager
def trace_operation(operation_name: str, **attributes):
    """
    Context manager for tracing an operation.
    
    Usage:
        with trace_operation("database_query", query_type="select"):
            # Perform operation
            pass
    """
    start_time = time.time()
    
    logger.debug(f"Starting operation: {operation_name}", extra={"attributes": attributes})
    
    span = None
    if OTEL_AVAILABLE and tracer:
        span = tracer.start_span(operation_name)
        span.set_attributes(attributes)
    
    try:
        yield span
        
        duration_ms = (time.time() - start_time) * 1000
        logger.debug(
            f"Operation '{operation_name}' completed in {duration_ms:.2f}ms",
            extra={"duration_ms": duration_ms, "attributes": attributes}
        )
        
        if span:
            span.set_status(Status(StatusCode.OK))
            
    except Exception as e:
        duration_ms = (time.time() - start_time) * 1000
        logger.error(
            f"Operation '{operation_name}' failed after {duration_ms:.2f}ms: {str(e)}",
            extra={"duration_ms": duration_ms, "attributes": attributes, "error": str(e)}
        )
        
        if span:
            span.set_status(Status(StatusCode.ERROR, str(e)))
        raise
        
    finally:
        if span:
            span.end()


def log_metric(
    name: str,
    value: Union[int, float],
    metric_type: str = "gauge",
    tags: Optional[Dict[str, str]] = None,
    unit: Optional[str] = None
) -> None:
    """
    Log a metric value.
    
    Args:
        name: Metric name (e.g., "workflow.execution.duration")
        value: Metric value
        metric_type: Type of metric (counter, gauge, histogram)
        tags: Additional tags/labels
        unit: Unit of measurement (e.g., "ms", "bytes")
    """
    metric_data = {
        "metric": name,
        "value": value,
        "type": metric_type,
        "timestamp": datetime.now(timezone.utc).isoformat()
    }
    
    if tags:
        metric_data["tags"] = tags
    
    if unit:
        metric_data["unit"] = unit
    
    logger.info(f"Metric: {name}={value}{unit or ''}", extra={"metric": metric_data})


def log_event(
    event_name: str,
    event_type: str = "info",
    data: Optional[Dict[str, Any]] = None,
    workflow_id: Optional[str] = None,
    step_id: Optional[str] = None
) -> None:
    """
    Log a workflow event.
    
    Args:
        event_name: Name of the event
        event_type: Type of event (info, warning, error)
        data: Event data
        workflow_id: Associated workflow ID
        step_id: Associated step ID
    """
    event_data = {
        "event": event_name,
        "event_type": event_type,
        "timestamp": datetime.now(timezone.utc).isoformat()
    }
    
    if workflow_id:
        event_data["workflow_id"] = workflow_id
    
    if step_id:
        event_data["step_id"] = step_id
    
    if data:
        event_data["data"] = data
    
    level = "error" if event_type == "error" else "warning" if event_type == "warning" else "info"
    log_func = getattr(logger, level)
    
    log_func(f"Event: {event_name}", extra={"event": event_data})


def performance_monitor(func):
    """
    Decorator to monitor function performance.
    
    Usage:
        @performance_monitor
        async def my_function():
            pass
    """
    @wraps(func)
    async def async_wrapper(*args, **kwargs):
        func_name = f"{func.__module__}.{func.__name__}"
        
        with trace_operation(f"function.{func_name}"):
            start_time = time.time()
            
            try:
                result = await func(*args, **kwargs)
                duration_ms = (time.time() - start_time) * 1000
                
                log_metric(
                    f"function.{func_name}.duration",
                    duration_ms,
                    metric_type="histogram",
                    unit="ms"
                )
                
                return result
                
            except Exception as e:
                duration_ms = (time.time() - start_time) * 1000
                
                log_metric(
                    f"function.{func_name}.errors",
                    1,
                    metric_type="counter"
                )
                
                logger.error(
                    f"Function '{func_name}' failed after {duration_ms:.2f}ms",
                    exc_info=True
                )
                raise
    
    @wraps(func)
    def sync_wrapper(*args, **kwargs):
        func_name = f"{func.__module__}.{func.__name__}"
        
        with trace_operation(f"function.{func_name}"):
            start_time = time.time()
            
            try:
                result = func(*args, **kwargs)
                duration_ms = (time.time() - start_time) * 1000
                
                log_metric(
                    f"function.{func_name}.duration",
                    duration_ms,
                    metric_type="histogram",
                    unit="ms"
                )
                
                return result
                
            except Exception as e:
                duration_ms = (time.time() - start_time) * 1000
                
                log_metric(
                    f"function.{func_name}.errors",
                    1,
                    metric_type="counter"
                )
                
                logger.error(
                    f"Function '{func_name}' failed after {duration_ms:.2f}ms",
                    exc_info=True
                )
                raise
    
    # Return appropriate wrapper based on function type
    import asyncio
    if asyncio.iscoroutinefunction(func):
        return async_wrapper
    else:
        return sync_wrapper


class WorkflowMonitor:
    """
    High-level monitoring interface for workflows.
    """
    
    def __init__(self, workflow_name: str, workflow_id: str):
        self.workflow_name = workflow_name
        self.workflow_id = workflow_id
        self.start_time = None
        self.span = None
        self.step_count = 0
        self.error_count = 0
    
    def start(self, context: Optional[Dict[str, Any]] = None) -> None:
        """Start monitoring the workflow."""
        self.start_time = time.time()
        self.span = trace_workflow_start(
            self.workflow_name,
            self.workflow_id,
            context
        )
    
    async def trace_workflow_start(
        self,
        workflow_id: str,
        workflow_name: str,
        context: Optional[Dict[str, Any]] = None
    ) -> None:
        """Async wrapper for trace_workflow_start."""
        self.start()
    
    async def trace_workflow_end(
        self,
        workflow_id: str,
        status: str,
        outputs: Optional[Dict[str, Any]] = None,
        error: Optional[str] = None
    ) -> None:
        """Async wrapper for trace_workflow_end."""
        self.end(status, outputs, error)
    
    def log_step(
        self,
        step_id: str,
        step_name: str,
        status: str,
        duration_ms: float,
        error: Optional[str] = None
    ) -> None:
        """Log a step execution."""
        self.step_count += 1
        
        if error or status in ["failed", "error"]:
            self.error_count += 1
        
        log_step_result({
            "step_id": step_id,
            "step_name": step_name,
            "status": status,
            "duration_ms": duration_ms,
            "error": error,
            "workflow_id": self.workflow_id
        })
        
        # Log metrics
        log_metric(
            f"workflow.{self.workflow_name}.steps.total",
            self.step_count,
            metric_type="counter"
        )
        
        if error:
            log_metric(
                f"workflow.{self.workflow_name}.steps.errors",
                self.error_count,
                metric_type="counter"
            )
    
    def end(
        self,
        status: str,
        outputs: Optional[Dict[str, Any]] = None,
        error: Optional[str] = None
    ) -> None:
        """End monitoring the workflow."""
        if self.start_time:
            duration_ms = (time.time() - self.start_time) * 1000
        else:
            duration_ms = None
        
        trace_workflow_end(
            self.workflow_name,
            self.workflow_id,
            status,
            duration_ms,
            outputs,
            error,
            self.span
        )
        
        # Log final metrics
        if duration_ms:
            log_metric(
                f"workflow.{self.workflow_name}.duration",
                duration_ms,
                metric_type="histogram",
                unit="ms"
            )
        
        log_metric(
            f"workflow.{self.workflow_name}.completed",
            1,
            metric_type="counter",
            tags={"status": status}
        )
        
        if self.error_count > 0:
            error_rate = self.error_count / max(self.step_count, 1)
            log_metric(
                f"workflow.{self.workflow_name}.error_rate",
                error_rate,
                metric_type="gauge"
            )


# Structured logging formatter
class StructuredFormatter(logging.Formatter):
    """
    Custom formatter that outputs structured JSON logs.
    """
    
    def format(self, record: logging.LogRecord) -> str:
        log_data = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno
        }
        
        # Add extra fields
        if hasattr(record, "structured"):
            log_data.update(record.structured)
        
        if hasattr(record, "event"):
            log_data["event"] = record.event
        
        if hasattr(record, "metric"):
            log_data["metric"] = record.metric
        
        # Add exception info if present
        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)
        
        return json.dumps(log_data)


# Configure structured logging
def configure_structured_logging(level: str = "INFO") -> None:
    """
    Configure structured JSON logging.
    
    Args:
        level: Log level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
    """
    handler = logging.StreamHandler()
    handler.setFormatter(StructuredFormatter())
    
    logging.basicConfig(
        level=getattr(logging, level.upper()),
        handlers=[handler]
    )


# Export public API
__all__ = [
    "log_step_result",
    "trace_workflow_start",
    "trace_workflow_end",
    "trace_operation",
    "log_metric",
    "log_event",
    "performance_monitor",
    "WorkflowMonitor",
    "StructuredFormatter",
    "configure_structured_logging",
    "LogLevel",
    "MetricType"
]