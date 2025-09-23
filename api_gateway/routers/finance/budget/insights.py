"""
Budget Insights Router

Provides budget insights and analytics endpoints.
"""

from typing import Optional, Dict, Any
from uuid import UUID
import logging
from fastapi import APIRouter, Depends, Query, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import get_current_user, CurrentUser
from api_gateway.middleware.authorization import PermissionChecker
from core_platform.db.async_session import get_async_session
from core_platform.services.finance.budget.budget_service import BudgetService
from core_platform.services.finance.budget.budget_insights_service import BudgetInsightsService
from core_platform.services.finance.budget.fiscal_year_service import FiscalYearService
from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.mappers.finance.budget_mapper import BudgetMapper

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/insights/summary", summary="Get budget summary insights")
async def get_budget_summary_insights(
    fiscal_year: Optional[str] = Query(None, description="Fiscal year (e.g., 2024-2025)", pattern="^\d{4}-\d{4}$"),
    workspace_id: Optional[UUID] = Query(None, description="Workspace ID"),
    _: bool = Depends(PermissionChecker("capex.budget.read")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get budget summary insights.

    Returns metrics including:
    - Total budget and utilization
    - Department distribution
    - Simple alerts and recommendations
    """
    try:
        logger.info(f"User {current_user.email} requesting budget insights for FY {fiscal_year}")
        handler = ServiceHandler(session, current_user)

        # Get fiscal year
        fiscal_service = FiscalYearService(session)
        insights_service = BudgetInsightsService(session)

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

        # Get budget summary from service
        result = await insights_service.get_budget_summary(
            account_id=current_user.account_id,
            workspace_id=workspace_id or current_user.workspace_id,
            fiscal_year=fiscal_year_int
        )

        if not result.success:
            return handler.handle_service_result(result)

        # Add fiscal year to the insights data
        insights_data = {
            "fiscal_year": fiscal_year or fiscal_year_str,
            "summary": result.data,
            "metrics": result.data.get("metrics", {}),
            "status": result.data.get("status", {}),
            "recommendations": result.data.get("recommendations", [])
        }

        # Format with display values using BudgetMapper
        formatted_insights = BudgetMapper.to_insights_response(insights_data, currency="INR")

        return handler.success_response(data=formatted_insights)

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
    _: bool = Depends(PermissionChecker("capex.budget.read")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get department-wise budget insights.

    Returns departments ranked by utilization and spending.
    """
    handler = ServiceHandler(session, current_user)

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
    _: bool = Depends(PermissionChecker("capex.budget.read")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get month-over-month budget trends.
    """
    handler = ServiceHandler(session, current_user)
    insights_service = BudgetInsightsService(session)

    # Get trends from service
    result = await insights_service.get_budget_trends(
        account_id=current_user.account_id,
        workspace_id=workspace_id or current_user.workspace_id,
        months=months
    )

    if not result.success:
        return handler.handle_service_result(result)

    return handler.success_response(data=result.data)


@router.get("/insights/alerts", summary="Get budget alerts")
async def get_budget_alerts(
    workspace_id: Optional[UUID] = Query(None, description="Workspace ID"),
    _: bool = Depends(PermissionChecker("capex.budget.read")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get rule-based budget alerts.
    """
    handler = ServiceHandler(session, current_user)
    insights_service = BudgetInsightsService(session)

    # Get alerts from service
    result = await insights_service.get_budget_alerts(
        account_id=current_user.account_id,
        workspace_id=workspace_id or current_user.workspace_id
    )

    if not result.success:
        return handler.handle_service_result(result)

    from datetime import datetime

    return handler.success_response(data={
        "alerts": result.data,
        "total_alerts": len(result.data),
        "timestamp": datetime.utcnow().isoformat()
    })