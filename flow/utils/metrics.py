"""
Workflow metrics collection and tracking.

Minimal implementation for tracking workflow performance and costs.
"""
from dataclasses import dataclass, field
from typing import Dict, List, Optional
from datetime import datetime, timezone
from uuid import UUID
import logging

logger = logging.getLogger(__name__)


@dataclass
class StepMetrics:
    """Metrics for a single step execution."""
    step_id: str
    duration_ms: float
    retry_count: int = 0
    success: bool = True
    error: Optional[str] = None
    cost: float = 0.0
    tokens_used: int = 0
    
    def to_dict(self) -> Dict:
        """Convert to dictionary for storage."""
        return {
            "step_id": self.step_id,
            "duration_ms": self.duration_ms,
            "retry_count": self.retry_count,
            "success": self.success,
            "error": self.error,
            "cost": self.cost,
            "tokens_used": self.tokens_used
        }


@dataclass
class WorkflowMetrics:
    """Aggregated metrics for workflow execution."""
    workflow_id: str
    workflow_run_id: str
    total_duration_ms: float = 0.0
    step_metrics: List[StepMetrics] = field(default_factory=list)
    total_cost: float = 0.0
    total_tokens: int = 0
    error_rate: float = 0.0
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    
    def add_step_metrics(self, metrics: StepMetrics):
        """Add metrics for a step."""
        self.step_metrics.append(metrics)
        self.total_cost += metrics.cost
        self.total_tokens += metrics.tokens_used
        self._recalculate()
    
    def _recalculate(self):
        """Recalculate aggregate metrics."""
        if self.step_metrics:
            self.total_duration_ms = sum(m.duration_ms for m in self.step_metrics)
            failed = sum(1 for m in self.step_metrics if not m.success)
            self.error_rate = failed / len(self.step_metrics)
    
    def get_step_durations(self) -> Dict[str, float]:
        """Get duration for each step."""
        return {m.step_id: m.duration_ms for m in self.step_metrics}
    
    def get_retry_counts(self) -> Dict[str, int]:
        """Get retry count for each step."""
        return {m.step_id: m.retry_count for m in self.step_metrics if m.retry_count > 0}
    
    async def save_to_timeseries(self):
        """Save metrics to time series database (Prometheus/CloudWatch/etc)."""
        logger.info(f"[MOCK] Saving metrics for workflow run {self.workflow_run_id}")
        # In production, this would push to metrics service
        logger.info(f"  Total duration: {self.total_duration_ms}ms")
        logger.info(f"  Total cost: ${self.total_cost:.4f}")
        logger.info(f"  Error rate: {self.error_rate:.2%}")
    
    def to_dict(self) -> Dict:
        """Convert to dictionary for storage."""
        return {
            "workflow_id": self.workflow_id,
            "workflow_run_id": self.workflow_run_id,
            "total_duration_ms": self.total_duration_ms,
            "total_cost": self.total_cost,
            "total_tokens": self.total_tokens,
            "error_rate": self.error_rate,
            "timestamp": self.timestamp.isoformat(),
            "step_metrics": [m.to_dict() for m in self.step_metrics],
            "step_durations": self.get_step_durations(),
            "retry_counts": self.get_retry_counts()
        }


class MetricsCollector:
    """Singleton for collecting workflow metrics."""
    
    _instance = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance.metrics = {}
        return cls._instance
    
    def start_workflow(self, workflow_id: str, workflow_run_id: str) -> WorkflowMetrics:
        """Start tracking metrics for a workflow run."""
        metrics = WorkflowMetrics(
            workflow_id=workflow_id,
            workflow_run_id=workflow_run_id
        )
        self.metrics[workflow_run_id] = metrics
        return metrics
    
    def record_step(
        self,
        workflow_run_id: str,
        step_id: str,
        duration_ms: float,
        success: bool = True,
        error: Optional[str] = None,
        cost: float = 0.0,
        tokens_used: int = 0,
        retry_count: int = 0
    ):
        """Record metrics for a step execution."""
        if workflow_run_id in self.metrics:
            step_metrics = StepMetrics(
                step_id=step_id,
                duration_ms=duration_ms,
                success=success,
                error=error,
                cost=cost,
                tokens_used=tokens_used,
                retry_count=retry_count
            )
            self.metrics[workflow_run_id].add_step_metrics(step_metrics)
    
    def get_metrics(self, workflow_run_id: str) -> Optional[WorkflowMetrics]:
        """Get metrics for a workflow run."""
        return self.metrics.get(workflow_run_id)
    
    async def flush(self, workflow_run_id: str):
        """Flush metrics to storage."""
        if workflow_run_id in self.metrics:
            await self.metrics[workflow_run_id].save_to_timeseries()
            # Keep in memory for now, in production would clear
            # del self.metrics[workflow_run_id]