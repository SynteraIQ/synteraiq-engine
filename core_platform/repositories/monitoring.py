"""
Repository monitoring utilities for production environments.
Provides query metrics, performance tracking, and health checks.
"""

import logging
import time
from typing import Dict, Any, Optional, List, Callable
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from collections import deque
import asyncio

logger = logging.getLogger(__name__)

@dataclass
class QueryMetric:
    """Single query metric data."""
    operation: str
    model: str
    duration_ms: float
    timestamp: datetime
    success: bool
    error: Optional[str] = None
    
class RepositoryMonitor:
    """
    Monitor repository operations for performance and health.
    
    Features:
    - Query performance tracking
    - Slow query detection
    - Error rate monitoring
    - Health check endpoint data
    """
    
    def __init__(self, max_history: int = 1000):
        """
        Initialize monitor.
        
        Args:
            max_history: Maximum number of metrics to keep in memory
        """
        self.metrics: deque = deque(maxlen=max_history)
        self.slow_query_threshold_ms = 100
        self.error_count = 0
        self.total_queries = 0
        self.start_time = time.time()
        
    async def track_query(self, func: Callable, operation: str, model: str):
        """
        Decorator/wrapper to track query execution.
        
        Usage:
            result = await monitor.track_query(
                lambda: repo.get_by_id(id),
                "get_by_id",
                "Account"
            )
        """
        start = time.time()
        success = True
        error = None
        
        try:
            result = await func()
            return result
        except Exception as e:
            success = False
            error = str(e)
            self.error_count += 1
            raise
        finally:
            duration_ms = (time.time() - start) * 1000
            self.total_queries += 1
            
            # Record metric
            metric = QueryMetric(
                operation=operation,
                model=model,
                duration_ms=round(duration_ms, 2),
                timestamp=datetime.now(),
                success=success,
                error=error
            )
            self.metrics.append(metric)
            
            # Log slow queries
            if duration_ms > self.slow_query_threshold_ms:
                logger.warning(
                    f"Slow query detected: {model}.{operation} took {duration_ms:.2f}ms"
                )
    
    def get_stats(self) -> Dict[str, Any]:
        """Get current monitoring statistics."""
        if not self.metrics:
            return {
                "status": "healthy",
                "uptime_seconds": int(time.time() - self.start_time),
                "total_queries": 0,
                "error_rate": 0,
                "avg_query_time_ms": 0,
                "slow_queries_last_hour": 0
            }
        
        # Calculate stats from recent metrics
        now = datetime.now()
        hour_ago = now - timedelta(hours=1)
        recent_metrics = [m for m in self.metrics if m.timestamp > hour_ago]
        
        # Calculate averages
        if recent_metrics:
            avg_duration = sum(m.duration_ms for m in recent_metrics) / len(recent_metrics)
            slow_count = sum(1 for m in recent_metrics if m.duration_ms > self.slow_query_threshold_ms)
            recent_errors = sum(1 for m in recent_metrics if not m.success)
            error_rate = (recent_errors / len(recent_metrics)) * 100 if recent_metrics else 0
        else:
            avg_duration = 0
            slow_count = 0
            error_rate = 0
        
        # Determine health status
        status = "healthy"
        if error_rate > 10:
            status = "degraded"
        elif error_rate > 50:
            status = "unhealthy"
        
        return {
            "status": status,
            "uptime_seconds": int(time.time() - self.start_time),
            "total_queries": self.total_queries,
            "total_errors": self.error_count,
            "error_rate": round(error_rate, 2),
            "avg_query_time_ms": round(avg_duration, 2),
            "slow_queries_last_hour": slow_count,
            "metrics_in_memory": len(self.metrics)
        }
    
    def get_slow_queries(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Get recent slow queries."""
        slow_queries = [
            {
                "operation": m.operation,
                "model": m.model,
                "duration_ms": m.duration_ms,
                "timestamp": m.timestamp.isoformat()
            }
            for m in self.metrics
            if m.duration_ms > self.slow_query_threshold_ms
        ]
        
        # Return most recent ones
        return sorted(slow_queries, key=lambda x: x["timestamp"], reverse=True)[:limit]
    
    def get_error_summary(self) -> Dict[str, Any]:
        """Get summary of recent errors."""
        errors = [m for m in self.metrics if not m.success]
        
        if not errors:
            return {"error_count": 0, "recent_errors": []}
        
        # Group errors by type
        error_types = {}
        for e in errors:
            error_type = e.error.split(":")[0] if e.error else "Unknown"
            error_types[error_type] = error_types.get(error_type, 0) + 1
        
        return {
            "error_count": len(errors),
            "error_types": error_types,
            "recent_errors": [
                {
                    "operation": e.operation,
                    "model": e.model,
                    "error": e.error,
                    "timestamp": e.timestamp.isoformat()
                }
                for e in errors[-5:]  # Last 5 errors
            ]
        }
    
    def clear_metrics(self) -> None:
        """Clear all collected metrics (useful for testing)."""
        self.metrics.clear()
        self.error_count = 0
        self.total_queries = 0


# Global monitor instance (singleton)
_monitor: Optional[RepositoryMonitor] = None

def get_monitor() -> RepositoryMonitor:
    """Get or create the global repository monitor."""
    global _monitor
    if _monitor is None:
        _monitor = RepositoryMonitor()
    return _monitor


class MonitoredRepository:
    """
    Mixin to automatically monitor repository operations.
    
    Usage:
        class AccountRepository(BaseRepository[Account], MonitoredRepository):
            def __init__(self, session):
                BaseRepository.__init__(self, Account, session)
                MonitoredRepository.__init__(self)
    """
    
    def __init__(self):
        self.monitor = get_monitor()
        
    async def _monitored_operation(self, operation: str, func: Callable):
        """Execute an operation with monitoring."""
        model_name = getattr(self, '_model_name', 'Unknown')
        return await self.monitor.track_query(func, operation, model_name)