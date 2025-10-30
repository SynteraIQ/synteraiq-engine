"""
CapEx Budget Router - Slug-Based (Playbook-Aware)

Handles all CapEx budget-related endpoints:
1. Budget Allocations - View budget status (read-only)
2. Budget Movements - Complete audit trail (read-only)

Both are read-only as budgets are managed automatically through:
- AOP Upload → Creates allocations
- Proposal Approval → Allocates budget
- Proposal Rejection → Releases budget

Migrated to slug-based routing for playbook context awareness.
"""

from typing import Optional, Dict, Any, List
from uuid import UUID
from datetime import datetime
import logging
from fastapi import APIRouter, Depends, Query, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, desc, func
from sqlalchemy.orm import joinedload, selectinload

from api_gateway.dependencies.auth import get_current_user, CurrentUser
from api_gateway.dependencies.context_resolver import resolve_context, ResolvedContext
from api_gateway.middleware.authorization import PermissionChecker
from core_platform.db.async_session import get_async_session
from api_gateway.dependencies.service_handler import ServiceHandler
from core_platform.entities.finance.capex.budget_movement import CapExBudgetMovement
from core_platform.entities.finance.budget_allocation import BudgetAllocation
from core_platform.entities.finance.capex.aop_project import AOPProject
from core_platform.entities.core.department import Department

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/playbooks/{playbook_slug}/budget",
    tags=["CapEx Budget"]
)


# ========== Budget Check Endpoint ==========

