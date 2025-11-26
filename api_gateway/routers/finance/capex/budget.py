"""
CapEx Budget Router

Handles all CapEx budget-related endpoints following clean architecture:
1. Budget Allocations - View budget status (read-only)
2. Budget Movements - Complete audit trail (read-only)
3. Budget Check - Check availability for proposals

All operations delegate to BudgetQueryService.
"""

from typing import Optional, Dict, Any
from uuid import UUID
from datetime import datetime
from decimal import Decimal
import logging
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import get_current_user, CurrentUser
from api_gateway.middleware.authorization import PermissionChecker
from core_platform.db.async_session import get_async_session
from api_gateway.dependencies.service_handler import ServiceHandler
from core_platform.services.finance.capex import BudgetQueryService

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/playbooks/{playbook_slug}/budget",
    tags=["CapEx Budget"]
)


# ========== Budget Check Endpoint ==========

@router.get("/check", summary="Check budget availability")
async def check_budget_availability(
    playbook_slug: str,
    department_id: UUID = Query(..., description="Department ID"),
    fiscal_year: int = Query(..., description="Fiscal year"),
    amount: float = Query(..., description="Required amount"),
    # Authentication only - READ is public to all authenticated users
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Check if department has sufficient budget for a proposal amount.
    """
    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=BudgetQueryService,
        method_name="check_budget_availability",
        department_id=department_id,
        fiscal_year=fiscal_year,
        amount=Decimal(str(amount))
    )

    if not service_result.success:
        return handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "CHECK_ERROR"
        )

    return handler.success_response(
        data=service_result.data,
        message=service_result.message
    )


# ========== Budget Allocations Endpoints ==========

@router.get("/allocations")
@router.get("/allocations/search")  # Alias for backward compatibility
async def search_budget_allocations(
    playbook_slug: str,
    fiscal_year: Optional[int] = Query(None, description="Fiscal year (optional - if not provided, defaults to current fiscal year)"),
    # Filters
    department_id: Optional[UUID] = Query(None, description="Filter by department"),
    budget_type: Optional[str] = Query("capex", description="Budget type: capex, opex"),
    search: Optional[str] = Query(None, description="Search by project_no, project_name, or department_name"),
    # Pagination
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(100, ge=1, le=1000, description="Items per page"),
    # Sorting
    sort_by: str = Query("department_id", description="Sort by field"),
    sort_order: str = Query("asc", description="Sort order: asc or desc"),
    # Authentication only - READ is public to all authenticated users
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get list of budget allocations for CapEx with pagination.
    Returns allocations as array with summary and pagination in meta.

    If fiscal_year is not provided, defaults to current fiscal year.
    """
    from api_gateway.utils.pagination_helper import build_paginated_response
    from core_platform.utils.fiscal_year import get_current_fiscal_year

    handler = ServiceHandler(session, current_user)

    # Default to current fiscal year if not specified
    effective_fiscal_year = fiscal_year if fiscal_year is not None else get_current_fiscal_year()

    service_result = await handler.execute_service(
        service_class=BudgetQueryService,
        method_name="list_budget_allocations",
        account_id=current_user.account_id,
        fiscal_year=fiscal_year,
        department_id=department_id,
        budget_type=budget_type or "capex",
        search=search,
        page=page,
        page_size=page_size,
        sort_by=sort_by,
        sort_order=sort_order
    )

    if not service_result.success:
        return handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "FETCH_ERROR"
        )

    # Extract allocations and summary from service result
    allocations = service_result.data.get("allocations", [])
    summary = service_result.data.get("summary", {})
    total_count = service_result.data.get("total_count", len(allocations))

    # Apply pagination
    start_idx = (page - 1) * page_size
    end_idx = start_idx + page_size
    paginated_allocations = allocations[start_idx:end_idx]

    # Calculate pagination metadata
    total_pages = (total_count + page_size - 1) // page_size
    has_next = page < total_pages
    has_prev = page > 1

    # Return structured response with allocations as direct array
    return {
        "success": True,
        "data": paginated_allocations,  # Direct array
        "message": f"Retrieved {len(paginated_allocations)} budget allocations",
        "meta": {
            "pagination": {
                "page": page,
                "page_size": page_size,
                "total": total_count,
                "total_pages": total_pages,
                "has_next": has_next,
                "has_prev": has_prev
            },
            "summary": summary,  # Summary in meta
            "filters_applied": {
                "fiscal_year": effective_fiscal_year,  # Show effective fiscal year (defaults to current)
                "fiscal_year_requested": fiscal_year,  # Original request (may be None)
                "budget_type": budget_type,
                "department_id": str(department_id) if department_id else None
            }
        }
    }


