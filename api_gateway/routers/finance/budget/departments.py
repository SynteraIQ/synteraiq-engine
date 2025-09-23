"""
Department Budget Router

Handles department-specific budget endpoints.
"""

from typing import Optional, Dict, Any
from uuid import UUID
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import get_current_user, CurrentUser
from api_gateway.middleware.authorization import PermissionChecker
from core_platform.db.async_session import get_async_session
from core_platform.services.finance.budget.budget_service import BudgetService
from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.mappers.finance.budget_mapper import BudgetMapper

router = APIRouter()


@router.get("/departments", summary="Get department budgets")
async def get_department_budgets(
    fiscal_year: Optional[str] = Query(None, description="Fiscal year (e.g., 2024-2025)"),
    budget_type: Optional[str] = Query(None, description="capex | opex | all"),
    _: bool = Depends(PermissionChecker("capex.budget.read")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get budget breakdown by departments.
    
    Returns:
        List of departments with their budget allocations, usage, and availability.
    """
    handler = ServiceHandler(session, current_user)
    
    # Initialize budget service
    budget_service = BudgetService(session)

    # Ensure we have a workspace_id
    if not current_user.workspace_id:
        return handler.error_response(
            message="Workspace ID is required",
            status_code=400
        )

    # Convert fiscal_year string to integer if provided
    fiscal_year_int = None
    if fiscal_year:
        try:
            fiscal_year_int = int(fiscal_year.split('-')[0])
        except (ValueError, IndexError):
            return handler.error_response(
                message="Invalid fiscal year format",
                status_code=400
            )

    # Get department budgets
    result = await budget_service.get_department_budgets(
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        fiscal_year=fiscal_year_int,
        budget_type=budget_type,
        user_id=current_user.id
    )
    
    if not result.success:
        return handler.handle_service_result(result)
    
    # Format departments with display values
    if result.data and 'departments' in result.data:
        currency = result.data.get('currency', 'INR')
        formatted_departments = []
        for dept in result.data['departments']:
            formatted_dept = BudgetMapper.to_department_budget_response(dept, currency)
            formatted_departments.append(formatted_dept)
        result.data['departments'] = formatted_departments
    
    return handler.success_response(data=result.data)


@router.get("/departments/{department_id}", summary="Get specific department budget")
async def get_department_budget(
    department_id: UUID,
    fiscal_year: Optional[str] = Query(None, description="Fiscal year"),
    include_cost_centers: bool = Query(True, description="Include cost center breakdown"),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get detailed budget information for a specific department.
    
    Returns:
        Detailed department budget including cost center breakdown.
    """
    handler = ServiceHandler(session, current_user)
    
    # Initialize budget service
    budget_service = BudgetService(session)
    
    # Get department budget details
    result = await budget_service.get_department_budget_details(
        department_id=department_id,
        account_id=current_user.account_id,
        fiscal_year=fiscal_year,
        include_cost_centers=include_cost_centers,
        user_id=current_user.id
    )
    
    if not result.success:
        return handler.handle_service_result(result)
    
    # Format department budget with display values
    if result.data:
        currency = result.data.get('currency', 'INR')
        formatted_data = BudgetMapper.to_department_budget_response(result.data, currency)
        return handler.success_response(data=formatted_data)
    
    return handler.handle_service_result(result)