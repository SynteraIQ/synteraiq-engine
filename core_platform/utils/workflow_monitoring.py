"""
Workflow Monitoring and Metrics

Provides monitoring, metrics collection, and alerting for workflow operations.
Integrates with monitoring systems like Prometheus, DataDog, or CloudWatch.
"""

import time
import logging
from typing import Dict, Any, Optional, Callable
from uuid import UUID
from datetime import datetime, timedelta
from functools import wraps
from enum import Enum

logger = logging.getLogger(__name__)


class WorkflowMetrics:
    """
    Collects and reports workflow metrics.
    
    Metrics tracked:
    - Workflow creation count
    - Workflow execution time
    - Approval processing time
    - Error rates
    - SLA compliance
    """
    
    def __init__(self):
        self.metrics = {
            "workflows_created": 0,
            "workflows_started": 0,
            "workflows_completed": 0,
            "workflows_failed": 0,
            "approvals_processed": 0,
            "approvals_rejected": 0,
            "sla_breaches": 0,
            "total_execution_time": 0,
            "errors_by_type": {}
        }
        self.timings = []
    
    def record_workflow_created(self, workflow_type: str, account_id: UUID):
        """Record workflow creation."""
        self.metrics["workflows_created"] += 1
        logger.info(
            "Workflow created",
            extra={
                "metric": "workflow_created",
                "workflow_type": workflow_type,
                "account_id": str(account_id),
                "count": self.metrics["workflows_created"]
            }
        )
    
    def record_workflow_started(self, workflow_id: UUID, entity_type: str):
        """Record workflow start."""
        self.metrics["workflows_started"] += 1
        logger.info(
            "Workflow started",
            extra={
                "metric": "workflow_started",
                "workflow_id": str(workflow_id),
                "entity_type": entity_type,
                "count": self.metrics["workflows_started"]
            }
        )
    
    def record_workflow_completed(
        self,
        workflow_id: UUID,
        duration_seconds: float,
        steps_count: int
    ):
        """Record workflow completion."""
        self.metrics["workflows_completed"] += 1
        self.metrics["total_execution_time"] += duration_seconds
        
        logger.info(
            "Workflow completed",
            extra={
                "metric": "workflow_completed",
                "workflow_id": str(workflow_id),
                "duration_seconds": round(duration_seconds, 2),
                "steps_count": steps_count,
                "avg_time_per_step": round(duration_seconds / steps_count, 2) if steps_count > 0 else 0
            }
        )
    
    def record_workflow_failed(
        self,
        workflow_id: UUID,
        error_type: str,
        error_message: str
    ):
        """Record workflow failure."""
        self.metrics["workflows_failed"] += 1
        
        if error_type not in self.metrics["errors_by_type"]:
            self.metrics["errors_by_type"][error_type] = 0
        self.metrics["errors_by_type"][error_type] += 1
        
        logger.error(
            "Workflow failed",
            extra={
                "metric": "workflow_failed",
                "workflow_id": str(workflow_id),
                "error_type": error_type,
                "error_message": error_message,
                "total_failures": self.metrics["workflows_failed"]
            }
        )
    
    def record_approval_processed(
        self,
        approval_id: UUID,
        action: str,  # "approved" or "rejected"
        processing_time: float
    ):
        """Record approval processing."""
        self.metrics["approvals_processed"] += 1
        
        if action == "rejected":
            self.metrics["approvals_rejected"] += 1
        
        logger.info(
            f"Approval {action}",
            extra={
                "metric": f"approval_{action}",
                "approval_id": str(approval_id),
                "processing_time": round(processing_time, 2),
                "total_processed": self.metrics["approvals_processed"]
            }
        )
    
    def record_sla_breach(
        self,
        workflow_id: UUID,
        step_id: UUID,
        expected_hours: int,
        actual_hours: float
    ):
        """Record SLA breach."""
        self.metrics["sla_breaches"] += 1
        
        logger.warning(
            "SLA breach detected",
            extra={
                "metric": "sla_breach",
                "workflow_id": str(workflow_id),
                "step_id": str(step_id),
                "expected_hours": expected_hours,
                "actual_hours": round(actual_hours, 2),
                "breach_hours": round(actual_hours - expected_hours, 2),
                "total_breaches": self.metrics["sla_breaches"]
            }
        )
    
    def get_metrics_summary(self) -> Dict[str, Any]:
        """Get summary of all metrics."""
        success_rate = 0
        if self.metrics["workflows_started"] > 0:
            success_rate = (
                self.metrics["workflows_completed"] / 
                self.metrics["workflows_started"]
            ) * 100
        
        avg_execution_time = 0
        if self.metrics["workflows_completed"] > 0:
            avg_execution_time = (
                self.metrics["total_execution_time"] / 
                self.metrics["workflows_completed"]
            )
        
        return {
            "total_created": self.metrics["workflows_created"],
            "total_started": self.metrics["workflows_started"],
            "total_completed": self.metrics["workflows_completed"],
            "total_failed": self.metrics["workflows_failed"],
            "success_rate": round(success_rate, 2),
            "avg_execution_time": round(avg_execution_time, 2),
            "total_approvals": self.metrics["approvals_processed"],
            "rejection_rate": round(
                (self.metrics["approvals_rejected"] / self.metrics["approvals_processed"] * 100)
                if self.metrics["approvals_processed"] > 0 else 0,
                2
            ),
            "sla_breaches": self.metrics["sla_breaches"],
            "errors_by_type": self.metrics["errors_by_type"]
        }


