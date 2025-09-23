"""
Budget Trends Router

Handles budget trends and analytics endpoints.
"""

from typing import Optional, Dict, Any
from datetime import date
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import get_current_user, CurrentUser
from api_gateway.middleware.authorization import PermissionChecker
from core_platform.db.async_session import get_async_session
from core_platform.services.finance.budget.budget_service import BudgetService
from api_gateway.dependencies.service_handler import ServiceHandler

router = APIRouter()


@router.get("/trends", summary="Get budget trends")
async def get_budget_trends(
    period: Optional[str] = Query("monthly", description="monthly | quarterly | yearly"),
    start_date: Optional[date] = Query(None, description="Start date for trends"),
    end_date: Optional[date] = Query(None, description="End date for trends"),
    department: Optional[str] = Query(None, description="Filter by department"),
    budget_type: Optional[str] = Query(None, description="capex | opex | all"),
    _: bool = Depends(PermissionChecker("capex.budget.read")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get budget trends and historical data for analysis.
    
    Returns:
        Budget trends data including utilization over time,
        spending patterns, and forecasts.
    """
    handler = ServiceHandler(session, current_user)
    
    # Initialize budget service
    budget_service = BudgetService(session)
    
    # Get budget trends
    result = await budget_service.get_budget_trends(
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        period=period,
        start_date=start_date,
        end_date=end_date,
        department=department,
        budget_type=budget_type,
        user_id=current_user.id
    )
    
    return handler.handle_service_result(result)


@router.get("/forecast", summary="Get budget forecast")
async def get_budget_forecast(
    months_ahead: int = Query(3, description="Number of months to forecast"),
    department: Optional[str] = Query(None, description="Filter by department"),
    budget_type: Optional[str] = Query(None, description="capex | opex | all"),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get budget forecast based on current spending patterns.
    
    Returns:
        Predicted budget utilization and recommendations.
    """
    handler = ServiceHandler(session, current_user)
    
    # Initialize budget service
    budget_service = BudgetService(session)
    
    # Get budget forecast
    result = await budget_service.get_budget_forecast(
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        months_ahead=months_ahead,
        department=department,
        budget_type=budget_type,
        user_id=current_user.id
    )
    
    return handler.handle_service_result(result)