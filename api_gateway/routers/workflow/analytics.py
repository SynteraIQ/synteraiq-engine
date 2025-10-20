"""
Workflow Analytics Router

API endpoints for workflow analytics and insights.

Features:
- Overview metrics
- Performance analytics
- SLA compliance tracking
- Step performance
- Bottleneck identification
"""

from typing import Dict, Any
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import CurrentUser, get_current_user
from core_platform.db.async_session import get_async_session
from core_platform.services.workflow.analytics.workflow_analytics_service import WorkflowAnalyticsService

router = APIRouter(
    prefix="/analytics",
    tags=["Workflow Analytics"],
    responses={
        401: {"description": "Unauthorized"},
        403: {"description": "Forbidden"}
    }
)


# ============================================================================
# Overview Metrics
# ============================================================================
@router.get(
    "/overview",
    summary="Get overview metrics",
    description="Get high-level workflow metrics for dashboards",
    response_model=Dict[str, Any]
)
async def get_overview_metrics(
    days: int = Query(30, ge=1, le=365, description="Number of days to analyze"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get high-level overview metrics.
    
    Perfect for dashboard summary cards!
    
    Returns:
    - Total workflows in period
    - Active workflows
    - Completed/failed counts
    - Success rate
    - Average completion time
    
    Example Response:
    {
        "success": true,
        "data": {
            "period_days": 30,
            "total_workflows": 150,
            "active_workflows": 12,
            "completed_total": 125,
            "completed_today": 45,
            "failed_total": 5,
            "failed_today": 2,
            "success_rate": 96.2,
            "avg_completion_time_hours": 2.3,
            "total_runtime_hours": 287.5
        }
    }
    """
    try:
        if not current_user.workspace_id:
            return {
                "success": False,
                "message": "User must belong to a workspace",
                "errors": ["Missing workspace_id"],
                "data": None
            }
        
        service = WorkflowAnalyticsService(session)
        metrics = await service.get_overview_metrics(
            workspace_id=current_user.workspace_id,
            days=days
        )
        
        return {
            "success": True,
            "message": "Overview metrics retrieved",
            "data": metrics
        }
        
    except Exception as e:
        return {
            "success": False,
            "message": f"Failed to get overview metrics: {str(e)}",
            "errors": [str(e)],
            "data": None
        }


# ============================================================================
# Performance by Domain
# ============================================================================
@router.get(
    "/performance/by-domain",
    summary="Get performance by domain",
    description="Get workflow performance metrics grouped by business domain",
    response_model=Dict[str, Any]
)
async def get_performance_by_domain(
    days: int = Query(30, ge=1, le=365, description="Number of days to analyze"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get performance metrics grouped by domain.
    
    Compare how different business domains are performing!
    
    Example Response:
    {
        "success": true,
        "data": {
            "period_days": 30,
            "domains": {
                "finance": {
                    "total": 80,
                    "completed": 75,
                    "failed": 5,
                    "success_rate": 93.8,
                    "avg_duration_hours": 1.8
                },
                "hr": {
                    "total": 45,
                    "completed": 44,
                    "failed": 1,
                    "success_rate": 97.8,
                    "avg_duration_hours": 3.2
                }
            }
        }
    }
    """
    try:
        if not current_user.workspace_id:
            return {
                "success": False,
                "message": "User must belong to a workspace",
                "errors": ["Missing workspace_id"],
                "data": None
            }
        
        service = WorkflowAnalyticsService(session)
        metrics = await service.get_performance_by_domain(
            workspace_id=current_user.workspace_id,
            days=days
        )
        
        return {
            "success": True,
            "message": "Performance metrics by domain retrieved",
            "data": metrics
        }
        
    except Exception as e:
        return {
            "success": False,
            "message": f"Failed to get performance metrics: {str(e)}",
            "errors": [str(e)],
            "data": None
        }


# ============================================================================
# SLA Metrics
# ============================================================================
@router.get(
    "/sla",
    summary="Get SLA metrics",
    description="Get SLA compliance and tracking metrics",
    response_model=Dict[str, Any]
)
async def get_sla_metrics(
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get SLA compliance metrics.
    
    Monitor how well workflows are meeting their SLA deadlines!
    
    Example Response:
    {
        "success": true,
        "data": {
            "total_with_sla": 120,
            "on_track": 115,
            "at_risk": 3,
            "breached": 2,
            "compliance_rate": 95.8,
            "avg_sla_margin_hours": 6.2
        }
    }
    """
    try:
        if not current_user.workspace_id:
            return {
                "success": False,
                "message": "User must belong to a workspace",
                "errors": ["Missing workspace_id"],
                "data": None
            }
        
        service = WorkflowAnalyticsService(session)
        metrics = await service.get_sla_metrics(
            workspace_id=current_user.workspace_id
        )
        
        return {
            "success": True,
            "message": "SLA metrics retrieved",
            "data": metrics
        }
        
    except Exception as e:
        return {
            "success": False,
            "message": f"Failed to get SLA metrics: {str(e)}",
            "errors": [str(e)],
            "data": None
        }


# ============================================================================
# Step Performance
# ============================================================================
@router.get(
    "/performance/steps",
    summary="Get step performance",
    description="Get performance metrics for individual workflow steps",
    response_model=Dict[str, Any]
)
async def get_step_performance(
    days: int = Query(30, ge=1, le=365, description="Number of days to analyze"),
    limit: int = Query(20, ge=1, le=100, description="Max steps to return"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get performance metrics for workflow steps.
    
    See which steps are performing well and which need improvement!
    
    Example Response:
    {
        "success": true,
        "data": {
            "steps": [
                {
                    "step_name": "Budget Check",
                    "executions": 150,
                    "completed": 149,
                    "failed": 1,
                    "success_rate": 99.3,
                    "failure_rate": 0.7,
                    "avg_duration_ms": 1250
                },
                {
                    "step_name": "Manager Approval",
                    "executions": 145,
                    "completed": 140,
                    "failed": 5,
                    "success_rate": 96.6,
                    "failure_rate": 3.4,
                    "avg_duration_ms": 43200000
                }
            ]
        }
    }
    """
    try:
        if not current_user.workspace_id:
            return {
                "success": False,
                "message": "User must belong to a workspace",
                "errors": ["Missing workspace_id"],
                "data": None
            }
        
        service = WorkflowAnalyticsService(session)
        steps = await service.get_step_performance(
            workspace_id=current_user.workspace_id,
            days=days,
            limit=limit
        )
        
        return {
            "success": True,
            "message": f"Retrieved {len(steps)} step performance metrics",
            "data": {
                "steps": steps,
                "total": len(steps)
            }
        }
        
    except Exception as e:
        return {
            "success": False,
            "message": f"Failed to get step performance: {str(e)}",
            "errors": [str(e)],
            "data": None
        }


# ============================================================================
# Bottleneck Identification
# ============================================================================
@router.get(
    "/bottlenecks",
    summary="Identify bottlenecks",
    description="Identify workflow bottlenecks and inefficiencies",
    response_model=Dict[str, Any]
)
async def identify_bottlenecks(
    days: int = Query(30, ge=1, le=365, description="Number of days to analyze"),
    limit: int = Query(10, ge=1, le=50, description="Max bottlenecks to return"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Identify workflow bottlenecks.
    
    Find steps that are:
    - Taking too long (> 6 hours average)
    - Failing frequently (> 5% failure rate)
    - Causing workflow delays
    
    Example Response:
    {
        "success": true,
        "data": {
            "bottlenecks": [
                {
                    "step_name": "Manager Approval",
                    "issue": "long_duration",
                    "avg_duration_hours": 12.3,
                    "severity": "high",
                    "recommendation": "Consider parallelization or automation"
                },
                {
                    "step_name": "External API Call",
                    "issue": "high_failure_rate",
                    "failure_rate": 8.5,
                    "severity": "medium",
                    "recommendation": "Review error logs and improve error handling"
                }
            ],
            "total": 2
        }
    }
    """
    try:
        if not current_user.workspace_id:
            return {
                "success": False,
                "message": "User must belong to a workspace",
                "errors": ["Missing workspace_id"],
                "data": None
            }
        
        service = WorkflowAnalyticsService(session)
        bottlenecks = await service.identify_bottlenecks(
            workspace_id=current_user.workspace_id,
            days=days,
            limit=limit
        )
        
        return {
            "success": True,
            "message": f"Identified {len(bottlenecks)} bottlenecks",
            "data": {
                "bottlenecks": bottlenecks,
                "total": len(bottlenecks)
            }
        }
        
    except Exception as e:
        return {
            "success": False,
            "message": f"Failed to identify bottlenecks: {str(e)}",
            "errors": [str(e)],
            "data": None
        }