class WorkflowHealthCheck:
    """
    Performs health checks on workflow system.
    """
    
    def __init__(self, metrics: WorkflowMetrics):
        self.metrics = metrics
        self.health_status = {
            "healthy": True,
            "checks": {},
            "last_check": None
        }
    
    async def check_workflow_health(self, session) -> Dict[str, Any]:
        """
        Perform comprehensive health check.
        
        Checks:
        - Database connectivity
        - Error rates
        - Processing delays
        - SLA compliance
        """
        self.health_status["last_check"] = datetime.utcnow().isoformat()
        checks = {}
        
        # Check database connectivity
        try:
            from sqlalchemy import text
            await session.execute(text("SELECT 1"))
            checks["database"] = {"status": "healthy", "message": "Database responsive"}
        except Exception as e:
            checks["database"] = {"status": "unhealthy", "message": str(e)}
            self.health_status["healthy"] = False
        
        # Check error rates
        metrics_summary = self.metrics.get_metrics_summary()
        error_rate = 100 - metrics_summary["success_rate"]
        
        if error_rate > 10:  # More than 10% failure rate
            checks["error_rate"] = {
                "status": "warning" if error_rate < 25 else "critical",
                "message": f"High error rate: {error_rate}%",
                "value": error_rate
            }
            if error_rate > 25:
                self.health_status["healthy"] = False
        else:
            checks["error_rate"] = {
                "status": "healthy",
                "message": f"Error rate within limits: {error_rate}%",
                "value": error_rate
            }
        
        # Check SLA compliance
        if self.metrics.metrics["sla_breaches"] > 5:
            checks["sla_compliance"] = {
                "status": "warning",
                "message": f"Multiple SLA breaches: {self.metrics.metrics['sla_breaches']}",
                "value": self.metrics.metrics["sla_breaches"]
            }
        else:
            checks["sla_compliance"] = {
                "status": "healthy",
                "message": "SLA compliance good",
                "value": self.metrics.metrics["sla_breaches"]
            }
        
        # Check processing delays
        avg_time = metrics_summary["avg_execution_time"]
        if avg_time > 3600:  # More than 1 hour average
            checks["processing_time"] = {
                "status": "warning",
                "message": f"High average processing time: {avg_time/3600:.1f} hours",
                "value": avg_time
            }
        else:
            checks["processing_time"] = {
                "status": "healthy",
                "message": f"Normal processing time: {avg_time:.0f} seconds",
                "value": avg_time
            }
        
        self.health_status["checks"] = checks
        return self.health_status


def monitor_performance(operation_name: str):
    """
    Decorator to monitor function performance.
    
    Usage:
        @monitor_performance("create_workflow")
        async def create_workflow(...):
            ...
    """
    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            start_time = time.time()
            operation_id = f"{operation_name}_{int(start_time)}"
            
            logger.debug(
                f"Starting {operation_name}",
                extra={
                    "operation": operation_name,
                    "operation_id": operation_id
                }
            )
            
            try:
                result = await func(*args, **kwargs)
                
                elapsed = time.time() - start_time
                logger.info(
                    f"Completed {operation_name}",
                    extra={
                        "operation": operation_name,
                        "operation_id": operation_id,
                        "duration_ms": int(elapsed * 1000),
                        "status": "success"
                    }
                )
                
                # Record metric
                if hasattr(args[0], 'metrics'):
                    args[0].metrics.timings.append({
                        "operation": operation_name,
                        "duration": elapsed,
                        "timestamp": datetime.utcnow()
                    })
                
                return result
                
            except Exception as e:
                elapsed = time.time() - start_time
                logger.error(
                    f"Failed {operation_name}",
                    extra={
                        "operation": operation_name,
                        "operation_id": operation_id,
                        "duration_ms": int(elapsed * 1000),
                        "status": "error",
                        "error_type": type(e).__name__,
                        "error_message": str(e)
                    }
                )
                raise
        
        return wrapper
    return decorator


# Global metrics instance
workflow_metrics = WorkflowMetrics()
health_checker = WorkflowHealthCheck(workflow_metrics)


def get_metrics() -> WorkflowMetrics:
    """Get global metrics instance."""
    return workflow_metrics


def get_health_checker() -> WorkflowHealthCheck:
    """Get global health checker instance."""
    return health_checker