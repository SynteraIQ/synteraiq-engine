"""
Metrics API endpoint

Provides a simple way to retrieve orchestrator metrics.
"""

from orchestrator.observability import get_metrics_collector
from typing import Dict, Any


def get_summary() -> Dict[str, Any]:
    """
    Get metrics summary
    
    Returns:
        Dict containing metrics summary including:
        - Total plans executed
        - Success/failure rates
        - Average durations
        - Cache hit rates
        - Recent plan runs
    """
    return get_metrics_collector().get_summary()


def get_plan_metrics(run_id: str) -> Dict[str, Any]:
    """
    Get detailed metrics for a specific plan run
    
    Args:
        run_id: The run ID to get metrics for
        
    Returns:
        Dict containing plan run details or None if not found
    """
    mc = get_metrics_collector()
    if run_id in mc._plan_runs:
        run = mc._plan_runs[run_id]
        return {
            "plan_id": run.plan_id,
            "plan_name": run.plan_name,
            "run_id": run.run_id,
            "status": run.status,
            "start_time": run.start_time,
            "end_time": run.end_time,
            "duration_ms": run.duration_ms,
            "total_steps": run.total_steps,
            "steps_completed": run.steps_completed,
            "steps_failed": run.steps_failed,
            "steps_skipped": run.steps_skipped,
            "cache_hits": run.cache_hits,
            "total_retries": run.total_retries,
            "metadata": run.metadata,
            "step_metrics": [
                {
                    "step_id": s.step_id,
                    "step_name": s.step_name,
                    "executor_type": s.executor_type,
                    "status": s.status,
                    "duration_ms": s.duration_ms,
                    "cache_hit": s.cache_hit,
                    "retry_count": s.retry_count,
                    "input_size": s.input_size,
                    "output_size": s.output_size,
                    "error": s.error
                }
                for s in run.step_metrics
            ]
        }
    return None


def get_executor_stats() -> Dict[str, Any]:
    """
    Get statistics by executor type
    
    Returns:
        Dict with stats grouped by executor type
    """
    mc = get_metrics_collector()
    executor_stats = {}
    
    for run in mc._plan_runs.values():
        for step in run.step_metrics:
            executor_type = step.executor_type
            if executor_type not in executor_stats:
                executor_stats[executor_type] = {
                    "total_executions": 0,
                    "successful": 0,
                    "failed": 0,
                    "skipped": 0,
                    "total_duration_ms": 0,
                    "avg_duration_ms": 0,
                    "cache_hits": 0,
                    "total_retries": 0,
                    "avg_input_size": 0,
                    "avg_output_size": 0
                }
            
            stats = executor_stats[executor_type]
            stats["total_executions"] += 1
            
            if step.status == "success":
                stats["successful"] += 1
            elif step.status == "failed":
                stats["failed"] += 1
            elif step.status == "skipped":
                stats["skipped"] += 1
            
            if step.duration_ms:
                stats["total_duration_ms"] += step.duration_ms
            
            if step.cache_hit:
                stats["cache_hits"] += 1
            
            stats["total_retries"] += step.retry_count
            stats["avg_input_size"] = (
                (stats["avg_input_size"] * (stats["total_executions"] - 1) + step.input_size) 
                / stats["total_executions"]
            )
            stats["avg_output_size"] = (
                (stats["avg_output_size"] * (stats["total_executions"] - 1) + step.output_size) 
                / stats["total_executions"]
            )
    
    # Calculate averages
    for executor_type, stats in executor_stats.items():
        if stats["total_executions"] > 0:
            stats["avg_duration_ms"] = stats["total_duration_ms"] / stats["total_executions"]
            stats["success_rate"] = stats["successful"] / stats["total_executions"]
            stats["cache_hit_rate"] = stats["cache_hits"] / stats["total_executions"]
    
    return executor_stats


def clear_metrics() -> Dict[str, str]:
    """
    Clear all collected metrics (admin operation)
    
    Returns:
        Confirmation message
    """
    mc = get_metrics_collector()
    plan_count = len(mc._plan_runs)
    mc._plan_runs.clear()
    mc._recent_errors.clear()
    return {
        "status": "success",
        "message": f"Cleared metrics for {plan_count} plan runs"
    }


# Example usage for FastAPI/Flask integration
"""
# FastAPI example:
from fastapi import FastAPI, HTTPException
from api.metrics import get_summary, get_plan_metrics, get_executor_stats

app = FastAPI()

@app.get("/metrics/summary")
async def metrics_summary():
    return get_summary()

@app.get("/metrics/plan/{run_id}")
async def plan_metrics(run_id: str):
    metrics = get_plan_metrics(run_id)
    if metrics is None:
        raise HTTPException(status_code=404, detail="Plan run not found")
    return metrics

@app.get("/metrics/executors")
async def executor_metrics():
    return get_executor_stats()
"""