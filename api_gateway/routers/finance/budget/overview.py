"""
Budget Overview Router

Handles budget overview and summary endpoints.
"""

from typing import Optional, Dict, Any
from uuid import UUID
import logging
from fastapi import APIRouter, Depends, Query, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import ValidationError

from api_gateway.dependencies.auth import get_current_user, CurrentUser
from api_gateway.middleware.authorization import PermissionChecker
from core_platform.db.async_session import get_async_session
from core_platform.services.finance.budget.budget_service import BudgetService
from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.mappers.finance.budget_mapper import BudgetMapper

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/overview", summary="Get budget overview")
async def get_budget_overview(
    fiscal_year: Optional[str] = Query(None, description="Fiscal year (e.g., 2024-2025)", pattern="^\d{4}-\d{4}$"),
    department: Optional[str] = Query(None, description="Filter by department", max_length=100),
    budget_type: Optional[str] = Query(None, description="capex | opex | all", pattern="^(capex|opex|all)$"),
    workspace_id: Optional[UUID] = Query(None, description="Workspace context"),
    project_id: Optional[UUID] = Query(None, description="Project-specific budget"),
    cost_center: Optional[str] = Query(None, description="Cost center code", max_length=50),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    _: bool = Depends(PermissionChecker("capex.budget.read"))
) -> Dict[str, Any]:
    """
    Get comprehensive budget overview with breakdown by status and categories.
    
    Returns:
        Budget overview including total, allocated, available budgets,
        breakdown by status, and department allocations.
    """
    try:
        logger.info(f"User {current_user.email} requesting budget overview for FY {fiscal_year}")
        
        # Validate budget_type
        if budget_type and budget_type not in ["capex", "opex", "all"]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": "Invalid budget type",
                    "code": "INVALID_BUDGET_TYPE",
                    "field": "budget_type",
                    "allowed_values": ["capex", "opex", "all"]
                }
            )
        
        handler = ServiceHandler(session, current_user)
        
        # Initialize budget service
        budget_service = BudgetService(session)

        # Convert fiscal_year string to integer if provided
        fiscal_year_int = None
        if fiscal_year:
            # Extract the starting year from format "2025-2026"
            try:
                fiscal_year_int = int(fiscal_year.split('-')[0])
            except (ValueError, IndexError):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "message": "Invalid fiscal year format",
                        "code": "INVALID_FISCAL_YEAR",
                        "field": "fiscal_year"
                    }
                )

        # Get budget overview
        result = await budget_service.get_budget_overview(
            account_id=current_user.account_id,
            workspace_id=workspace_id or current_user.workspace_id,
            fiscal_year=fiscal_year_int,
            department=department,
            budget_type=budget_type,
            project_id=project_id,
            cost_center=cost_center,
            user_id=current_user.id
        )
        
        if not result.success:
            logger.warning(f"Failed to get budget overview: {result.message}")
            handler.error_response(
                message=result.message or "Failed to retrieve budget overview",
                code=result.status.value if result.status else "SERVICE_ERROR",
                status_code=500
            )
            
        # Transform data with display formatting using BudgetMapper
        formatted_data = BudgetMapper.to_overview_response(result.data)
        
        return handler.success_response(data=formatted_data)
        
    except ValidationError as e:
        logger.warning(f"Validation error in get_budget_overview: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "message": "Validation error",
                "code": "VALIDATION_ERROR",
                "errors": e.errors()
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error in get_budget_overview: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Internal server error while retrieving budget overview",
                "code": "INTERNAL_ERROR"
            }
        )