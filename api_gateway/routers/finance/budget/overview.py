"""
Budget Overview Router

Handles budget overview and summary endpoints.
"""

from typing import Optional, Dict, Any
from uuid import UUID
from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import get_current_user, CurrentUser
from api_gateway.dependencies.database import get_async_session
from core_platform.services.finance.budget.budget_service import BudgetService
from api_gateway.utils.response_handler import ServiceHandler

router = APIRouter()


@router.get("/overview", summary="Get budget overview")
async def get_budget_overview(
    fiscal_year: Optional[str] = Query(None, description="Fiscal year (e.g., 2024-2025)"),
    department: Optional[str] = Query(None, description="Filter by department"),
    budget_type: Optional[str] = Query(None, description="capex | opex | all"),
    workspace_id: Optional[UUID] = Query(None, description="Workspace context"),
    project_id: Optional[UUID] = Query(None, description="Project-specific budget"),
    cost_center: Optional[str] = Query(None, description="Cost center code"),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get comprehensive budget overview with breakdown by status and categories.
    
    Returns:
        Budget overview including total, allocated, available budgets,
        breakdown by status, and department allocations.
    """
    handler = ServiceHandler()
    
    # Initialize budget service
    budget_service = BudgetService(session)
    
    # Get budget overview
    result = await budget_service.get_budget_overview(
        account_id=current_user.account_id,
        workspace_id=workspace_id or current_user.workspace_id,
        fiscal_year=fiscal_year,
        department=department,
        budget_type=budget_type,
        project_id=project_id,
        cost_center=cost_center,
        user_id=current_user.id
    )
    
    return handler.handle_service_result(result)