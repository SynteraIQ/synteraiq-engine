"""
Budget Allocation Management Router

Handles budget allocation CRUD operations and budget control.
"""

from typing import Optional, Dict, Any
from uuid import UUID
from decimal import Decimal
import logging
from fastapi import APIRouter, Depends, Query, HTTPException, Body, status
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field, ValidationError

from api_gateway.dependencies.auth import get_current_user, CurrentUser
from api_gateway.middleware.authorization import PermissionChecker
from core_platform.db.async_session import get_async_session
from core_platform.services.finance.budget.budget_service import BudgetService
from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.contracts.finance.budget_contracts import (
    CreateBudgetAllocationRequest,
    UpdateBudgetAllocationRequest,
    BudgetAllocationResponse,
    BudgetType
)
from api_gateway.mappers.finance.budget_mapper import BudgetMapper

logger = logging.getLogger(__name__)

router = APIRouter()


# Legacy models for backward compatibility - will be deprecated
class BudgetAllocationRequest(BaseModel):
    """Request model for budget allocation operations."""
    department_id: UUID = Field(..., description="Department ID")
    fiscal_year: str = Field(..., description="Fiscal year", pattern="^\d{4}-\d{4}$")
    category: str = Field(..., description="Budget category", max_length=100)
    amount: Decimal = Field(..., description="Amount to allocate", ge=0)
    operation: str = Field("commit", description="Operation: commit, spend, uncommit, unspend", pattern="^(commit|spend|uncommit|unspend)$")


@router.post("/allocations", summary="Create budget allocation", response_model=BudgetAllocationResponse)
async def create_budget_allocation(
    request: CreateBudgetAllocationRequest,
    workspace_id: Optional[UUID] = Query(None, description="Workspace ID"),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    _: bool = Depends(PermissionChecker("capex.budget.create"))
) -> Dict[str, Any]:
    """
    Create a new budget allocation for a department and category.
    
    This establishes budget limits for specific departments and categories
    within a fiscal year.
    """
    handler = ServiceHandler(session, current_user)
    budget_service = BudgetService(session)
    
    # Ensure we have a workspace_id
    effective_workspace_id = workspace_id or current_user.workspace_id
    if not effective_workspace_id:
        return handler.error_response(
            message="Workspace ID is required",
            status_code=status.HTTP_400_BAD_REQUEST
        )
    
    result = await budget_service.create_budget_allocation(
        account_id=current_user.account_id,
        workspace_id=effective_workspace_id,
        fiscal_year=request.fiscal_year,
        department_id=request.department_id,
        category=request.category or "General",
        total_budget=request.total_budget,
        budget_type="capex",  # Default to capex
        description=request.notes,
        created_by=current_user.id
    )
    
    if not result.success:
        return handler.handle_service_result(result)
    
    # Transform allocation data with display formatting
    formatted_data = BudgetMapper.to_allocation_response(result.data)
    return handler.success_response(data=formatted_data)


