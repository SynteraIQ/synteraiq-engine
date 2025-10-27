"""
Budget Check Router

API endpoints for checking budget availability.
Used by proposal form to determine if cross-utilization is needed.
"""

from decimal import Decimal
from uuid import UUID
from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import CurrentUser, get_current_user
from api_gateway.dependencies.service_handler import ServiceHandler
from core_platform.db.async_session import get_async_session
from core_platform.repositories.finance.budget_allocation_repository import BudgetAllocationRepository
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)

router = APIRouter(
    prefix="/budget",
    tags=["Budget"],
    responses={
        401: {"description": "Unauthorized"},
        403: {"description": "Forbidden"}
    }
)


@router.get(
    "/check",
    summary="Check budget availability",
    description="Check if department has sufficient budget for a proposal amount"
)
async def check_budget_availability(
    department_id: UUID = Query(..., description="Department ID"),
    fiscal_year: int = Query(..., description="Fiscal year"),
    amount: Decimal = Query(..., description="Required amount"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> dict:
    """
    Check budget availability for a proposal.

    Used by UI before proposal submission to determine:
    - If cross-utilization is needed
    - What the shortfall amount is
    - Which workflow path to take

    Returns:
        {
            "success": true,
            "data": {
                "has_sufficient": boolean,
                "required": number,
                "available": number,
                "shortfall": number,
                "fiscal_year": number,
                "department_id": string
            }
        }
    """
    try:
        logger.info(
            f"Checking budget | "
            f"dept={department_id} | "
            f"fy={fiscal_year} | "
            f"amount=₹{amount}"
        )

        # Get available budget
        budget_repo = BudgetAllocationRepository(session)
        available_budget = await budget_repo.get_department_available_budget(
            department_id=department_id,
            fiscal_year=fiscal_year
        )

        # Calculate shortfall
        shortfall = max(Decimal(0), amount - available_budget)
        has_sufficient = (shortfall == 0)

        logger.info(
            f"Budget check result | "
            f"required=₹{amount} | "
            f"available=₹{available_budget} | "
            f"shortfall=₹{shortfall} | "
            f"sufficient={has_sufficient}"
        )

        # Return standard response format
        return {
            "success": True,
            "data": {
                "has_sufficient": has_sufficient,
                "required": float(amount),
                "available": float(available_budget),
                "shortfall": float(shortfall),
                "fiscal_year": fiscal_year,
                "department_id": str(department_id)
            },
            "message": "Budget check completed"
        }

    except Exception as e:
        logger.error(f"Budget check failed: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Budget check failed: {str(e)}"
        )

