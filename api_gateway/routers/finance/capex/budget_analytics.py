"""
CapEx Budget Analytics Router

Provides analytics and aggregated views of budget data for list pages and charts.
Uses BudgetAnalyticsService for all analytics operations.

These endpoints return component-ready data that can be consumed by:
1. List pages (direct rendering)
2. Chat interface (wrapped in dynamic components)
"""

from typing import Optional, Dict, Any, List
from uuid import UUID
from decimal import Decimal
import logging
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import get_current_user, CurrentUser
from core_platform.db.async_session import get_async_session
from api_gateway.dependencies.service_handler import ServiceHandler
from core_platform.services.finance.capex.budget.analytics_service import BudgetAnalyticsService
from api_gateway.dependencies.department_access import resolve_department_access

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/playbooks/{playbook_slug}/budget/analytics",
    tags=["CapEx Budget Analytics"]
)


# ========== Department Breakdown Endpoint ==========

@router.get("/departments/breakdown", summary="Get department-level budget breakdown")
async def get_department_breakdown(
    playbook_slug: str,
    fiscal_year: int = Query(..., description="Fiscal year"),
    # Filters
    min_budget: Optional[float] = Query(None, description="Minimum total budget"),
    max_budget: Optional[float] = Query(None, description="Maximum total budget"),
    # Sorting
    sort_by: str = Query("total_budget", description="Sort by: total_budget, allocated, available, utilization"),
    sort_order: str = Query("desc", description="Sort order: asc, desc"),
    # Pagination
    limit: int = Query(50, ge=1, le=200, description="Maximum number of departments"),
    # Authentication
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get department-level budget breakdown with rankings and analytics.

    Returns component-ready data structure:
    ```json
    {
        "success": true,
        "data": [
            {
                "department_name": "S & V",
                "total_budget": 5024000000,
                "total_budget_display": "₹502.40 Cr",
                "allocated_amount": 0,
                "available_budget": 5024000000,
                "utilization_percentage": 0.0
            }
        ],
        "meta": {
            "totals": {
                "total_budget": 10855147000,
                "total_budget_display": "₹1,085.51 Cr",
                "allocated": 0,
                "available": 10855147000
            },
            "department_count": 15,
            "fiscal_year": 2025
        }
    }
    ```

    This data structure can be directly consumed by:
    - List pages: Render in `DepartmentBudgetSummary` component
    - Chat: Wrap in dynamic_component and render same component
    """
    handler = ServiceHandler(session, current_user)

    # Scope to accessible departments; admin (empty list) sees all
    _, accessible_dept_ids = await resolve_department_access(session, current_user.id)

    # Convert filters to Decimal if provided
    min_budget_decimal = Decimal(str(min_budget)) if min_budget is not None else None
    max_budget_decimal = Decimal(str(max_budget)) if max_budget is not None else None

    service_result = await handler.execute_service(
        service_class=BudgetAnalyticsService,
        method_name="get_department_breakdown",
        account_id=current_user.account_id,
        fiscal_year=fiscal_year,
        workspace_id=current_user.default_workspace_id,
        department_ids=accessible_dept_ids,
        min_budget=min_budget_decimal,
        max_budget=max_budget_decimal,
        sort_by=sort_by,
        sort_order=sort_order,
        limit=limit
    )

    if not service_result.success:
        return handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "ANALYTICS_ERROR"
        )

    # Extract component-ready data
    departments = service_result.data.get("departments", [])
    totals = service_result.data.get("totals", {})
    department_count = service_result.data.get("department_count", 0)

    return handler.success_response(
        data=departments,  # Direct array for list page table
        message=service_result.message,
        meta={
            "totals": totals,
            "department_count": department_count,
            "fiscal_year": fiscal_year,
            "filters": {
                "min_budget": min_budget,
                "max_budget": max_budget,
                "sort_by": sort_by,
                "sort_order": sort_order
            }
        }
    )


# ========== Fiscal Year Summary Endpoint ==========

@router.get("/fiscal-years/summary", summary="Get multi-year budget comparison")
async def get_fiscal_year_summary(
    playbook_slug: str,
    fiscal_years: List[int] = Query(..., description="List of fiscal years to compare"),
    department_id: Optional[UUID] = Query(None, description="Filter by specific department"),
    budget_type: str = Query("capex", description="Budget type: capex, opex"),
    # Authentication
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get budget summary across multiple fiscal years for year-over-year comparison.

    Returns component-ready data for line charts and comparison tables.
    """
    handler = ServiceHandler(session, current_user)

    # Validate department access (raises 403 if not accessible)
    effective_dept_id, _ = await resolve_department_access(session, current_user.id, department_id)

    service_result = await handler.execute_service(
        service_class=BudgetAnalyticsService,
        method_name="get_fiscal_year_summary",
        account_id=current_user.account_id,
        fiscal_years=fiscal_years,
        workspace_id=current_user.default_workspace_id,
        department_id=effective_dept_id,
        budget_type=budget_type
    )

    if not service_result.success:
        return handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "ANALYTICS_ERROR"
        )

    fiscal_year_data = service_result.data.get("fiscal_years", [])
    totals = service_result.data.get("totals", {})
    yoy_change = service_result.data.get("year_over_year_change", {})

    return handler.success_response(
        data=fiscal_year_data,
        message=service_result.message,
        meta={
            "totals": totals,
            "year_over_year_change": yoy_change,
            "fiscal_years": fiscal_years
        }
    )