@router.put("/allocations/{allocation_id}", summary="Update budget allocation")
async def update_budget_allocation(
    allocation_id: UUID,
    request: UpdateBudgetAllocationRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Update an existing budget allocation.
    
    Can modify total budget, description, or lock status.
    Locked budgets cannot be modified.
    """
    handler = ServiceHandler(session, current_user)
    budget_service = BudgetService(session)
    
    result = await budget_service.update_budget_allocation(
        allocation_id=allocation_id,
        account_id=current_user.account_id,
        total_budget=request.total_budget,
        description=request.description,
        is_locked=request.is_locked,
        updated_by=current_user.id
    )
    
    if not result.success:
        return handler.handle_service_result(result)
    
    # Transform allocation data with display formatting
    formatted_data = BudgetMapper.to_allocation_response(result.data)
    return handler.success_response(data=formatted_data)


@router.post("/check-availability", summary="Check budget availability")
async def check_budget_availability(
    department_id: UUID = Body(..., description="Department ID"),
    fiscal_year: str = Body(..., description="Fiscal year"),
    category: str = Body(..., description="Budget category"),
    amount: Decimal = Body(..., description="Amount to check"),
    workspace_id: Optional[UUID] = Query(None, description="Workspace ID"),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Check if sufficient budget is available for a proposal.
    
    Returns availability status and remaining budget information.
    """
    handler = ServiceHandler(session, current_user)
    budget_service = BudgetService(session)
    
    # Ensure we have a workspace_id
    effective_workspace_id = workspace_id or current_user.workspace_id
    if not effective_workspace_id:
        return handler.error_response(
            message="Workspace ID is required",
            status_code=status.HTTP_400_BAD_REQUEST
        )
    
    result = await budget_service.check_budget_availability(
        account_id=current_user.account_id,
        workspace_id=effective_workspace_id,
        department_id=department_id,
        fiscal_year=fiscal_year,
        category=category,
        amount=amount
    )
    
    return handler.handle_service_result(result)


@router.post("/allocate", summary="Allocate budget")
async def allocate_budget(
    request: BudgetAllocationRequest,
    workspace_id: Optional[UUID] = Query(None, description="Workspace ID"),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Allocate budget for a specific operation.
    
    Operations:
    - commit: Reserve budget for approved proposals
    - spend: Mark budget as spent
    - uncommit: Release previously committed budget
    - unspend: Reverse spending (for corrections)
    """
    handler = ServiceHandler(session, current_user)
    budget_service = BudgetService(session)
    
    # Ensure we have a workspace_id
    effective_workspace_id = workspace_id or current_user.workspace_id
    if not effective_workspace_id:
        return handler.error_response(
            message="Workspace ID is required",
            status_code=status.HTTP_400_BAD_REQUEST
        )
    
    result = await budget_service.allocate_budget(
        account_id=current_user.account_id,
        workspace_id=effective_workspace_id,
        department_id=request.department_id,
        fiscal_year=request.fiscal_year,
        category=request.category,
        amount=request.amount,
        operation=request.operation
    )
    
    return handler.handle_service_result(result)


@router.get("/allocations", summary="List budget allocations")
async def list_budget_allocations(
    fiscal_year: str = Query(..., description="Fiscal year"),
    department_id: Optional[UUID] = Query(None, description="Filter by department"),
    budget_type: Optional[str] = Query(None, description="Filter by budget type"),
    workspace_id: Optional[UUID] = Query(None, description="Workspace ID"),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get list of budget allocations for a fiscal year.
    
    Returns all budget allocations with current utilization status.
    """
    handler = ServiceHandler(session, current_user)
    budget_service = BudgetService(session)

    # Convert fiscal_year string to integer
    fiscal_year_int = None
    try:
        fiscal_year_int = int(fiscal_year.split('-')[0])
    except (ValueError, IndexError):
        return handler.error_response(
            message="Invalid fiscal year format",
            status_code=status.HTTP_400_BAD_REQUEST
        )

    # Ensure we have a workspace_id
    effective_workspace_id = workspace_id or current_user.workspace_id
    if not effective_workspace_id:
        return handler.error_response(
            message="Workspace ID is required",
            status_code=status.HTTP_400_BAD_REQUEST
        )

    # Get allocations using the service
    result = await budget_service.list_budget_allocations(
        account_id=current_user.account_id,
        workspace_id=effective_workspace_id,
        fiscal_year=fiscal_year_int,
        department_id=department_id,
        budget_type=budget_type
    )

    if not result.success:
        return handler.handle_service_result(result)

    allocations = result.data.get("allocations", [])
    
    # Convert to response format using BudgetMapper
    allocation_data = []
    currency = "INR"  # Default currency, can be customized
    for allocation in allocations:
        formatted_allocation = BudgetMapper.to_allocation_response(allocation, currency)
        allocation_data.append(formatted_allocation)
    
    return handler.success_response(data={
        "allocations": allocation_data,
        "total_count": len(allocation_data),
        "currency": currency
    })


@router.get("/allocations/{allocation_id}", summary="Get budget allocation details")
async def get_budget_allocation(
    allocation_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get detailed information about a specific budget allocation.
    """
    handler = ServiceHandler(session, current_user)
    budget_service = BudgetService(session)

    result = await budget_service.get_budget_allocation(
        allocation_id=allocation_id,
        account_id=current_user.account_id
    )

    if not result.success:
        if "not found" in result.message.lower():
            raise HTTPException(status_code=404, detail="Budget allocation not found")
        return handler.handle_service_result(result)

    allocation = result.data
    
    # Get fiscal year details
    from core_platform.services.finance.budget.fiscal_year_service import FiscalYearService
    fiscal_service = FiscalYearService(session)
    
    try:
        fy_details = await fiscal_service.get_fiscal_year_details(
            current_user.account_id, allocation.fiscal_year
        )
    except:
        fy_details = None
    
    # Use BudgetMapper to format the response with display values
    response_data = BudgetMapper.to_allocation_response(allocation, allocation.currency or "INR")
    
    # Add fiscal year details if available
    response_data["fiscal_year_details"] = fy_details
    
    return handler.success_response(data=response_data)


@router.delete("/allocations/{allocation_id}", summary="Delete budget allocation")
async def delete_budget_allocation(
    allocation_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Soft delete a budget allocation (marks as inactive).

    Cannot delete allocations with committed or spent budget.
    """
    handler = ServiceHandler(session, current_user)
    budget_service = BudgetService(session)

    result = await budget_service.delete_budget_allocation(
        allocation_id=allocation_id,
        account_id=current_user.account_id,
        deleted_by=current_user.id
    )

    if not result.success:
        if "not found" in result.message.lower():
            raise HTTPException(status_code=404, detail="Budget allocation not found")
        if "committed or spent" in result.message.lower():
            raise HTTPException(
                status_code=400,
                detail="Cannot delete allocation with committed or spent budget"
            )
        if "locked" in result.message.lower():
            raise HTTPException(status_code=400, detail="Cannot delete locked allocation")
        return handler.handle_service_result(result)
    
    return handler.success_response(
        message="Budget allocation deleted successfully",
        data={"id": str(allocation_id)}
    )