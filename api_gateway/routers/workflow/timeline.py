"""
Workflow Timeline Router

API endpoints for workflow timeline visualization.

Features:
- Get formatted timeline
- Timeline statistics
- CSV export
- Event filtering
"""

from typing import Dict, Any
from uuid import UUID
from fastapi import APIRouter, Depends, Path, Response
from fastapi.responses import PlainTextResponse
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import CurrentUser, get_current_user
from core_platform.db.async_session import get_async_session
from core_platform.services.workflow.common.timeline_service import TimelineService

router = APIRouter(
    prefix="/timeline",
    tags=["Workflow Timeline"],
    responses={
        401: {"description": "Unauthorized"},
        403: {"description": "Forbidden"}
    }
)


# ============================================================================
# Get Workflow Timeline
# ============================================================================
@router.get(
    "/{workflow_run_id}",
    summary="Get workflow timeline",
    description="Get formatted timeline for a workflow run",
    response_model=Dict[str, Any]
)
async def get_workflow_timeline(
    workflow_run_id: UUID = Path(..., description="Workflow run ID"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get formatted timeline for a workflow run.
    
    Perfect for timeline visualization in UI!
    
    Returns:
    - All events chronologically
    - Duration calculations
    - Actor information
    - Step summaries
    - Formatted descriptions
    
    Example Response:
    {
        "success": true,
        "data": {
            "workflow_run_id": "uuid",
            "workflow_name": "CapEx Approval",
            "run_number": "WF-2025-001234",
            "status": "completed",
            "started_at": "2025-10-20T10:00:00Z",
            "completed_at": "2025-10-20T12:30:00Z",
            "total_duration_hours": 2.5,
            "progress_percentage": 100,
            "sla_deadline": "2025-10-20T16:00:00Z",
            "sla_status": "on_track",
            "timeline": [
                {
                    "timestamp": "2025-10-20T10:00:00Z",
                    "event_type": "workflow_started",
                    "description": "Workflow started by John Doe",
                    "actor": {
                        "name": "John Doe",
                        "type": "user"
                    }
                },
                {
                    "timestamp": "2025-10-20T10:00:05Z",
                    "event_type": "step_started",
                    "description": "Step 'Budget Check' started",
                    "step": {
                        "id": "step-1",
                        "name": "Budget Check"
                    }
                },
                {
                    "timestamp": "2025-10-20T10:01:20Z",
                    "event_type": "step_completed",
                    "description": "Step 'Budget Check' completed successfully",
                    "step": {
                        "id": "step-1",
                        "name": "Budget Check"
                    },
                    "duration": {
                        "ms": 1250,
                        "seconds": 1.25,
                        "human_readable": "1.3s"
                    }
                }
            ],
            "step_summary": [
                {
                    "step_id": "step-1",
                    "step_name": "Budget Check",
                    "started_at": "2025-10-20T10:00:05Z",
                    "completed_at": "2025-10-20T10:01:20Z",
                    "status": "completed",
                    "duration_ms": 1250,
                    "duration_human": "1.3s",
                    "actor": "System"
                }
            ],
            "event_count": 15
        }
    }
    """
    try:
        service = TimelineService(session)
        timeline = await service.get_workflow_timeline(
            workflow_run_id=workflow_run_id,
            include_step_summary=True
        )
        
        # Check if timeline has error
        if not timeline.get("success", True) and "error" in timeline:
            return {
                "success": False,
                "message": timeline["error"],
                "errors": [timeline["error"]],
                "data": None
            }
        
        return {
            "success": True,
            "message": "Timeline retrieved successfully",
            "data": timeline
        }
        
    except Exception as e:
        return {
            "success": False,
            "message": f"Failed to get timeline: {str(e)}",
            "errors": [str(e)],
            "data": None
        }


# ============================================================================
# Export Timeline as CSV
# ============================================================================
@router.get(
    "/{workflow_run_id}/export/csv",
    summary="Export timeline as CSV",
    description="Export workflow timeline in CSV format",
    response_class=PlainTextResponse
)
async def export_timeline_csv(
    workflow_run_id: UUID = Path(..., description="Workflow run ID"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Response:
    """
    Export timeline as CSV.
    
    Perfect for:
    - Audit reports
    - Compliance documentation
    - Data analysis in Excel
    
    Returns CSV with columns:
    - Timestamp
    - Event Type
    - Description
    - Actor
    - Actor Type
    - Step
    - Duration (ms)
    """
    try:
        service = TimelineService(session)
        csv_data = await service.export_timeline_csv(
            workflow_run_id=workflow_run_id
        )
        
        return PlainTextResponse(
            content=csv_data,
            media_type="text/csv",
            headers={
                "Content-Disposition": f"attachment; filename=timeline-{workflow_run_id}.csv"
            }
        )
        
    except Exception as e:
        return PlainTextResponse(
            content=f"Error exporting timeline: {str(e)}",
            status_code=500
        )


# ============================================================================
# Get Timeline Statistics
# ============================================================================
@router.get(
    "/{workflow_run_id}/statistics",
    summary="Get timeline statistics",
    description="Get statistics about a workflow timeline",
    response_model=Dict[str, Any]
)
async def get_timeline_statistics(
    workflow_run_id: UUID = Path(..., description="Workflow run ID"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get statistics about a workflow timeline.
    
    Useful for summary cards and quick insights!
    
    Example Response:
    {
        "success": true,
        "data": {
            "total_events": 15,
            "total_steps": 5,
            "completed_steps": 4,
            "failed_steps": 1,
            "skipped_steps": 0,
            "total_approvals": 2,
            "approved": 2,
            "rejected": 0,
            "unique_actors": 3,
            "event_breakdown": {
                "workflow_started": 1,
                "step_started": 5,
                "step_completed": 4,
                "step_failed": 1,
                "approval_requested": 2,
                "approval_approved": 2
            }
        }
    }
    """
    try:
        service = TimelineService(session)
        stats = await service.get_timeline_statistics(
            workflow_run_id=workflow_run_id
        )
        
        return {
            "success": True,
            "message": "Timeline statistics retrieved",
            "data": stats
        }
        
    except Exception as e:
        return {
            "success": False,
            "message": f"Failed to get timeline statistics: {str(e)}",
            "errors": [str(e)],
            "data": None
        }

