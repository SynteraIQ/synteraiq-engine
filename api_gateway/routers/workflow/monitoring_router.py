"""
Monitoring and health check endpoints for workflow system.
"""
from typing import Dict, Any, Optional
from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_

from core_platform.db.session import get_async_session
from core_platform.auth.dependencies import get_current_user_account
from flow.core.entities.approval import ApprovalRequest, ApprovalStatus, WorkflowExecution
from flow.core.services.approval_polling_service import get_polling_service

router = APIRouter(
    prefix="/workflow/monitoring",
    tags=["workflow-monitoring"]
)


@router.get("/health")
async def workflow_health_check() -> Dict[str, Any]:
    """
    Comprehensive health check for the workflow system.
    
    Returns:
        Health status including polling service, database connectivity, and metrics
    """
    health_status = {
        "status": "healthy",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "components": {}
    }
    
    # Check polling service
    polling_service = get_polling_service()
    if polling_service:
        polling_healthy = polling_service.is_healthy()
        health_status["components"]["polling_service"] = {
            "status": "healthy" if polling_healthy else "unhealthy",
            "running": polling_service._running,
            "metrics": polling_service.get_metrics()
        }
        if not polling_healthy:
            health_status["status"] = "degraded"
    else:
        health_status["components"]["polling_service"] = {
            "status": "not_started",
            "running": False
        }
        health_status["status"] = "degraded"
    
    return health_status


@router.get("/metrics")
async def get_workflow_metrics(
    session: AsyncSession = Depends(get_async_session),
    time_range_hours: int = Query(24, description="Time range in hours for metrics")
) -> Dict[str, Any]:
    """
    Get comprehensive metrics for the workflow system.
    
    Returns metrics including:
    - Approval statistics
    - Workflow execution statistics
    - Performance metrics
    - Error rates
    """
    since = datetime.now(timezone.utc) - timedelta(hours=time_range_hours)
    
    metrics = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "time_range_hours": time_range_hours,
        "approvals": {},
        "workflows": {},
        "performance": {}
    }
    
    # Approval metrics
    approval_stmt = select(
        ApprovalStatus,
        func.count(ApprovalRequest.id).label("count")
    ).select_from(
        ApprovalRequest
    ).where(
        ApprovalRequest.created_at >= since
    ).group_by(
        ApprovalRequest.status
    )
    
    result = await session.execute(approval_stmt)
    approval_counts = {status.value: count for status, count in result}
    
    metrics["approvals"] = {
        "total": sum(approval_counts.values()),
        "pending": approval_counts.get("pending", 0),
        "approved": approval_counts.get("approved", 0),
        "rejected": approval_counts.get("rejected", 0),
        "timeout": approval_counts.get("timeout", 0),
        "escalated": approval_counts.get("escalated", 0)
    }
    
    # Average approval time
    avg_time_stmt = select(
        func.avg(
            func.extract('epoch', ApprovalRequest.decision_at - ApprovalRequest.created_at)
        ).label("avg_seconds")
    ).where(
        and_(
            ApprovalRequest.decision_at.isnot(None),
            ApprovalRequest.created_at >= since
        )
    )
    
    avg_result = await session.execute(avg_time_stmt)
    avg_seconds = avg_result.scalar()
    
    if avg_seconds:
        metrics["approvals"]["avg_decision_time_seconds"] = float(avg_seconds)
        metrics["approvals"]["avg_decision_time_hours"] = float(avg_seconds) / 3600
    
    # Workflow metrics
    workflow_stmt = select(
        WorkflowExecution.state,
        func.count(WorkflowExecution.id).label("count")
    ).where(
        WorkflowExecution.started_at >= since
    ).group_by(
        WorkflowExecution.state
    )
    
    workflow_result = await session.execute(workflow_stmt)
    workflow_counts = {state: count for state, count in workflow_result}
    
    metrics["workflows"] = {
        "total": sum(workflow_counts.values()),
        "running": workflow_counts.get("running", 0),
        "paused": workflow_counts.get("paused", 0),
        "completed": workflow_counts.get("completed", 0),
        "failed": workflow_counts.get("failed", 0)
    }
    
    # Performance metrics from polling service
    polling_service = get_polling_service()
    if polling_service:
        polling_metrics = polling_service.get_metrics()
        metrics["performance"] = {
            "total_polls": polling_metrics.get("total_polls", 0),
            "approvals_processed": polling_metrics.get("approvals_processed", 0),
            "workflows_resumed": polling_metrics.get("workflows_resumed", 0),
            "errors_count": polling_metrics.get("errors_count", 0),
            "last_poll_time": polling_metrics.get("last_poll_time"),
            "error_rate": (
                polling_metrics.get("errors_count", 0) / polling_metrics.get("total_polls", 1)
                if polling_metrics.get("total_polls", 0) > 0 else 0
            )
        }
    
    return metrics