@router.get("/allocations/{allocation_id}", summary="Get budget allocation details")
async def get_budget_allocation(
    playbook_slug: str,
    allocation_id: UUID,
    # Authentication only - READ is public to all authenticated users
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get detailed information about a specific budget allocation.
    """
    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=BudgetQueryService,
        method_name="get_budget_allocation",
        allocation_id=allocation_id,
        account_id=current_user.account_id
    )

    if not service_result.success:
        if "not found" in service_result.message.lower():
            return handler.error_response(
                message="Budget allocation not found",
                code="NOT_FOUND",
                status_code=404
            )
        return handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "FETCH_ERROR"
        )

    return handler.success_response(
        data=service_result.data,
        message=service_result.message
    )


# ========== Budget Movements Endpoints ==========

@router.get("/movements", summary="List budget movements (audit trail)")
async def list_budget_movements(
    playbook_slug: str,
    proposal_id: Optional[UUID] = Query(None, description="Filter by proposal"),
    project_id: Optional[UUID] = Query(None, description="Filter by AOP project"),
    department_id: Optional[UUID] = Query(None, description="Filter by department"),
    movement_type: Optional[str] = Query(None, description="Filter by type: create, reserve, release, allocate, transfer_out, transfer_in"),
    fiscal_year: Optional[int] = Query(None, description="Filter by fiscal year"),
    start_date: Optional[datetime] = Query(None, description="From date"),
    end_date: Optional[datetime] = Query(None, description="To date"),
    limit: int = Query(100, ge=1, le=500, description="Max records"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    # Authentication only - READ is public to all authenticated users
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get complete audit trail of budget movements.
    """
    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=BudgetQueryService,
        method_name="list_budget_movements",
        account_id=current_user.account_id,
        proposal_id=proposal_id,
        project_id=project_id,
        department_id=department_id,
        movement_type=movement_type,
        fiscal_year=fiscal_year,
        start_date=start_date,
        end_date=end_date,
        limit=limit,
        offset=offset
    )

    if not service_result.success:
        return handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "FETCH_ERROR"
        )

    return handler.success_response(
        data=service_result.data,
        message=service_result.message
    )


@router.get("/movements/{movement_id}", summary="Get budget movement details")
async def get_budget_movement(
    playbook_slug: str,
    movement_id: UUID,
    # Authentication only - READ is public to all authenticated users
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get detailed information about a specific budget movement.
    """
    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=BudgetQueryService,
        method_name="get_budget_movement",
        movement_id=movement_id,
        account_id=current_user.account_id
    )

    if not service_result.success:
        if "not found" in service_result.message.lower():
            return handler.error_response(
                message="Budget movement not found",
                code="NOT_FOUND",
                status_code=404
            )
        return handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "FETCH_ERROR"
        )

    return handler.success_response(
        data=service_result.data,
        message=service_result.message
    )


# ========== Projects with Available Budget ==========

@router.get("/projects/available", summary="Get projects with available budget")
async def get_projects_with_available_budget(
    playbook_slug: str,
    fiscal_year: int = Query(..., description="Fiscal year"),
    department_id: Optional[UUID] = Query(None, description="Filter by department (None = all departments)"),
    min_available: float = Query(0, description="Minimum available budget"),
    # Authentication only - READ is public to all authenticated users
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get AOP projects with available budget.

    Used for cross-utilization to select donor projects.
    Returns projects that have budget available to allocate with display fields.
    """
    handler = ServiceHandler(session, current_user)

    logger.info(
        f"Fetching projects with available budget\n"
        f"  Fiscal Year: {fiscal_year}\n"
        f"  Department: {department_id or 'All'}\n"
        f"  Min Available: {current_user.currency_symbol}{min_available}"
    )

    from core_platform.services.finance.capex import AOPProjectService
    from api_gateway.mappers.finance.capex.aop_mapper import AOPMapper

    # Service calculates budget values (business logic)
    result = await handler.execute_service(
        service_class=AOPProjectService,
        method_name="get_projects_with_budget",
        workspace_id=current_user.default_workspace_id,
        fiscal_year=fiscal_year,
        department_id=department_id,
        min_available=min_available
    )

    if not result.success:
        return handler.error_response(
            message=result.message,
            code="FETCH_ERROR"
        )

    # Mapper adds display fields (presentation logic)
    # Service returns projects list directly in result.data
    projects = result.data if isinstance(result.data, list) else []
    currency = 'INR'  # TODO: Get currency from workspace settings
    formatted_projects = AOPMapper.to_projects_with_budget_response(projects, currency)

    return handler.success_response(
        data=formatted_projects,
        message=f"Retrieved {len(formatted_projects)} projects with available budget"
    )
