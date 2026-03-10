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
from fastapi import APIRouter, Depends, Query, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import get_current_user, CurrentUser
from api_gateway.middleware.authorization import PermissionChecker
from core_platform.db.async_session import get_async_session
from api_gateway.dependencies.service_handler import ServiceHandler
from core_platform.services.core.user_context_service import UserContextService
from core_platform.services.finance.capex import BudgetQueryService, AOPProjectService
from core_platform.utils.fiscal_year import get_current_fiscal_year
from core_platform.exceptions.business import ValidationException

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
    fiscal_year: Optional[int] = Query(None, description="Fiscal year (defaults to current fiscal year)"),
    amount: float = Query(..., description="Required amount"),
    aop_project_id: Optional[UUID] = Query(None, description="Optional AOP project ID for project-specific budget check"),
    # Authentication only - READ is public to all authenticated users
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Check if department has sufficient budget for a proposal amount.
    Uses current fiscal year if not specified.

    If aop_project_id is provided, checks budget for that specific project.
    Otherwise, checks budget across all projects in the department.
    """
    # Default to current fiscal year if not provided
    if fiscal_year is None:
        fiscal_year = get_current_fiscal_year()

    user_ctx = UserContextService(session)
    accessible_dept_ids = await user_ctx.get_user_accessible_departments(current_user.id)
    if accessible_dept_ids and department_id not in accessible_dept_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this department"
        )

    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=BudgetQueryService,
        method_name="check_budget_availability",
        department_id=department_id,
        fiscal_year=fiscal_year,
        amount=Decimal(str(amount)),
        aop_project_id=aop_project_id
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
    fiscal_year: Optional[int] = Query(None, description="Fiscal year (optional - if not provided, returns ALL years aggregated by project)"),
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

    If fiscal_year is not provided, returns ALL fiscal years aggregated by project,
    with total_budget across all years + per-year breakdown in 'years' object.
    If fiscal_year is provided, filters to that specific year only.

    Department access: non-admin users are restricted to their department memberships.
    Admin (empty accessible_departments) sees all. Non-admin with department_id param must
    have access to that department; otherwise results are scoped to accessible_departments.
    """
    handler = ServiceHandler(session, current_user)
    user_ctx = UserContextService(session)
    accessible_dept_ids = await user_ctx.get_user_accessible_departments(current_user.id)

    # Enforce department access: admin sees all; non-admin restricted to accessible departments
    effective_department_id = department_id
    effective_department_ids = None
    if accessible_dept_ids:
        if department_id:
            if department_id not in accessible_dept_ids:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You do not have access to this department"
                )
            effective_department_id = department_id
        else:
            effective_department_ids = accessible_dept_ids
            effective_department_id = None
    # else: admin (empty list) - no restriction, use request params as-is

    service_result = await handler.execute_service(
        service_class=BudgetQueryService,
        method_name="list_budget_allocations",
        account_id=current_user.account_id,
        fiscal_year=fiscal_year,  # None = all years aggregated, specific year = filter
        department_id=effective_department_id,
        department_ids=effective_department_ids,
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

    # Extract data from service result (already paginated by service)
    allocations = service_result.data.get("allocations", [])
    summary = service_result.data.get("summary", {})
    total_count = service_result.data.get("total_count", len(allocations))
    fiscal_years = service_result.data.get("fiscal_years", [])  # Available fiscal years (when aggregating)

    # Calculate pagination metadata
    total_pages = (total_count + page_size - 1) // page_size
    has_next = page < total_pages
    has_prev = page > 1

    # Return structured response with allocations as direct array
    return {
        "success": True,
        "data": allocations,  # Direct array (already paginated by service)
        "message": f"Retrieved {len(allocations)} budget allocations",
        "meta": {
            "pagination": {
                "page": page,
                "page_size": page_size,
                "total": total_count,
                "total_pages": total_pages,
                "has_next": has_next,
                "has_prev": has_prev
            },
            "summary": summary,  # Summary in meta (totals across all years when aggregating)
            "fiscal_years": fiscal_years,  # Available fiscal years
            "filters_applied": {
                "fiscal_year": fiscal_year,  # None means "all years aggregated"
                "budget_type": budget_type,
                "department_id": str(department_id) if department_id else None
            }
        }
    }


@router.get("/allocations/{allocation_id}", summary="Get budget allocation details")
async def get_budget_allocation(
    playbook_slug: str,
    allocation_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get detailed information about a specific budget allocation.
    Non-admin users may only view allocations for their accessible departments.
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

    user_ctx = UserContextService(session)
    accessible_dept_ids = await user_ctx.get_user_accessible_departments(current_user.id)
    if accessible_dept_ids:
        alloc_dept = service_result.data.get("department_id")
        if alloc_dept:
            alloc_dept_uuid = UUID(str(alloc_dept)) if isinstance(alloc_dept, str) else alloc_dept
            if alloc_dept_uuid not in accessible_dept_ids:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You do not have access to this allocation"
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
    Non-admin users may only filter by departments they have access to.
    """
    user_ctx = UserContextService(session)
    accessible_dept_ids = await user_ctx.get_user_accessible_departments(current_user.id)
    if accessible_dept_ids and department_id is not None and department_id not in accessible_dept_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this department"
        )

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
    Non-admin users are restricted to their accessible departments.
    """
    user_ctx = UserContextService(session)
    accessible_dept_ids = await user_ctx.get_user_accessible_departments(current_user.id)
    effective_department_id = department_id
    if accessible_dept_ids:
        if department_id is not None:
            if department_id not in accessible_dept_ids:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You do not have access to this department"
                )
        else:
            # Non-admin with no filter: restrict to first department or pass list if service supports it
            # AOPProjectService.get_projects_with_budget accepts single department_id; call per dept or pass None for "all my depts"
            # For "all my depts" we pass None and filter results by accessible_dept_ids in memory, or service could accept department_ids
            effective_department_id = None  # Will filter results to accessible depts below if needed
    handler = ServiceHandler(session, current_user)

    logger.info(
        f"Fetching projects with available budget\n"
        f"  Fiscal Year: {fiscal_year}\n"
        f"  Department: {effective_department_id or 'All'}\n"
        f"  Min Available: {current_user.currency_symbol}{min_available}"
    )

    from core_platform.services.finance.capex import AOPProjectService
    from api_gateway.mappers.finance.capex.aop_mapper import AOPMapper

    # Service calculates budget values (business logic)
    result = await handler.execute_service(
        service_class=AOPProjectService,
        method_name="get_projects_with_budget",
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        fiscal_year=fiscal_year,
        department_id=effective_department_id,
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
    if accessible_dept_ids and effective_department_id is None:
        accessible_set = {str(d) for d in accessible_dept_ids}
        projects = [p for p in projects if p.get('department_id') and str(p.get('department_id')) in accessible_set]
    currency = 'INR'  # TODO: Get currency from workspace settings
    formatted_projects = AOPMapper.to_projects_with_budget_response(projects, currency)

    return handler.success_response(
        data=formatted_projects,
        message=f"Retrieved {len(formatted_projects)} projects with available budget"
    )


@router.get("/projects/available-grouped", summary="Get projects with available budget grouped by department")
async def get_projects_with_available_budget_grouped(
    playbook_slug: str,
    fiscal_year: int = Query(..., description="Fiscal year"),
    department_id: Optional[UUID] = Query(None, description="Filter by department (None = all departments)"),
    min_available: float = Query(0, description="Minimum available budget"),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get AOP projects with available budget, grouped by department.

    Used for cross-utilization allocation UI:
    - Initiator/Source HOD: Single department (filtered)
    - SPG: All departments (grouped)

    Automatically excludes projects with zero available budget.
    Non-admin users are restricted to their accessible departments.
    """
    user_ctx = UserContextService(session)
    accessible_dept_ids = await user_ctx.get_user_accessible_departments(current_user.id)
    effective_department_id = department_id
    if accessible_dept_ids:
        if department_id is not None:
            if department_id not in accessible_dept_ids:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You do not have access to this department"
                )
        else:
            effective_department_id = None
    handler = ServiceHandler(session, current_user)

    logger.info(
        f"Fetching grouped projects with available budget\n"
        f"  Fiscal Year: {fiscal_year}\n"
        f"  Department: {effective_department_id or 'All'}\n"
        f"  Min Available: {current_user.currency_symbol}{min_available}"
    )

    from core_platform.services.finance.capex import AOPProjectService
    from collections import defaultdict

    result = await handler.execute_service(
        service_class=AOPProjectService,
        method_name="get_projects_with_budget",
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        fiscal_year=fiscal_year,
        department_id=effective_department_id,
        min_available=min_available
    )

    if not result.success:
        return handler.error_response(
            message=result.message,
            code="FETCH_ERROR"
        )

    # Group projects by department
    projects_list = result.data if isinstance(result.data, list) else []
    if accessible_dept_ids and effective_department_id is None:
        accessible_set = {str(d) for d in accessible_dept_ids}
        projects_list = [p for p in projects_list if p.get('department_id') and str(p.get('department_id')) in accessible_set]
    dept_groups = defaultdict(list)

    for project in projects_list:
        dept_id = project.get('department_id')
        if dept_id:
            dept_groups[dept_id].append(project)

    # Build grouped response
    departments = []
    for dept_id, dept_projects in dept_groups.items():
        if not dept_projects:
            continue

        # Use first project's department info (all projects in group have same department)
        first_project = dept_projects[0]
        dept_name = first_project.get('department_name', 'Unknown')
        dept_code = first_project.get('department_code', '')

        # Calculate total available for department
        total_available = sum(p.get('available_budget', 0) for p in dept_projects)
        total_available_display = f"{current_user.currency_symbol}{total_available:,.1f}L"

        departments.append({
            "id": dept_id,
            "name": dept_name,
            "code": dept_code,
            "total_available": total_available,
            "total_available_display": total_available_display,
            "projects": dept_projects
        })

    # Sort departments by name
    departments.sort(key=lambda d: d['name'])

    total_depts = len(departments)
    total_projects = sum(len(d['projects']) for d in departments)

    return handler.success_response(
        data={"departments": departments},
        message=f"Retrieved {total_projects} projects from {total_depts} department(s) with available budget"
    )


# ========== Project Budget Info Endpoint ==========

@router.get("/project-budget", summary="Get project budget information")
async def get_project_budget(
    playbook_slug: str,
    project_id: Optional[UUID] = Query(None, description="Single project ID"),
    department_id: Optional[UUID] = Query(None, description="Filter by department"),
    category: Optional[str] = Query(None, description="Filter by category"),
    fiscal_year: Optional[int] = Query(None, description="Fiscal year (defaults to current fiscal year)"),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get budget information for project(s).

    Supports:
    - Single project: ?project_id=xxx
    - Multiple projects: ?department_id=xxx or ?category=budgeted
    - Always includes current fiscal year data
    - Uses AOPProjectYear as source of truth (planned - allocated - reserved = available)
    Non-admin users may only filter by departments they have access to.
    """
    if fiscal_year is None:
        fiscal_year = get_current_fiscal_year()

    user_ctx = UserContextService(session)
    accessible_dept_ids = await user_ctx.get_user_accessible_departments(current_user.id)
    if accessible_dept_ids and department_id is not None and department_id not in accessible_dept_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this department"
        )

    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=BudgetQueryService,
        method_name="get_project_budget_info",
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        fiscal_year=fiscal_year,
        project_id=project_id,
        department_id=department_id,
        category=category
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


# ========== Budget Sync Endpoint ==========

@router.post("/sync-from-aop", summary="Sync BudgetAllocation from AOPProjectYear")
async def sync_budget_from_aop(
    playbook_slug: str,
    project_id: UUID = Query(..., description="AOP project ID"),
    fiscal_year: int = Query(..., description="Fiscal year to sync"),
    reason: Optional[str] = Query(None, description="Optional reason for sync"),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Sync BudgetAllocation from AOPProjectYear (source of truth).

    This ensures BudgetAllocation stays in sync with AOPProjectYear for historical tracking.
    Creates BudgetMovement record for audit trail.

    Use this when:
    - BudgetAllocation gets out of sync with AOPProjectYear
    - After manual AOPProjectYear updates
    - For data migration or corrections

    Returns 404 if project, AOPProjectYear, or BudgetAllocation not found.
    Returns 400 if validation fails.
    """
    handler = ServiceHandler(session, current_user)

    logger.info(
        f"🔄 Starting BudgetAllocation sync from AOPProjectYear | "
        f"project_id={project_id}, fiscal_year={fiscal_year}, "
        f"synced_by={current_user.id}, playbook_slug={playbook_slug}"
    )

    try:
        # Validate project exists and belongs to account
        from core_platform.services.finance.capex import AOPProjectService

        project_service = AOPProjectService(session)
        project_result = await handler.execute_service(
            service_class=AOPProjectService,
            method_name="get_project_with_details",
            project_id=project_id,
            account_id=current_user.account_id,
            include_budget_summary=False,
            include_linked_proposals=False
        )

        if not project_result.success:
            logger.warning(
                f"⚠️  Project not found or access denied | "
                f"project_id={project_id}, account_id={current_user.account_id}"
            )
            return handler.error_response(
                message=f"Project not found or you don't have access to it",
                code="PROJECT_NOT_FOUND",
                status_code=404
            )

        # Validate AOPProjectYear exists for this project and fiscal year
        from core_platform.repositories.finance.capex.aop.aop_project_year import AOPProjectYearRepository

        aop_year_repo = AOPProjectYearRepository(session)
        aop_year = await aop_year_repo.find_by_project_and_year(
            project_id=project_id,
            fiscal_year=fiscal_year
        )

        if not aop_year:
            logger.warning(
                f"⚠️  AOPProjectYear not found | "
                f"project_id={project_id}, fiscal_year={fiscal_year}"
            )
            return handler.error_response(
                message=f"AOPProjectYear not found for project in FY{fiscal_year}. Please ensure the project has budget data for this fiscal year.",
                code="AOP_YEAR_NOT_FOUND",
                status_code=404
            )

        # Validate BudgetAllocation exists
        from core_platform.repositories.finance.budget_allocation_repository import BudgetAllocationRepository

        allocation_repo = BudgetAllocationRepository(session)
        allocation = await allocation_repo.find_by_aop_project_and_year(
            aop_project_id=project_id,
            fiscal_year=fiscal_year
        )

        if not allocation:
            logger.warning(
                f"⚠️  BudgetAllocation not found | "
                f"project_id={project_id}, fiscal_year={fiscal_year}"
            )
            return handler.error_response(
                message=f"BudgetAllocation not found for project in FY{fiscal_year}. Budget allocation must exist before syncing.",
                code="ALLOCATION_NOT_FOUND",
                status_code=404
            )

        # Perform sync
        from core_platform.services.finance.capex.budget.mutation_service import BudgetMutationService
        from core_platform.services.finance.capex.budget.project_port_adapter import AOPProjectPortAdapter

        budget_mutation_service = BudgetMutationService(
            session,
            project_service=AOPProjectPortAdapter(session)
        )

        await budget_mutation_service.sync_budget_allocation_from_aop(
            aop_project_id=project_id,
            fiscal_year=fiscal_year,
            synced_by=current_user.id,
            reason=reason or f"Manual sync from AOP projects list (FY{fiscal_year})"
        )

        await session.commit()

        logger.info(
            f"✅ BudgetAllocation synced successfully from AOPProjectYear | "
            f"project_id={project_id}, fiscal_year={fiscal_year}, "
            f"synced_by={current_user.id}, allocation_id={allocation.id}"
        )

        return handler.success_response(
            data={
                "project_id": str(project_id),
                "fiscal_year": fiscal_year,
                "synced_at": datetime.utcnow().isoformat()
            },
            message=f"BudgetAllocation synced from AOPProjectYear for FY{fiscal_year}"
        )

    except ValidationException as e:
        logger.warning(
            f"⚠️  Validation error during sync | "
            f"project_id={project_id}, fiscal_year={fiscal_year}, error={str(e)}"
        )
        await session.rollback()
        return handler.error_response(
            message=f"Validation error: {str(e)}",
            code="VALIDATION_ERROR",
            status_code=422
        )
    except HTTPException:
        raise  # Re-raise HTTPException as-is
    except Exception as e:
        logger.error(
            f"❌ Failed to sync BudgetAllocation from AOPProjectYear | "
            f"project_id={project_id}, fiscal_year={fiscal_year}, "
            f"synced_by={current_user.id}, error={str(e)}",
            exc_info=True
        )
        await session.rollback()
        return handler.error_response(
            message=f"Failed to sync budget allocation: {str(e)}",
            code="SYNC_ERROR",
            status_code=500
        )