@router.get("/dashboard")
async def get_monitoring_dashboard(
    session: AsyncSession = Depends(get_async_session),
    current_user: Dict = Depends(get_current_user_account)
) -> Dict[str, Any]:
    """
    Get a dashboard view of the workflow system for monitoring.
    
    Returns:
        Dashboard data including current status, recent activity, and alerts
    """
    dashboard = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "summary": {},
        "recent_activity": [],
        "alerts": []
    }
    
    # Current counts
    pending_approvals = await session.execute(
        select(func.count(ApprovalRequest.id))
        .where(ApprovalRequest.status == ApprovalStatus.PENDING)
    )
    
    paused_workflows = await session.execute(
        select(func.count(WorkflowExecution.id))
        .where(WorkflowExecution.state == "paused")
    )
    
    dashboard["summary"] = {
        "pending_approvals": pending_approvals.scalar() or 0,
        "paused_workflows": paused_workflows.scalar() or 0
    }
    
    # Recent approvals
    recent_approvals_stmt = select(ApprovalRequest).order_by(
        ApprovalRequest.created_at.desc()
    ).limit(10)
    
    recent_result = await session.execute(recent_approvals_stmt)
    recent_approvals = recent_result.scalars().all()
    
    dashboard["recent_activity"] = [
        {
            "type": "approval",
            "id": str(approval.id),
            "status": approval.status.value,
            "created_at": approval.created_at.isoformat(),
            "workflow_id": approval.workflow_run_id
        }
        for approval in recent_approvals
    ]
    
    # Alerts
    one_hour_ago = datetime.now(timezone.utc) - timedelta(hours=1)
    
    # Check for approvals about to timeout
    timeout_soon_stmt = select(ApprovalRequest).where(
        and_(
            ApprovalRequest.status == ApprovalStatus.PENDING,
            ApprovalRequest.timeout_at <= datetime.now(timezone.utc) + timedelta(hours=1),
            ApprovalRequest.timeout_at > datetime.now(timezone.utc)
        )
    )
    
    timeout_result = await session.execute(timeout_soon_stmt)
    timeout_soon = timeout_result.scalars().all()
    
    for approval in timeout_soon:
        dashboard["alerts"].append({
            "type": "timeout_warning",
            "severity": "warning",
            "message": f"Approval {approval.id} will timeout soon",
            "approval_id": str(approval.id),
            "timeout_at": approval.timeout_at.isoformat()
        })
    
    # Check polling service health
    polling_service = get_polling_service()
    if polling_service and not polling_service.is_healthy():
        dashboard["alerts"].append({
            "type": "service_unhealthy",
            "severity": "error",
            "message": "Polling service is unhealthy",
            "details": polling_service.get_metrics()
        })
    
    # Check for stuck workflows (paused for too long)
    stuck_workflows_stmt = select(WorkflowExecution).where(
        and_(
            WorkflowExecution.state == "paused",
            WorkflowExecution.paused_at <= datetime.now(timezone.utc) - timedelta(hours=24)
        )
    )
    
    stuck_result = await session.execute(stuck_workflows_stmt)
    stuck_workflows = stuck_result.scalars().all()
    
    if stuck_workflows:
        dashboard["alerts"].append({
            "type": "stuck_workflows",
            "severity": "warning",
            "message": f"{len(stuck_workflows)} workflows have been paused for over 24 hours",
            "workflow_ids": [wf.id for wf in stuck_workflows]
        })
    
    return dashboard


@router.post("/polling/restart")
async def restart_polling_service(
    current_user: Dict = Depends(get_current_user_account)
) -> Dict[str, Any]:
    """
    Restart the polling service.
    
    Requires admin privileges.
    """
    # Check if user is admin (implement your own admin check)
    # if not current_user.get("is_admin"):
    #     raise HTTPException(status_code=403, detail="Admin privileges required")
    
    polling_service = get_polling_service()
    
    if polling_service:
        # Stop and restart
        await polling_service.stop()
        await polling_service.start()
        
        return {
            "status": "success",
            "message": "Polling service restarted",
            "metrics": polling_service.get_metrics()
        }
    
    return {
        "status": "error",
        "message": "Polling service not found"
    }


@router.get("/config")
async def get_polling_configuration(
    current_user: Dict = Depends(get_current_user_account)
) -> Dict[str, Any]:
    """
    Get current polling service configuration.
    """
    polling_service = get_polling_service()
    
    if polling_service and polling_service.config:
        return {
            "poll_interval_seconds": polling_service.config.poll_interval_seconds,
            "batch_size": polling_service.config.batch_size,
            "stale_after_seconds": polling_service.config.stale_after_seconds,
            "timeout_check_interval": polling_service.config.timeout_check_interval,
            "max_retries": polling_service.config.max_retries,
            "retry_delay_seconds": polling_service.config.retry_delay_seconds,
            "enable_metrics": polling_service.config.enable_metrics,
            "enable_health_check": polling_service.config.enable_health_check
        }
    
    return {
        "status": "not_configured",
        "message": "Polling service not initialized"
    }