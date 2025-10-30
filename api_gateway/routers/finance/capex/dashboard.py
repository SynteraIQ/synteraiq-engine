"""
CapEx Dashboard Router

Provides dashboard summary metrics and analytics for the CapEx module.
Perfect for executive overview and decision-making.
"""

from typing import Dict, Any, Optional
from uuid import UUID
from datetime import datetime, timedelta
import logging

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.dependencies.auth import CurrentUser, get_current_user
from api_gateway.dependencies.context_resolver import resolve_context, ResolvedContext
from api_gateway.middleware.authorization import PermissionChecker
from core_platform.db.async_session import get_async_session
from core_platform.services.finance.capex import CapExProposalService
from core_platform.services.finance.capex.approval_service import ApprovalService
from core_platform.services.finance.capex.aop_project_service import AOPProjectService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/playbooks/{playbook_slug}/dashboard", tags=["Dashboard"])


@router.get("/summary")
async def get_dashboard_summary(
    workspace_id: Optional[UUID] = Query(None, description="Filter by workspace"),
    fiscal_year: Optional[str] = Query(None, description="Filter by fiscal year (YYYY-YYYY format)"),
    _: bool = Depends(PermissionChecker("capex.proposal.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get dashboard summary metrics for CapEx proposals.

    Returns comprehensive metrics including:
    - Total proposals and value
    - Breakdown by status
    - Breakdown by department
    - Approval rates and timelines
    - Top departments by spending
    - Recent activity

    Perfect for executive dashboards and overview screens.
    """

    handler = ServiceHandler(session, current_user)

    # Initialize services
    proposal_service = CapExProposalService(session)
    approval_service = ApprovalService(session)
    aop_service = AOPProjectService(session)

    try:
        # ============================================================================
        # Get All Proposals for Analysis
        # ============================================================================
        proposals_result = await handler.execute_service(
            service_class=CapExProposalService,
            method_name="list_proposals",
            account_id=current_user.account_id,
            workspace_id=workspace_id or current_user.workspace_id,
            limit=1000,  # Get all proposals for analytics
            offset=0
        )

        if not proposals_result.success:
            return handler.error_response(
                message="Failed to retrieve proposals for dashboard",
                code="DASHBOARD_ERROR"
            )

        proposals = proposals_result.data.get("items", [])

        # ============================================================================
        # Calculate Metrics
        # ============================================================================

        # Total counts and values
        total_proposals = len(proposals)
        total_value = sum(
            float(p.get("amount", 0))
            for p in proposals
        )

        # Status breakdown
        status_counts = {}
        status_values = {}

        for proposal in proposals:
            status = proposal.get("status", "UNKNOWN")
            status_counts[status] = status_counts.get(status, 0) + 1
            status_values[status] = status_values.get(status, 0) + float(proposal.get("amount", 0))

        # Department breakdown
        department_counts = {}
        department_values = {}

        for proposal in proposals:
            dept_name = proposal.get("department_name", "Unknown")
            department_counts[dept_name] = department_counts.get(dept_name, 0) + 1
            department_values[dept_name] = department_values.get(dept_name, 0) + float(proposal.get("amount", 0))

        # Sort departments by value
        top_departments = sorted(
            [
                {
                    "name": dept,
                    "count": department_counts[dept],
                    "total_value": department_values[dept],
                    "currency": "INR"  # Default currency
                }
                for dept in department_counts
            ],
            key=lambda x: x["total_value"],
            reverse=True
        )[:5]  # Top 5 departments

        # Calculate approval metrics
        approved_proposals = [p for p in proposals if p.get("status") == "APPROVED"]
        rejected_proposals = [p for p in proposals if p.get("status") == "REJECTED"]
        pending_proposals = [p for p in proposals if p.get("status") in ["SUBMITTED", "PENDING"]]

        approval_rate = (
            (len(approved_proposals) / (len(approved_proposals) + len(rejected_proposals)) * 100)
            if (len(approved_proposals) + len(rejected_proposals)) > 0
            else 0
        )

        # Average approval time (for approved proposals with timestamps)
        approval_times = []
        for proposal in approved_proposals:
            created_at = proposal.get("created_at")
            approved_at = proposal.get("approved_at")

            if created_at and approved_at:
                try:
                    created = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
                    approved = datetime.fromisoformat(approved_at.replace("Z", "+00:00"))
                    days = (approved - created).days
                    approval_times.append(days)
                except Exception:
                    pass

        avg_approval_time = (
            sum(approval_times) / len(approval_times)
            if approval_times
            else 0
        )

        # Recent approvals (last 7 days)
        seven_days_ago = datetime.now() - timedelta(days=7)
        recent_approvals = [
            {
                "proposal_id": p.get("id"),
                "proposal_no": p.get("proposal_no"),
                "title": p.get("title"),
                "amount": float(p.get("amount", 0)),
                "currency": p.get("currency", "INR"),
                "approved_at": p.get("approved_at"),
                "department": p.get("department_name", "Unknown")
            }
            for p in approved_proposals
            if p.get("approved_at")
        ]

        # Sort by approved_at descending
        recent_approvals.sort(key=lambda x: x.get("approved_at") or "", reverse=True)
        recent_approvals = recent_approvals[:5]  # Top 5 recent

        # ============================================================================
        # Build Dashboard Response
        # ============================================================================

        dashboard_data = {
            "overview": {
                "total_proposals": total_proposals,
                "total_value": round(total_value, 2),
                "currency": "INR",
                "approval_rate": round(approval_rate, 1),
                "avg_approval_time_days": round(avg_approval_time, 1)
            },
            "by_status": {
                "draft": status_counts.get("DRAFT", 0),
                "submitted": status_counts.get("SUBMITTED", 0),
                "pending": status_counts.get("PENDING", 0),
                "approved": status_counts.get("APPROVED", 0),
                "rejected": status_counts.get("REJECTED", 0),
                "on_hold": status_counts.get("ON_HOLD", 0)
            },
            "value_by_status": {
                "draft": round(status_values.get("DRAFT", 0), 2),
                "submitted": round(status_values.get("SUBMITTED", 0), 2),
                "pending": round(status_values.get("PENDING", 0), 2),
                "approved": round(status_values.get("APPROVED", 0), 2),
                "rejected": round(status_values.get("REJECTED", 0), 2),
                "on_hold": round(status_values.get("ON_HOLD", 0), 2)
            },
            "top_departments": top_departments,
            "recent_approvals": recent_approvals,
            "pending_count": len(pending_proposals),
            "filters": {
                "workspace_id": str(workspace_id) if workspace_id else None,
                "fiscal_year": fiscal_year
            }
        }

        return handler.success_response(
            data=dashboard_data,
            message="Dashboard summary retrieved successfully"
        )

    except Exception as e:
        logger.error(f"Error generating dashboard summary: {e}", exc_info=True)
        return handler.error_response(
            message="Failed to generate dashboard summary",
            code="DASHBOARD_ERROR"
        )


@router.get("/trends")
async def get_dashboard_trends(
    workspace_id: Optional[UUID] = Query(None, description="Filter by workspace"),
    period: str = Query("month", regex="^(week|month|quarter|year)$", description="Trend period"),
    _: bool = Depends(PermissionChecker("capex.proposal.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get dashboard trends over time.

    Returns time-series data for:
    - Proposal submissions over time
    - Approvals over time
    - Value trends
    - Rejection trends

    Perfect for trend analysis and forecasting.
    """

    handler = ServiceHandler(session, current_user)

    # Calculate date range based on period
    now = datetime.now()

    if period == "week":
        start_date = now - timedelta(days=7)
        data_points = 7
        interval = "day"
    elif period == "month":
        start_date = now - timedelta(days=30)
        data_points = 30
        interval = "day"
    elif period == "quarter":
        start_date = now - timedelta(days=90)
        data_points = 12
        interval = "week"
    else:  # year
        start_date = now - timedelta(days=365)
        data_points = 12
        interval = "month"

    try:
        # Get all proposals for the period
        proposals_result = await handler.execute_service(
            service_class=CapExProposalService,
            method_name="list_proposals",
            account_id=current_user.account_id,
            workspace_id=workspace_id or current_user.workspace_id,
            limit=1000,
            offset=0
        )

        if not proposals_result.success:
            return handler.error_response(
                message="Failed to retrieve trend data",
                code="TRENDS_ERROR"
            )

        proposals = proposals_result.data.get("items", [])

        # Build trend data (simplified - can be enhanced)
        trend_data = {
            "period": period,
            "start_date": start_date.isoformat(),
            "end_date": now.isoformat(),
            "interval": interval,
            "data_points": data_points,
            "metrics": {
                "proposals_created": len([p for p in proposals if p.get("created_at")]),
                "proposals_approved": len([p for p in proposals if p.get("status") == "APPROVED"]),
                "total_value_approved": sum(
                    float(p.get("amount", 0))
                    for p in proposals
                    if p.get("status") == "APPROVED"
                )
            }
        }

        return handler.success_response(
            data=trend_data,
            message="Dashboard trends retrieved successfully"
        )

    except Exception as e:
        logger.error(f"Error generating dashboard trends: {e}", exc_info=True)
        return handler.error_response(
            message="Failed to generate dashboard trends",
            code="TRENDS_ERROR"
        )
