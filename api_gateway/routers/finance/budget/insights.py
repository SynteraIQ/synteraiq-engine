"""
Simple Budget Insights Router

Provides straightforward budget insights without complex dependencies.
"""

from typing import Optional, Dict, Any, List
from uuid import UUID
import logging
from fastapi import APIRouter, Depends, Query, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_
from sqlalchemy.exc import SQLAlchemyError
from datetime import datetime, timedelta

from api_gateway.dependencies.auth import get_current_user, CurrentUser
from core_platform.db.async_session import get_async_session
from core_platform.services.finance.budget.budget_service import BudgetService
from core_platform.entities.finance.budget_allocation import BudgetAllocation
from core_platform.entities.finance.capex.capex_proposal import CapExProposal
from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.mappers.finance.budget_mapper import BudgetMapper

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/insights/summary", summary="Get budget summary insights")
async def get_budget_summary_insights(
    fiscal_year: Optional[str] = Query(None, description="Fiscal year (e.g., 2024-2025)", pattern="^\d{4}-\d{4}$"),
    workspace_id: Optional[UUID] = Query(None, description="Workspace ID"),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get simple budget summary insights.

    Returns basic metrics without complex calculations:
    - Total budget and utilization
    - Department distribution
    - Simple alerts
    """
    try:
        logger.info(f"User {current_user.email} requesting budget insights for FY {fiscal_year}")
        handler = ServiceHandler(session, current_user)

        # Get fiscal year
        from core_platform.services.finance.budget.fiscal_year_service import FiscalYearService
        fiscal_service = FiscalYearService(session)

        # Convert fiscal_year string to integer
        fiscal_year_int = None
        if fiscal_year:
            try:
                fiscal_year_int = int(fiscal_year.split('-')[0])
            except (ValueError, IndexError):
                return handler.error_response(
                    message="Invalid fiscal year format",
                    status_code=400
                )
        else:
            # Get current fiscal year as integer
            fiscal_year_str = await fiscal_service.get_current_fiscal_year(current_user.account_id)
            fiscal_year_int = int(fiscal_year_str.split('-')[0]) if fiscal_year_str else None
            logger.debug(f"Using current fiscal year: {fiscal_year_int}")

        # Get budget allocations summary
        allocation_query = select(
            func.sum(BudgetAllocation.total_budget).label('total_budget'),
            func.sum(BudgetAllocation.allocated_amount).label('allocated'),
            func.sum(BudgetAllocation.committed_amount).label('committed'),
            func.sum(BudgetAllocation.spent_amount).label('spent')
        ).where(
            BudgetAllocation.account_id == current_user.account_id,
            BudgetAllocation.workspace_id == (workspace_id or current_user.workspace_id),
            BudgetAllocation.fiscal_year == fiscal_year_int,
            BudgetAllocation.is_active == True
        )

        result = await session.execute(allocation_query)
        summary = result.one()

        total_budget = float(summary.total_budget or 0)
        allocated = float(summary.allocated or 0)
        committed = float(summary.committed or 0)
        spent = float(summary.spent or 0)
        available = total_budget - committed

        # Calculate utilization
        utilization_rate = (committed / total_budget * 100) if total_budget > 0 else 0
        spend_rate = (spent / total_budget * 100) if total_budget > 0 else 0

        # Simple status determination
        if utilization_rate > 90:
            status = "critical"
            status_message = "Budget nearly exhausted"
        elif utilization_rate > 75:
            status = "warning"
            status_message = "High budget utilization"
        elif utilization_rate > 50:
            status = "normal"
            status_message = "Budget on track"
        else:
            status = "good"
            status_message = "Budget healthy"

        # Simple recommendations
        recommendations = []
        if utilization_rate > 80:
            recommendations.append("Review and prioritize pending proposals")
        if spend_rate < 30 and utilization_rate > 60:
            recommendations.append("Monitor committed vs actual spending gap")
        if available < total_budget * 0.1:
            recommendations.append("Limited budget remaining - careful allocation needed")

        insights = {
            "fiscal_year": fiscal_year,
            "summary": {
                "total_budget": total_budget,
                "allocated": allocated,
                "committed": committed,
                "spent": spent,
                "available": available
            },
            "metrics": {
                "utilization_rate": round(utilization_rate, 2),
                "spend_rate": round(spend_rate, 2),
                "commitment_coverage": round((committed / allocated * 100), 2) if allocated > 0 else 0
            },
            "status": {
                "level": status,
                "message": status_message
            },
            "recommendations": recommendations[:3]  # Top 3 recommendations
        }

        # Format with display values using BudgetMapper
        formatted_insights = BudgetMapper.to_insights_response(insights, currency="INR")

        return handler.success_response(data=formatted_insights)

    except SQLAlchemyError as e:
        logger.error(f"Database error in get_budget_summary_insights: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Database error while retrieving budget insights",
                "code": "DB_ERROR"
            }
        )
    except Exception as e:
        logger.error(f"Unexpected error in get_budget_summary_insights: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to retrieve budget insights",
                "code": "INTERNAL_ERROR"
            }
        )


@router.get("/insights/departments", summary="Get department budget insights")
async def get_department_insights(
    fiscal_year: Optional[str] = Query(None, description="Fiscal year"),
    limit: int = Query(10, description="Number of departments to return"),
    workspace_id: Optional[UUID] = Query(None, description="Workspace ID"),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get department-wise budget insights.

    Returns departments ranked by utilization and spending.
    """
    handler = ServiceHandler(session, current_user)

    from core_platform.services.finance.budget.fiscal_year_service import FiscalYearService
    fiscal_service = FiscalYearService(session)

    if not fiscal_year:
        fiscal_year = await fiscal_service.get_current_fiscal_year(current_user.account_id)

    # Get department allocations using service
    budget_service = BudgetService(session)

    result = await budget_service.get_department_allocations(
        account_id=current_user.account_id,
        workspace_id=workspace_id or current_user.workspace_id,
        fiscal_year=fiscal_year
    )

    if not result.success:
        return handler.handle_service_result(result)

    departments = result.data.get("departments", [])

    # Sort by utilization
    departments.sort(key=lambda x: x['utilization'], reverse=True)

    # Add simple insights per department
    for dept in departments[:limit]:
        if dept['utilization'] > 90:
            dept['status'] = 'critical'
        elif dept['utilization'] > 75:
            dept['status'] = 'warning'
        else:
            dept['status'] = 'normal'

        dept['efficiency_score'] = min(100, dept['utilization'] * 1.2) if dept['utilization'] < 80 else 100 - (dept['utilization'] - 80)

    insights = {
        "fiscal_year": fiscal_year,
        "departments": departments[:limit],
        "summary": {
            "total_departments": len(departments),
            "high_utilization": len([d for d in departments if d['utilization'] > 75]),
            "low_utilization": len([d for d in departments if d['utilization'] < 25])
        }
    }

    return handler.success_response(data=insights)


@router.get("/insights/trends", summary="Get simple budget trends")
async def get_budget_trends(
    months: int = Query(6, description="Number of months to analyze"),
    workspace_id: Optional[UUID] = Query(None, description="Workspace ID"),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get simple month-over-month budget trends.
    """
    handler = ServiceHandler(session, current_user)

    end_date = datetime.utcnow()
    start_date = end_date - timedelta(days=months * 30)

    # Get monthly spending
    query = select(
        func.date_trunc('month', CapExProposal.created_at).label('month'),
        func.sum(CapExProposal.amount).label('amount'),
        func.count(CapExProposal.id).label('count')
    ).where(
        CapExProposal.account_id == current_user.account_id,
        CapExProposal.workspace_id == (workspace_id or current_user.workspace_id),
        CapExProposal.status == 'approved',
        CapExProposal.created_at >= start_date,
        CapExProposal.created_at <= end_date
    ).group_by(
        func.date_trunc('month', CapExProposal.created_at)
    ).order_by('month')

    result = await session.execute(query)
    monthly_data = result.all()

    trends = []
    for i, row in enumerate(monthly_data):
        month_data = {
            "month": row.month.strftime("%Y-%m"),
            "amount": float(row.amount or 0),
            "proposal_count": row.count
        }

        # Calculate simple change
        if i > 0:
            prev_amount = trends[i-1]['amount']
            if prev_amount > 0:
                month_data['change_percentage'] = round(
                    ((month_data['amount'] - prev_amount) / prev_amount) * 100, 2
                )
            else:
                month_data['change_percentage'] = 0
        else:
            month_data['change_percentage'] = 0

        trends.append(month_data)

    # Simple trend analysis
    if len(trends) >= 2:
        recent_trend = trends[-1]['change_percentage']
        if recent_trend > 20:
            trend_status = "increasing_rapidly"
        elif recent_trend > 5:
            trend_status = "increasing"
        elif recent_trend > -5:
            trend_status = "stable"
        else:
            trend_status = "decreasing"
    else:
        trend_status = "insufficient_data"

    insights = {
        "period": f"Last {months} months",
        "trends": trends,
        "summary": {
            "total_spending": sum(t['amount'] for t in trends),
            "average_monthly": sum(t['amount'] for t in trends) / len(trends) if trends else 0,
            "trend_direction": trend_status
        }
    }

    return handler.success_response(data=insights)


@router.get("/insights/alerts", summary="Get budget alerts")
async def get_budget_alerts(
    workspace_id: Optional[UUID] = Query(None, description="Workspace ID"),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get simple rule-based budget alerts.
    """
    handler = ServiceHandler(session, current_user)
    alerts = []

    # Check overall utilization
    allocation_query = select(
        func.sum(BudgetAllocation.total_budget).label('total'),
        func.sum(BudgetAllocation.committed_amount).label('committed')
    ).where(
        BudgetAllocation.account_id == current_user.account_id,
        BudgetAllocation.workspace_id == (workspace_id or current_user.workspace_id),
        BudgetAllocation.is_active == True
    )

    result = await session.execute(allocation_query)
    budget_data = result.one()

    if budget_data.total and budget_data.committed:
        utilization = (float(budget_data.committed) / float(budget_data.total)) * 100

        if utilization > 90:
            alerts.append({
                "type": "budget_critical",
                "severity": "high",
                "message": f"Budget utilization at {utilization:.1f}% - immediate action required"
            })
        elif utilization > 75:
            alerts.append({
                "type": "budget_warning",
                "severity": "medium",
                "message": f"Budget utilization at {utilization:.1f}% - monitor closely"
            })

    # Check for departments with high utilization
    dept_query = select(
        BudgetAllocation.department_id,
        BudgetAllocation.total_budget,
        BudgetAllocation.committed_amount
    ).where(
        BudgetAllocation.account_id == current_user.account_id,
        BudgetAllocation.workspace_id == (workspace_id or current_user.workspace_id),
        BudgetAllocation.is_active == True,
        BudgetAllocation.department_id.isnot(None)
    )

    dept_result = await session.execute(dept_query)

    for dept in dept_result.all():
        if dept.total_budget and dept.committed_amount:
            dept_util = (float(dept.committed_amount) / float(dept.total_budget)) * 100
            if dept_util > 95:
                alerts.append({
                    "type": "department_budget_critical",
                    "severity": "high",
                    "message": f"Department budget nearly exhausted",
                    "department_id": str(dept.department_id)
                })

    # Check for rapid spending increase
    current_month_query = select(
        func.sum(CapExProposal.amount)
    ).where(
        CapExProposal.account_id == current_user.account_id,
        CapExProposal.workspace_id == (workspace_id or current_user.workspace_id),
        CapExProposal.status == 'approved',
        CapExProposal.created_at >= datetime.utcnow() - timedelta(days=30)
    )

    prev_month_query = select(
        func.sum(CapExProposal.amount)
    ).where(
        CapExProposal.account_id == current_user.account_id,
        CapExProposal.workspace_id == (workspace_id or current_user.workspace_id),
        CapExProposal.status == 'approved',
        CapExProposal.created_at >= datetime.utcnow() - timedelta(days=60),
        CapExProposal.created_at < datetime.utcnow() - timedelta(days=30)
    )

    current_result = await session.execute(current_month_query)
    prev_result = await session.execute(prev_month_query)

    current_spending = float(current_result.scalar() or 0)
    prev_spending = float(prev_result.scalar() or 0)

    if prev_spending > 0:
        increase = ((current_spending - prev_spending) / prev_spending) * 100
        if increase > 50:
            alerts.append({
                "type": "spending_spike",
                "severity": "medium",
                "message": f"Spending increased {increase:.1f}% this month"
            })

    return handler.success_response(data={
        "alerts": alerts[:10],  # Limit to 10 most important alerts
        "total_alerts": len(alerts),
        "timestamp": datetime.utcnow().isoformat()
    })