# ========== Top Consumers Endpoint ==========

@router.get("/top-consumers", summary="Get top budget consumers")
async def get_top_consumers(
    playbook_slug: str,
    fiscal_year: int = Query(..., description="Fiscal year"),
    metric: str = Query("allocated", description="Metric: allocated, spent, reserved, utilization"),
    entity_type: str = Query("department", description="Entity type: department, category"),
    limit: int = Query(10, ge=1, le=50, description="Number of top consumers"),
    # Authentication
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get top N budget consumers by specified metric.

    Returns ranked list with percentage of total for bar charts and rankings.
    """
    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=BudgetAnalyticsService,
        method_name="get_top_consumers",
        account_id=current_user.account_id,
        fiscal_year=fiscal_year,
        workspace_id=current_user.default_workspace_id,
        metric=metric,
        entity_type=entity_type,
        limit=limit
    )

    if not service_result.success:
        return handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "ANALYTICS_ERROR"
        )

    top_consumers = service_result.data.get("top_consumers", [])
    total_count = service_result.data.get("total_count", 0)

    return handler.success_response(
        data=top_consumers,
        message=service_result.message,
        meta={
            "total_count": total_count,
            "metric": metric,
            "entity_type": entity_type,
            "limit": limit,
            "fiscal_year": fiscal_year
        }
    )


# ========== Category Distribution Endpoint ==========

@router.get("/categories/distribution", summary="Get budget distribution by category")
async def get_category_distribution(
    playbook_slug: str,
    fiscal_year: int = Query(..., description="Fiscal year"),
    department_id: Optional[UUID] = Query(None, description="Filter by department"),
    # Authentication
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get budget distribution by category.

    Returns pie chart-ready data showing category breakdown.
    """
    handler = ServiceHandler(session, current_user)

    # Validate department access (raises 403 if not accessible)
    effective_dept_id, _ = await resolve_department_access(session, current_user.id, department_id)

    service_result = await handler.execute_service(
        service_class=BudgetAnalyticsService,
        method_name="get_category_distribution",
        account_id=current_user.account_id,
        fiscal_year=fiscal_year,
        workspace_id=current_user.default_workspace_id,
        department_id=effective_dept_id
    )

    if not service_result.success:
        return handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "ANALYTICS_ERROR"
        )

    categories = service_result.data.get("categories", [])
    chart_data = service_result.data.get("chart_data", {})
    total_budget = service_result.data.get("total_budget", 0)

    return handler.success_response(
        data=categories,
        message=service_result.message,
        meta={
            "chart_data": chart_data,
            "total_budget": total_budget,
            "category_count": len(categories),
            "fiscal_year": fiscal_year
        }
    )


# ========== Allocation Status Summary Endpoint ==========

@router.get("/status/summary", summary="Get allocation status breakdown")
async def get_allocation_status_summary(
    playbook_slug: str,
    fiscal_year: int = Query(..., description="Fiscal year"),
    department_id: Optional[UUID] = Query(None, description="Filter by department"),
    # Authentication
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get summary of allocation status (allocated vs reserved vs available).

    Returns stacked bar chart-ready data showing budget status breakdown.
    """
    handler = ServiceHandler(session, current_user)

    # Validate department access (raises 403 if not accessible)
    effective_dept_id, _ = await resolve_department_access(session, current_user.id, department_id)

    service_result = await handler.execute_service(
        service_class=BudgetAnalyticsService,
        method_name="get_allocation_status_summary",
        account_id=current_user.account_id,
        fiscal_year=fiscal_year,
        workspace_id=current_user.default_workspace_id,
        department_id=effective_dept_id
    )

    if not service_result.success:
        return handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "ANALYTICS_ERROR"
        )

    # Return status summary data
    status_data = {
        "total_budget": service_result.data.get("total_budget", 0),
        "total_budget_display": service_result.data.get("total_budget_display", ""),
        "allocated": service_result.data.get("allocated", 0),
        "allocated_display": service_result.data.get("allocated_display", ""),
        "allocated_percentage": service_result.data.get("allocated_percentage", 0),
        "reserved": service_result.data.get("reserved", 0),
        "reserved_display": service_result.data.get("reserved_display", ""),
        "reserved_percentage": service_result.data.get("reserved_percentage", 0),
        "available": service_result.data.get("available", 0),
        "available_display": service_result.data.get("available_display", ""),
        "available_percentage": service_result.data.get("available_percentage", 0),
    }

    chart_data = service_result.data.get("chart_data", {})

    return handler.success_response(
        data=status_data,
        message=service_result.message,
        meta={
            "chart_data": chart_data,
            "fiscal_year": fiscal_year
        }
    )
