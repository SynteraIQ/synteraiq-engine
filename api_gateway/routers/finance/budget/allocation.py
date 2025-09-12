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
from core_platform.db.async_session import get_async_session
from core_platform.services.finance.budget.budget_service import BudgetService
from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.contracts.finance.budget_contracts import (
    CreateBudgetAllocationRequest,
    UpdateBudgetAllocationRequest,
    BudgetAllocationResponse,
    BudgetType
)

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
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Create a new budget allocation for a department and category.
    
    This establishes budget limits for specific departments and categories
    within a fiscal year.
    """
    handler = ServiceHandler()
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
    
    return handler.handle_service_result(result)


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
    handler = ServiceHandler()
    budget_service = BudgetService(session)
    
    result = await budget_service.update_budget_allocation(
        allocation_id=allocation_id,
        account_id=current_user.account_id,
        total_budget=request.total_budget,
        description=request.description,
        is_locked=request.is_locked,
        updated_by=current_user.id
    )
    
    return handler.handle_service_result(result)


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
    handler = ServiceHandler()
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
    handler = ServiceHandler()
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
    handler = ServiceHandler()
    budget_service = BudgetService(session)
    
    # Get allocations using the repository directly
    from core_platform.repositories.finance.budget_allocation_repository import BudgetAllocationRepository
    
    repo = BudgetAllocationRepository(session)
    # Ensure we have a workspace_id
    effective_workspace_id = workspace_id or current_user.workspace_id
    if not effective_workspace_id:
        return handler.error_response(
            message="Workspace ID is required",
            status_code=status.HTTP_400_BAD_REQUEST
        )
    
    allocations = await repo.get_by_fiscal_year(
        account_id=current_user.account_id,
        workspace_id=effective_workspace_id,
        fiscal_year=fiscal_year,
        department_id=department_id,
        budget_type=budget_type
    )
    
    # Convert to response format
    allocation_data = []
    for allocation in allocations:
        allocation_data.append({
            "id": str(allocation.id),
            "fiscal_year": allocation.fiscal_year,
            "department_id": str(allocation.department_id) if allocation.department_id else None,
            "department_name": allocation.department.name if allocation.department else None,
            "category": allocation.category,
            "budget_type": allocation.budget_type,
            "total_budget": float(allocation.total_budget),
            "allocated_amount": float(allocation.allocated_amount),
            "committed_amount": float(allocation.committed_amount),
            "spent_amount": float(allocation.spent_amount),
            "available_budget": float(allocation.available_budget),
            "utilization_percentage": allocation.utilization_percentage,
            "commitment_percentage": allocation.commitment_percentage,
            "is_active": allocation.is_active,
            "is_locked": allocation.is_locked,
            "description": allocation.description,
            "created_at": allocation.created_at.isoformat(),
            "updated_at": allocation.updated_at.isoformat()
        })
    
    return handler.success_response(data={
        "allocations": allocation_data,
        "total_count": len(allocation_data)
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
    handler = ServiceHandler()
    
    from core_platform.repositories.finance.budget_allocation_repository import BudgetAllocationRepository
    
    repo = BudgetAllocationRepository(session)
    allocation = await repo.get_by_id(allocation_id)
    
    if not allocation or allocation.account_id != current_user.account_id:
        raise HTTPException(status_code=404, detail="Budget allocation not found")
    
    # Get fiscal year details
    from core_platform.services.finance.budget.fiscal_year_service import FiscalYearService
    fiscal_service = FiscalYearService(session)
    
    try:
        fy_details = await fiscal_service.get_fiscal_year_details(
            current_user.account_id, allocation.fiscal_year
        )
    except:
        fy_details = None
    
    response_data = {
        "id": str(allocation.id),
        "fiscal_year": allocation.fiscal_year,
        "fiscal_year_details": fy_details,
        "department_id": str(allocation.department_id) if allocation.department_id else None,
        "department_name": allocation.department.name if allocation.department else None,
        "category": allocation.category,
        "budget_type": allocation.budget_type,
        "cost_center": allocation.cost_center,
        "project_id": str(allocation.project_id) if allocation.project_id else None,
        "total_budget": float(allocation.total_budget),
        "allocated_amount": float(allocation.allocated_amount),
        "committed_amount": float(allocation.committed_amount),
        "spent_amount": float(allocation.spent_amount),
        "available_budget": float(allocation.available_budget),
        "uncommitted_budget": float(allocation.uncommitted_budget),
        "unspent_budget": float(allocation.unspent_budget),
        "utilization_percentage": allocation.utilization_percentage,
        "commitment_percentage": allocation.commitment_percentage,
        "currency": allocation.currency,
        "is_active": allocation.is_active,
        "is_locked": allocation.is_locked,
        "approval_required_above": float(allocation.approval_required_above) if allocation.approval_required_above else None,
        "description": allocation.description,
        "notes": allocation.notes,
        "created_at": allocation.created_at.isoformat(),
        "updated_at": allocation.updated_at.isoformat(),
        "created_by": str(allocation.created_by) if allocation.created_by else None,
        "updated_by": str(allocation.updated_by) if allocation.updated_by else None
    }
    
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
    handler = ServiceHandler()
    
    from core_platform.repositories.finance.budget_allocation_repository import BudgetAllocationRepository
    
    repo = BudgetAllocationRepository(session)
    allocation = await repo.get_by_id(allocation_id)
    
    if not allocation or allocation.account_id != current_user.account_id:
        raise HTTPException(status_code=404, detail="Budget allocation not found")
    
    if allocation.committed_amount > 0 or allocation.spent_amount > 0:
        raise HTTPException(
            status_code=400,
            detail="Cannot delete allocation with committed or spent budget"
        )
    
    if allocation.is_locked:
        raise HTTPException(status_code=400, detail="Cannot delete locked allocation")
    
    # Soft delete
    allocation.is_active = False
    allocation.updated_by = current_user.id
    
    await session.commit()
    
    return handler.success_response(
        message="Budget allocation deleted successfully",
        data={"id": str(allocation_id)}
    )