@router.get("/check", summary="Check budget availability")
async def check_budget_availability(
    department_id: UUID = Query(..., description="Department ID"),
    fiscal_year: int = Query(..., description="Fiscal year"),
    amount: float = Query(..., description="Required amount"),
    ctx: ResolvedContext = Depends(resolve_context),
    _: bool = Depends(PermissionChecker("capex.budget.read")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Check if department has sufficient budget for a proposal amount.

    Used by UI before proposal submission to determine:
    - If cross-utilization is needed
    - What the shortfall amount is
    - Which workflow path to take
    """
    handler = ServiceHandler(session, current_user)

    logger.info(
        f"[BUDGET_CHECK] Context - playbook_slug: {ctx.playbook_slug}, "
        f"playbook_id: {ctx.playbook_id}, workspace_id: {ctx.workspace_id}"
    )

    try:
        from decimal import Decimal
        from core_platform.repositories.finance.budget_allocation_repository import BudgetAllocationRepository

        logger.info(
            f"Checking budget\n"
            f"  Department: {department_id}\n"
            f"  Fiscal Year: {fiscal_year}\n"
            f"  Amount: ₹{amount}"
        )

        # Get available budget
        budget_repo = BudgetAllocationRepository(session)
        available_budget = await budget_repo.get_department_available_budget(
            department_id=department_id,
            fiscal_year=fiscal_year
        )

        # Calculate shortfall
        amount_decimal = Decimal(str(amount))
        shortfall = max(Decimal(0), amount_decimal - available_budget)
        has_sufficient = (shortfall == 0)

        logger.info(
            f"Budget check result | "
            f"required=₹{amount} | "
            f"available=₹{available_budget} | "
            f"shortfall=₹{shortfall} | "
            f"sufficient={has_sufficient}"
        )

        return handler.success_response(data={
            "has_sufficient": has_sufficient,
            "required": float(amount_decimal),
            "available": float(available_budget),
            "shortfall": float(shortfall),
            "fiscal_year": fiscal_year,
            "department_id": str(department_id)
        })

    except Exception as e:
        logger.error(f"Budget check failed: {e}", exc_info=True)
        return handler.error_response(
            message=f"Budget check failed: {str(e)}",
            code="BUDGET_CHECK_ERROR"
        )


# ========== Budget Allocations Endpoints (Read-Only) ==========

@router.get("/allocations", summary="List budget allocations")
async def list_budget_allocations(
    fiscal_year: int = Query(..., description="Fiscal year"),
    department_id: Optional[UUID] = Query(None, description="Filter by department"),
    budget_type: Optional[str] = Query("capex", description="Budget type: capex, opex"),
    ctx: ResolvedContext = Depends(resolve_context),
    _: bool = Depends(PermissionChecker("capex.budget.read")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get list of budget allocations for CapEx.

    Returns all budget allocations created from AOP upload with current status:
    - Total budget (from AOP)
    - Allocated amount (approved proposals)
    - Reserved amount (pending proposals)
    - Available budget (remaining)
    """
    handler = ServiceHandler(session, current_user)

    try:
        logger.info(
            f"[BUDGET_ALLOCATIONS] Context - playbook_slug: {ctx.playbook_slug}, "
            f"playbook_id: {ctx.playbook_id}, workspace_id: {ctx.workspace_id}\n"
            f"  Fiscal Year: {fiscal_year}\n"
            f"  Department: {department_id}\n"
            f"  Budget Type: {budget_type}"
        )

        # Build query with playbook context
        stmt = select(BudgetAllocation).where(
            and_(
                BudgetAllocation.account_id == current_user.account_id,
                BudgetAllocation.playbook_id == ctx.playbook_id,
                BudgetAllocation.fiscal_year == fiscal_year,
                BudgetAllocation.budget_type == budget_type,
                BudgetAllocation.is_active == True
            )
        ).options(
            selectinload(BudgetAllocation.aop_project).selectinload(AOPProject.department_entity),
            selectinload(BudgetAllocation.department_entity)
        )

        # Add workspace filter if workspace-scoped
        if ctx.workspace_id:
            stmt = stmt.where(BudgetAllocation.workspace_id == ctx.workspace_id)

        # Filter by department if provided
        if department_id:
            stmt = stmt.where(BudgetAllocation.department_id == department_id)

        # Order by department, then project
        stmt = stmt.order_by(BudgetAllocation.department_id, BudgetAllocation.aop_project_id)

        result = await session.execute(stmt)
        allocations = result.scalars().all()

        # Format response
        allocations_data = []
        total_budget = 0
        total_allocated = 0
        total_reserved = 0
        total_available = 0

        for allocation in allocations:
            project = allocation.aop_project
            department = allocation.department_entity or (project.department_entity if project else None)

            alloc_data = {
                "id": str(allocation.id),
                "department_id": str(allocation.department_id) if allocation.department_id else None,
                "department_name": department.name if department else "N/A",
                "aop_project_id": str(allocation.aop_project_id) if allocation.aop_project_id else None,
                "aop_project_name": project.name if project else "N/A",
                "aop_project_no": project.project_no if project else None,
                "fiscal_year": allocation.fiscal_year,
                "budget_type": allocation.budget_type,
                "total": float(allocation.total),
                "allocated_amount": float(allocation.allocated_amount),
                "reserved": float(allocation.reserved),
                "available_budget": float(allocation.available_budget),
                "currency": allocation.currency or "INR",
                # Display formatted
                "total_display": _format_amount(allocation.total),
                "allocated_display": _format_amount(allocation.allocated_amount),
                "reserved_display": _format_amount(allocation.reserved),
                "available_display": _format_amount(allocation.available_budget),
                # Percentages
                "allocated_percent": (float(allocation.allocated_amount) / float(allocation.total) * 100) if allocation.total > 0 else 0,
                "reserved_percent": (float(allocation.reserved) / float(allocation.total) * 100) if allocation.total > 0 else 0,
                "available_percent": (float(allocation.available_budget) / float(allocation.total) * 100) if allocation.total > 0 else 0,
            }

            allocations_data.append(alloc_data)

            # Accumulate totals
            total_budget += float(allocation.total)
            total_allocated += float(allocation.allocated_amount)
            total_reserved += float(allocation.reserved)
            total_available += float(allocation.available_budget)

        logger.info(f"Found {len(allocations)} budget allocations")

        return handler.success_response(data={
            "allocations": allocations_data,
            "total_count": len(allocations_data),
            "summary": {
                "total_budget": total_budget,
                "total_allocated": total_allocated,
                "total_reserved": total_reserved,
                "total_available": total_available,
                "total_budget_display": _format_amount(total_budget),
                "total_allocated_display": _format_amount(total_allocated),
                "total_reserved_display": _format_amount(total_reserved),
                "total_available_display": _format_amount(total_available),
            }
        })

    except Exception as e:
        logger.error(f"Error fetching budget allocations: {e}", exc_info=True)
        return handler.error_response(
            message=f"Failed to fetch budget allocations: {str(e)}",
            code="FETCH_ERROR"
        )


@router.get("/allocations/{allocation_id}", summary="Get budget allocation details")
async def get_budget_allocation(
    allocation_id: UUID,
    ctx: ResolvedContext = Depends(resolve_context),
    _: bool = Depends(PermissionChecker("capex.budget.read")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get detailed information about a specific budget allocation.
    """
    handler = ServiceHandler(session, current_user)

    try:
        logger.info(
            f"[BUDGET_ALLOCATION_DETAIL] Context - playbook_slug: {ctx.playbook_slug}, "
            f"playbook_id: {ctx.playbook_id}, allocation_id: {allocation_id}"
        )

        stmt = select(BudgetAllocation).where(
            and_(
                BudgetAllocation.id == allocation_id,
                BudgetAllocation.account_id == current_user.account_id,
                BudgetAllocation.playbook_id == ctx.playbook_id
            )
        ).options(
            selectinload(BudgetAllocation.aop_project),
            selectinload(BudgetAllocation.department_entity)
        )

        # Add workspace filter if workspace-scoped
        if ctx.workspace_id:
            stmt = stmt.where(BudgetAllocation.workspace_id == ctx.workspace_id)

        result = await session.execute(stmt)
        allocation = result.scalar_one_or_none()

        if not allocation:
            return handler.error_response(
                message="Budget allocation not found",
                code="NOT_FOUND",
                status_code=404
            )

        project = allocation.aop_project
        department = allocation.department_entity or (project.department_entity if project else None)

        data = {
            "id": str(allocation.id),
            "department_id": str(allocation.department_id) if allocation.department_id else None,
            "department_name": department.name if department else None,
            "aop_project_id": str(allocation.aop_project_id) if allocation.aop_project_id else None,
            "aop_project_name": project.name if project else None,
            "aop_project_no": project.project_no if project else None,
            "fiscal_year": allocation.fiscal_year,
            "budget_type": allocation.budget_type,
            "total": float(allocation.total),
            "allocated_amount": float(allocation.allocated_amount),
            "reserved": float(allocation.reserved),
            "available_budget": float(allocation.available_budget),
            "currency": allocation.currency or "INR",
            "created_at": allocation.created_at.isoformat() if allocation.created_at else None,
            "updated_at": allocation.updated_at.isoformat() if allocation.updated_at else None,
            # Display formatted
            "total_display": _format_amount(allocation.total),
            "allocated_display": _format_amount(allocation.allocated_amount),
            "reserved_display": _format_amount(allocation.reserved),
            "available_display": _format_amount(allocation.available_budget),
        }

        return handler.success_response(data=data)

    except Exception as e:
        logger.error(f"Error fetching budget allocation {allocation_id}: {e}", exc_info=True)
        return handler.error_response(
            message=f"Failed to fetch budget allocation: {str(e)}",
            code="FETCH_ERROR"
        )


# ========== Budget Movements Endpoints (Read-Only Audit Trail) ==========

@router.get("/movements", summary="List budget movements (audit trail)")
async def list_budget_movements(
    fiscal_year: int = Query(..., description="Filter by fiscal year (required)"),
    proposal_id: Optional[UUID] = Query(None, description="Filter by proposal"),
    project_id: Optional[UUID] = Query(None, description="Filter by AOP project"),
    department_id: Optional[UUID] = Query(None, description="Filter by department"),
    movement_type: Optional[str] = Query(None, description="Filter by type: create, reserve, release, allocate, transfer_out, transfer_in"),
    start_date: Optional[datetime] = Query(None, description="From date"),
    end_date: Optional[datetime] = Query(None, description="To date"),
    limit: int = Query(100, ge=1, le=500, description="Max records"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    ctx: ResolvedContext = Depends(resolve_context),
    _: bool = Depends(PermissionChecker("capex.budget.read")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get complete audit trail of budget movements.

    Returns chronological list of all budget operations:
    - create: Proposal created
    - reserve: Budget reserved for pending proposal
    - release: Budget released (rejection or timeout)
    - allocate: Budget allocated (approval)
    - transfer_out: Budget moved from donor project
    - transfer_in: Budget moved to receiver project
    """
    handler = ServiceHandler(session, current_user)

    try:
        logger.info(
            f"[BUDGET_MOVEMENTS] Context - playbook_slug: {ctx.playbook_slug}, "
            f"playbook_id: {ctx.playbook_id}, workspace_id: {ctx.workspace_id}\n"
            f"  Proposal: {proposal_id}\n"
            f"  Project: {project_id}\n"
            f"  Department: {department_id}\n"
            f"  Type: {movement_type}\n"
            f"  Fiscal Year: {fiscal_year}\n"
            f"  Date Range: {start_date} to {end_date}\n"
            f"  Limit: {limit}, Offset: {offset}"
        )

        # Build query with playbook context
        stmt = select(CapExBudgetMovement).where(
            and_(
                CapExBudgetMovement.account_id == current_user.account_id,
                CapExBudgetMovement.playbook_id == ctx.playbook_id,
                CapExBudgetMovement.fiscal_year == fiscal_year
            )
        )

        # Add workspace filter if workspace-scoped
        if ctx.workspace_id:
            stmt = stmt.where(CapExBudgetMovement.workspace_id == ctx.workspace_id)

        # Apply filters
        if proposal_id:
            stmt = stmt.where(CapExBudgetMovement.proposal_id == proposal_id)

        if movement_type:
            stmt = stmt.where(CapExBudgetMovement.movement_type == movement_type)

        if start_date:
            stmt = stmt.where(CapExBudgetMovement.performed_at >= start_date)

        if end_date:
            stmt = stmt.where(CapExBudgetMovement.performed_at <= end_date)

        # Order by most recent first
        stmt = stmt.order_by(desc(CapExBudgetMovement.performed_at))

        # Pagination
        stmt = stmt.limit(limit).offset(offset)

        # Load relationships
        stmt = stmt.options(
            joinedload(CapExBudgetMovement.proposal),
            joinedload(CapExBudgetMovement.performed_by_user)
        )

        # Execute
        result = await session.execute(stmt)
        movements = result.scalars().all()

        # Get total count with playbook context
        count_stmt = select(CapExBudgetMovement).where(
            and_(
                CapExBudgetMovement.account_id == current_user.account_id,
                CapExBudgetMovement.playbook_id == ctx.playbook_id,
                CapExBudgetMovement.fiscal_year == fiscal_year
            )
        )

        # Add workspace filter if workspace-scoped
        if ctx.workspace_id:
            count_stmt = count_stmt.where(CapExBudgetMovement.workspace_id == ctx.workspace_id)

        if proposal_id:
            count_stmt = count_stmt.where(CapExBudgetMovement.proposal_id == proposal_id)
        if movement_type:
            count_stmt = count_stmt.where(CapExBudgetMovement.movement_type == movement_type)

        from sqlalchemy import func
        count_result = await session.execute(
            select(func.count()).select_from(count_stmt.subquery())
        )
        total_count = count_result.scalar() or 0

        # Format response
        movements_data = []
        for movement in movements:
            movements_data.append({
                "id": str(movement.id),
                "proposal_id": str(movement.proposal_id),
                "proposal_no": movement.proposal.proposal_no if movement.proposal else None,
                "movement_type": movement.movement_type,
                "from_entity_type": movement.from_entity_type,
                "from_entity_id": str(movement.from_entity_id) if movement.from_entity_id else None,
                "from_entity_name": movement.from_entity_name,
                "to_entity_type": movement.to_entity_type,
                "to_entity_id": str(movement.to_entity_id) if movement.to_entity_id else None,
                "to_entity_name": movement.to_entity_name,
                "amount": float(movement.amount),
                "currency": movement.currency,
                "fiscal_year": movement.fiscal_year,
                "before_allocated": float(movement.before_allocated) if movement.before_allocated else None,
                "after_allocated": float(movement.after_allocated) if movement.after_allocated else None,
                "before_reserved": float(movement.before_reserved) if movement.before_reserved else None,
                "after_reserved": float(movement.after_reserved) if movement.after_reserved else None,
                "before_available": float(movement.before_available) if movement.before_available else None,
                "after_available": float(movement.after_available) if movement.after_available else None,
                "reason": movement.reason,
                "context": movement.context,
                "performed_by": str(movement.performed_by),
                "performed_by_name": movement.performed_by_user.full_name if movement.performed_by_user else None,
                "performed_at": movement.performed_at.isoformat(),
                "performed_at_display": movement.performed_at.strftime("%b %d, %Y %I:%M %p"),
                # Display formatted amounts
                "amount_display": _format_amount(movement.amount),
                "before_allocated_display": _format_amount(movement.before_allocated) if movement.before_allocated else None,
                "after_allocated_display": _format_amount(movement.after_allocated) if movement.after_allocated else None,
                "before_available_display": _format_amount(movement.before_available) if movement.before_available else None,
                "after_available_display": _format_amount(movement.after_available) if movement.after_available else None,
            })

        logger.info(f"Found {len(movements)} budget movements (total: {total_count})")

        return handler.success_response(data={
            "movements": movements_data,
            "total_count": total_count,
            "limit": limit,
            "offset": offset,
            "has_more": (offset + len(movements)) < total_count
        })

    except Exception as e:
        logger.error(f"Error fetching budget movements: {e}", exc_info=True)
        return handler.error_response(
            message=f"Failed to fetch budget movements: {str(e)}",
            code="FETCH_ERROR"
        )


@router.get("/movements/{movement_id}", summary="Get budget movement details")
async def get_budget_movement(
    movement_id: UUID,
    ctx: ResolvedContext = Depends(resolve_context),
    _: bool = Depends(PermissionChecker("capex.budget.read")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get detailed information about a specific budget movement.
    """
    handler = ServiceHandler(session, current_user)

    try:
        logger.info(
            f"[BUDGET_MOVEMENT_DETAIL] Context - playbook_slug: {ctx.playbook_slug}, "
            f"playbook_id: {ctx.playbook_id}, movement_id: {movement_id}"
        )

        stmt = select(CapExBudgetMovement).where(
            and_(
                CapExBudgetMovement.id == movement_id,
                CapExBudgetMovement.account_id == current_user.account_id,
                CapExBudgetMovement.playbook_id == ctx.playbook_id
            )
        ).options(
            joinedload(CapExBudgetMovement.proposal),
            joinedload(CapExBudgetMovement.performed_by_user)
        )

        # Add workspace filter if workspace-scoped
        if ctx.workspace_id:
            stmt = stmt.where(CapExBudgetMovement.workspace_id == ctx.workspace_id)

        result = await session.execute(stmt)
        movement = result.scalar_one_or_none()

        if not movement:
            return handler.error_response(
                message="Budget movement not found",
                code="NOT_FOUND",
                status_code=404
            )

        # Format response
        data = {
            "id": str(movement.id),
            "proposal_id": str(movement.proposal_id),
            "proposal_no": movement.proposal.proposal_no if movement.proposal else None,
            "proposal_name": movement.proposal.name if movement.proposal else None,
            "movement_type": movement.movement_type,
            "from_entity_type": movement.from_entity_type,
            "from_entity_id": str(movement.from_entity_id) if movement.from_entity_id else None,
            "from_entity_name": movement.from_entity_name,
            "to_entity_type": movement.to_entity_type,
            "to_entity_id": str(movement.to_entity_id) if movement.to_entity_id else None,
            "to_entity_name": movement.to_entity_name,
            "amount": float(movement.amount),
            "currency": movement.currency,
            "fiscal_year": movement.fiscal_year,
            "before_allocated": float(movement.before_allocated) if movement.before_allocated else None,
            "after_allocated": float(movement.after_allocated) if movement.after_allocated else None,
            "before_reserved": float(movement.before_reserved) if movement.before_reserved else None,
            "after_reserved": float(movement.after_reserved) if movement.after_reserved else None,
            "before_available": float(movement.before_available) if movement.before_available else None,
            "after_available": float(movement.after_available) if movement.after_available else None,
            "reason": movement.reason,
            "context": movement.context,
            "performed_by": str(movement.performed_by),
            "performed_by_name": movement.performed_by_user.full_name if movement.performed_by_user else None,
            "performed_by_email": movement.performed_by_user.email if movement.performed_by_user else None,
            "performed_at": movement.performed_at.isoformat(),
            "performed_at_display": movement.performed_at.strftime("%b %d, %Y %I:%M %p"),
            # Display formatted amounts
            "amount_display": _format_amount(movement.amount),
            "before_allocated_display": _format_amount(movement.before_allocated) if movement.before_allocated else None,
            "after_allocated_display": _format_amount(movement.after_allocated) if movement.after_allocated else None,
            "before_available_display": _format_amount(movement.before_available) if movement.before_available else None,
            "after_available_display": _format_amount(movement.after_available) if movement.after_available else None,
        }

        return handler.success_response(data=data)

    except Exception as e:
        logger.error(f"Error fetching budget movement {movement_id}: {e}", exc_info=True)
        return handler.error_response(
            message=f"Failed to fetch budget movement: {str(e)}",
            code="FETCH_ERROR"
        )


def _format_amount(amount) -> str:
    """Format amount in INR with L/Cr notation"""
    if not amount:
        return "₹0"

    from decimal import Decimal
    amount = Decimal(str(amount))

    if amount >= 10000000:  # 1 crore
        return f"₹{amount/10000000:.2f} Cr"
    elif amount >= 100000:  # 1 lakh
        return f"₹{amount/100000:.2f} L"
    else:
        return f"₹{amount:,.2f}"

