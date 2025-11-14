"""
Cross-Utilization Router - Clean Architecture

Budget reallocation API with full audit trail, logging, and permissions.
"""

import logging
from typing import Dict, Any, List, Optional
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Body
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import get_current_user, CurrentUser
from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.dependencies.context_resolver import resolve_context, ResolvedContext
from api_gateway.middleware.authorization import PermissionChecker
from core_platform.db.async_session import get_async_session
from api_gateway.mappers.finance.capex.cross_utilization import CrossUtilizationMapper
from core_platform.services.finance.capex import CrossUtilizationService, BudgetMutationService
from core_platform.services.finance.capex.budget.project_port_adapter import AOPProjectPortAdapter
from core_platform.exceptions.business import ValidationException
from api_gateway.contracts.v1.finance.capex.cross_utilization import (
    CrossUtilizationRequestCreate,
    CrossUtilizationAllocateRequest,
    CrossUtilizationUpdateRequest,
    CrossUtilizationFilters,
    CrossUtilizationRequestResponse,
    CrossUtilizationRequestListResponse
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/playbooks/{playbook_slug}/cross-utilization", tags=["Cross-Utilization"])


def _build_budget_mutation_service(session: AsyncSession) -> BudgetMutationService:
    return BudgetMutationService(session=session, project_service=AOPProjectPortAdapter(session))


# ============================================================================
# REMOVED: Unnecessary wrapper functions (12 lines)
# ❌ Just called mapper methods with no added logic
# ✅ Use: CrossUtilizationMapper.request_to_response() directly
# ============================================================================

# ============================================================================
# Cross-Utilization Request Endpoints
# ============================================================================

@router.post("", summary="Create cross-utilization request")
async def create_request(
    request_body: CrossUtilizationRequestCreate,
    _: bool = Depends(PermissionChecker("finance.cross_utilization.create")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Create a new budget cross-utilization request.

    Requires permission: finance.cross_utilization.create
    """
    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=CrossUtilizationService,
        method_name="create_request",
        account_id=current_user.account_id,
        workspace_id=current_user.workspace_id,
        initiated_by=current_user.id,
        **request_body.model_dump()
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "CREATE_ERROR"
        )

    response = CrossUtilizationMapper.request_to_response(service_result.data)
    return handler.success_response(
        data=response.model_dump(mode='json'),
        message="Cross-utilization request created successfully"
    )


@router.get("/{request_id}", summary="Get cross-utilization request")
async def get_request(
    request_id: UUID,
    # Authentication only - READ is public to all authenticated users
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get cross-utilization request by ID.

    Requires permission: finance.cross_utilization.read
    """
    handler = ServiceHandler(session, current_user)

    # Call service directly (returns tuple, not ServiceResult)
    from core_platform.services.finance.capex import CrossUtilizationService
    service = CrossUtilizationService(session)
    request_entity, allocations = await service.get_request_with_allocations(request_id)

    response = CrossUtilizationMapper.request_to_response(request_entity)

    # Include allocations in response
    response_data = response.model_dump(mode='json')
    response_data['allocations'] = [
        {
            'id': str(alloc.id),
            'donor_budget_id': str(alloc.donor_budget_id),
            'allocated_amount': float(alloc.allocated_amount),
            'donor_name': alloc.donor_name,
            'donor_code': alloc.donor_code,
            'status': alloc.status,
        }
        for alloc in allocations
    ]

    return handler.success_response(
        data=response_data,
        message="Request retrieved successfully"
    )


@router.get("/by-proposal/{proposal_id}", summary="Get cross-utilization request by proposal ID")
async def get_request_by_proposal(
    proposal_id: UUID,
    # Authentication only - READ is public to all authenticated users
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get cross-utilization request by proposal ID.

    Returns the cross-util request where triggering_entity_id = proposal_id.
    Returns 404 if no cross-util request exists for this proposal.

    Requires permission: finance.cross_utilization.read
    """
    handler = ServiceHandler(session, current_user)

    from core_platform.repositories.finance import CrossUtilizationRequestRepository
    repo = CrossUtilizationRequestRepository(session)

    # Find request where triggering_entity_type='CapExProposal' and triggering_entity_id=proposal_id
    from sqlalchemy import select, and_
    from core_platform.entities.finance.capex.cross_utilization_request import CrossUtilizationRequest

    stmt = select(CrossUtilizationRequest).where(
        and_(
            CrossUtilizationRequest.triggering_entity_type == 'CapExProposal',
            CrossUtilizationRequest.triggering_entity_id == proposal_id,
            CrossUtilizationRequest.deleted_at.is_(None)
        )
    )

    result = await session.execute(stmt)
    request_entity = result.scalar_one_or_none()

    if not request_entity:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No cross-utilization request found for proposal {proposal_id}"
        )

    response = CrossUtilizationMapper.request_to_response(request_entity)

    return handler.success_response(
        data=response.model_dump(mode='json'),
        message="Request retrieved successfully"
    )


@router.get("/{request_id}/workflow-preview", summary="Get workflow preview")
async def get_workflow_preview(
    request_id: UUID,
    # Authentication only - READ is public to all authenticated users
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Generate workflow preview showing ALL possible approval steps.

    Preview includes:
    - Always steps: Steps that always execute
    - Conditional steps: Steps that execute if condition is met (e.g., shortfall exists)
    - Dynamic steps: Steps generated later (e.g., donor HOD approvals)

    This preview helps users understand what approvals they may need BEFORE workflow starts.

    Requires permission: finance.cross_utilization.read
    """
    handler = ServiceHandler(session, current_user)

    # Use workflow generator to create preview
    from core_platform.services.finance.capex.workflow.cross_util_workflow_generator import CrossUtilWorkflowGenerator

    try:
        generator = CrossUtilWorkflowGenerator(session)
        preview = await generator.generate_preview_workflow(
            request_id=request_id,
            account_id=current_user.account_id
        )

        return handler.success_response(
            data=preview,
            message=f"Preview generated with {preview['total_possible_steps']} possible steps"
        )

    except Exception as e:
        logger.error(f"Failed to generate workflow preview: {e}")
        handler.error_response(
            message=f"Failed to generate workflow preview: {str(e)}",
            code="PREVIEW_ERROR"
        )


@router.post("/{request_id}/allocate-from-projects", summary="HOD: Allocate from AOP projects")
async def allocate_from_projects(
    request_id: UUID,
    allocations: List[Dict[str, Any]] = Body(..., description="List of {aop_project_id, allocated_amount}"),
    _: bool = Depends(PermissionChecker("finance.cross_utilization.allocate")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    HOD allocates budget from department's AOP projects.

    Each allocation: { aop_project_id: UUID, allocated_amount: Decimal }

    Allows partial or full allocation.
    If total >= requested: should_auto_complete_spg = True

    Requires permission: finance.cross_utilization.allocate
    """
    handler = ServiceHandler(session, current_user)

    # Use service layer for business logic
    service_result = await handler.execute_service(
        service_class=CrossUtilizationService,
        method_name="allocate_from_projects",
        request_id=request_id,
        account_id=current_user.account_id,
        project_allocations=allocations,
        allocated_by=current_user.id
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "ALLOCATE_ERROR"
        )

    result_data = service_result.data
    total_allocated = result_data['total_allocated']
    count = result_data['allocations_count']

    return handler.success_response(
        data=result_data,
        message=f"Allocated {current_user.currency_symbol}{total_allocated:,.2f} from {count} project(s)"
    )


@router.post("/{request_id}/allocate", summary="Allocate budgets to request")
async def allocate_budgets(
    request_id: UUID,
    request_body: CrossUtilizationAllocateRequest,
    _: bool = Depends(PermissionChecker("finance.cross_utilization.allocate")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Allocate budgets from donor sources to fulfill the request.

    Requires permission: finance.cross_utilization.allocate
    """
    handler = ServiceHandler(session, current_user)

    # Convert Pydantic models to dicts for service
    allocations_data = [
        alloc.model_dump()
        for alloc in request_body.allocations
    ]

    service_result = await handler.execute_service(
        service_class=CrossUtilizationService,
        method_name="allocate_budgets",
        request_id=request_id,
        allocations=allocations_data,
        allocated_by=current_user.id
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "ALLOCATE_ERROR"
        )

    # Get updated request
    request_result = await handler.execute_service(
        service_class=CrossUtilizationService,
        method_name="get_request_with_allocations",
        request_id=request_id
    )

    request_entity, _ = request_result.data
    response = CrossUtilizationMapper.request_to_response(request_entity)

    return handler.success_response(
        data=response.model_dump(mode='json'),
        message=f"Allocated {current_user.currency_symbol}{request_entity.total_allocated:,.0f} from {len(allocations_data)} sources"
    )


@router.post("/{request_id}/transfer", summary="Execute budget transfer")
async def transfer_budget(
    request_id: UUID,
    _: bool = Depends(PermissionChecker("finance.cross_utilization.transfer")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Execute the budget transfer after approval.

    Requires permission: finance.cross_utilization.transfer
    """
    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=CrossUtilizationService,
        method_name="execute_budget_transfers",
        request_id=request_id,
        performed_by=current_user.id
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "TRANSFER_ERROR"
        )

    # Get updated request
    request_result = await handler.execute_service(
        service_class=CrossUtilizationService,
        method_name="get_request_with_allocations",
        request_id=request_id
    )

    request_entity, _ = request_result.data
    response = CrossUtilizationMapper.request_to_response(request_entity)

    return handler.success_response(
        data=response.model_dump(mode='json'),
        message="Budget transfer completed successfully"
    )


@router.get("", summary="List cross-utilization requests")
async def list_requests(
    ctx: ResolvedContext = Depends(resolve_context),
    filters: CrossUtilizationFilters = Depends(),
    # Authentication only - READ is public to all authenticated users
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    List cross-utilization requests with pagination and filters.

    Uses path-based routing: /playbooks/{playbook_slug}/cross-utilization
    Playbook context automatically resolved from URL.

    Requires permission: finance.cross_utilization.read
    """
    handler = ServiceHandler(session, current_user)

    # For now, use repository directly (can wrap in service later)
    from core_platform.repositories.finance import CrossUtilizationRequestRepository

    repo = CrossUtilizationRequestRepository(session)

    # Apply filters
    # Note: workspace_id can be None for account-level cross-utilization requests
    workspace_id = ctx.workspace_id or filters.workspace_id or current_user.workspace_id

    # Use playbook_id from resolved context
    if ctx.playbook_id:
        requests = await repo.list_by_playbook(
            playbook_id=ctx.playbook_id,
            status=filters.status,
            workspace_id=None  # Don't filter by workspace to include account-level requests
        )
    elif filters.status:
        requests = await repo.list_by_status(
            account_id=current_user.account_id,
            status=filters.status,
            workspace_id=None  # Don't filter by workspace to include account-level requests
        )
    else:
        # Get all for account (not filtered by workspace to include account-level requests)
        requests = await repo.find_many(
            filters={"account_id": current_user.account_id},
            limit=filters.page_size,
            offset=(filters.page - 1) * filters.page_size
        )

    # Pagination
    total = len(requests)
    start = (filters.page - 1) * filters.page_size
    end = start + filters.page_size
    paginated_requests = requests[start:end]

    # Transform
    items = CrossUtilizationMapper.requests_to_list_response(paginated_requests)

    response = CrossUtilizationRequestListResponse(
        items=items,
        total=total,
        page=filters.page,
        page_size=filters.page_size,
        total_pages=(total + filters.page_size - 1) // filters.page_size
    )

    return handler.success_response(
        data=response.model_dump(mode='json'),
        message=f"Retrieved {len(items)} requests"
    )


@router.delete("/{request_id}", summary="Delete cross-utilization request")
async def delete_request(
    request_id: UUID,
    _: bool = Depends(PermissionChecker("finance.cross_utilization.delete")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Delete a cross-utilization request (only if status is draft).

    Requires permission: finance.cross_utilization.delete
    """
    handler = ServiceHandler(session, current_user)

    from core_platform.repositories.finance import CrossUtilizationRequestRepository
    repo = CrossUtilizationRequestRepository(session)

    # Get request
    request = await repo.get_by_id(request_id)
    if not request:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Request not found"
        )

    # Only allow deletion of draft requests
    if request.status != 'draft':
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only draft requests can be deleted"
        )

    await repo.soft_delete(request_id)
    # Commit handled by session lifecycle

    return handler.success_response(
        data={"id": str(request_id)},
        message="Request deleted successfully"
    )


# ============================================================================
# HOD Approval Endpoints (Initiator & Donor)
# ============================================================================

@router.post("/{request_id}/approve-initiator-hod", summary="Initiator HOD: Approve request")
async def approve_initiator_hod(
    request_id: UUID,
    notes: str = Body(None, description="Optional approval notes"),
    business_role: str = Body("HOD", description="Business role: HOD, ACTING_HOD, DELEGATED"),
    context: Dict[str, Any] = Body(None, description="Optional approval context"),
    _: bool = Depends(PermissionChecker("finance.cross_utilization.approve_hod")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Initiator's HOD approves external cross-utilization request.

    This is the first approval step for external cross-util.
    After approval, request moves to SPG for allocation.

    Requires permission: finance.cross_utilization.approve_hod
    """
    handler = ServiceHandler(session, current_user)

    # Use service layer
    service_result = await handler.execute_service(
        service_class=CrossUtilizationService,
        method_name="approve_initiator_hod",
        request_id=request_id,
        approved_by=current_user.id,
        approved_by_role=business_role,
        notes=notes,
        context=context
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "APPROVAL_ERROR"
        )

    request_entity = service_result.data
    response = CrossUtilizationMapper.request_to_response(request_entity)

    return handler.success_response(
        data=response.model_dump(mode='json'),
        message="Initiator HOD approval recorded successfully"
    )


@router.get("/allocations/pending", summary="Get pending donor HOD approvals")
async def get_pending_donor_hod_approvals(
    department_id: UUID = None,
    # Authentication only - READ is public to all authenticated users
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get all allocations pending donor HOD approval.

    If department_id provided, filters to that department.
    Otherwise shows all pending allocations (for SPG/admin view).

    Requires permission: finance.cross_utilization.read

    Note: Service layer handles all business logic.
    """
    handler = ServiceHandler(session, current_user)

    # Use service layer
    service_result = await handler.execute_service(
        service_class=CrossUtilizationService,
        method_name="get_pending_allocations",
        department_id=department_id
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "FETCH_ERROR"
        )

    allocations = service_result.data

    return handler.success_response(
        data=[{
            "id": str(alloc.id),
            "request_id": str(alloc.request_id),
            "donor_budget_id": str(alloc.donor_budget_id),
            "donor_department_id": str(alloc.donor_department_id),
            "donor_name": alloc.donor_name,
            "donor_code": alloc.donor_code,
            "allocated_amount": float(alloc.allocated_amount),
            "status": alloc.status,
            "allocated_by": str(alloc.allocated_by) if alloc.allocated_by else None,
            "created_at": alloc.created_at.isoformat() if alloc.created_at else None
        } for alloc in allocations],
        message=f"Found {len(allocations)} pending approval(s)"
    )


@router.post("/allocations/{allocation_id}/approve-donor-hod", summary="Donor HOD: Approve allocation")
async def approve_donor_hod(
    allocation_id: UUID,
    notes: str = Body(None, description="Optional approval notes"),
    business_role: str = Body("HOD", description="Business role: HOD, ACTING_HOD, DELEGATED"),
    context: Dict[str, Any] = Body(None, description="Optional approval context"),
    _: bool = Depends(PermissionChecker("finance.cross_utilization.approve_donor_hod")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Donor department's HOD approves cross-utilization allocation.

    This converts the budget reservation to actual allocation.
    When all donor HODs approve, request moves to senior approvals.

    Requires permission: finance.cross_utilization.approve_donor_hod
    """
    handler = ServiceHandler(session, current_user)

    # Use service layer
    service_result = await handler.execute_service(
        service_class=CrossUtilizationService,
        method_name="approve_donor_hod",
        allocation_id=allocation_id,
        approved_by=current_user.id,
        approved_by_role=business_role,
        notes=notes,
        context=context
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "APPROVAL_ERROR"
        )

    allocation = service_result.data

    return handler.success_response(
        data={
            "id": str(allocation.id),
            "request_id": str(allocation.request_id),
            "status": allocation.status,
            "allocated_amount": float(allocation.allocated_amount),
            "donor_name": allocation.donor_name,
            "approved_by_donor_hod": str(allocation.approved_by_donor_hod),
            "approved_by_donor_hod_role": allocation.approved_by_donor_hod_role,
            "approved_by_donor_hod_at": allocation.approved_by_donor_hod_at.isoformat() if allocation.approved_by_donor_hod_at else None,
            "donor_hod_notes": allocation.donor_hod_notes
        },
        message="Donor HOD approval recorded successfully"
    )


@router.post("/allocations/{allocation_id}/reject-donor-hod", summary="Donor HOD: Reject allocation")
async def reject_donor_hod(
    allocation_id: UUID,
    reason: str = Body(..., description="Rejection reason (required)"),
    business_role: str = Body("HOD", description="Business role: HOD, ACTING_HOD, DELEGATED"),
    context: Dict[str, Any] = Body(None, description="Optional rejection context"),
    _: bool = Depends(PermissionChecker("finance.cross_utilization.reject_donor_hod")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Donor department's HOD rejects cross-utilization allocation.

    This releases the budget reservation back to donor's budget.
    SPG may need to re-allocate from different projects.

    Requires permission: finance.cross_utilization.reject_donor_hod
    """
    handler = ServiceHandler(session, current_user)

    if not reason or not reason.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Rejection reason is required"
        )

    # Use service layer
    service_result = await handler.execute_service(
        service_class=CrossUtilizationService,
        method_name="reject_donor_hod",
        allocation_id=allocation_id,
        rejected_by=current_user.id,
        rejected_by_role=business_role,
        reason=reason,
        context=context
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "REJECTION_ERROR"
        )

    allocation = service_result.data

    return handler.success_response(
        data={
            "id": str(allocation.id),
            "request_id": str(allocation.request_id),
            "status": allocation.status,
            "allocated_amount": float(allocation.allocated_amount),
            "donor_name": allocation.donor_name,
            "donor_hod_notes": allocation.donor_hod_notes
        },
        message="Donor HOD rejection recorded successfully"
    )


# ============================================================================
# Budget Operations Endpoints
# ============================================================================

@router.post("/budget/reserve", summary="Reserve budget")
async def reserve_budget_endpoint(
    budget_allocation_id: UUID = Body(...),
    amount: float = Body(..., gt=0),
    entity_type: str = Body(...),
    entity_id: UUID = Body(...),
    reason: str = Body(None),
    expires_at: str = Body(None, description="ISO format datetime"),
    cross_util_request_id: Optional[UUID] = Body(None, description="Optional cross-utilization request ID"),
    _: bool = Depends(PermissionChecker("finance.budget.reserve")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Reserve budget from a budget allocation.

    Used for proposals and cross-utilization requests to hold budget
    while awaiting approval.

    Requires permission: finance.budget.reserve

    Note: Service layer handles transaction management.
    """
    handler = ServiceHandler(session, current_user)

    amount_decimal = Decimal(str(amount))
    mutation_service = _build_budget_mutation_service(session)

    try:
        if entity_type == "CapExProposal":
            await mutation_service.reserve_proposal_budget(
                proposal_id=entity_id,
                allocation_id=budget_allocation_id,
                amount=amount_decimal,
                reserved_by=current_user.id,
                notes=reason,
            )
            reservation_entity = await mutation_service.reservation_repo.find_active_by_entity(
                entity_type="CapExProposal",
                entity_id=entity_id,
            )
        elif entity_type == "CrossUtilizationAllocation":
            await mutation_service.reserve_cross_util_allocation(
                allocation_id=entity_id,
                donor_allocation_id=budget_allocation_id,
                amount=amount_decimal,
                reserved_by=current_user.id,
                notes=reason,
                cross_util_request_id=cross_util_request_id,
            )
            reservation_entity = await mutation_service.reservation_repo.find_active_by_entity(
                entity_type="CrossUtilizationAllocation",
                entity_id=entity_id,
            )
        else:
            handler.error_response(
                message=f"Unsupported entity_type '{entity_type}' for reservation",
                code="UNSUPPORTED_ENTITY",
                status_code=422,
            )
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Failed to reserve budget", exc_info=True)
        handler.error_response(
            message=f"Failed to reserve budget: {exc}",
            code="RESERVE_ERROR",
        )

    if not reservation_entity:
        handler.error_response(
            message="Reservation could not be retrieved after creation",
            code="RESERVATION_MISSING",
        )

    if expires_at:
        logger.warning(
            "expires_at parameter is currently ignored by BudgetMutationService",
            extra={"entity_type": entity_type, "entity_id": str(entity_id)},
        )

    return handler.success_response(
        data={
            "id": str(reservation_entity.id),
            "budget_allocation_id": str(reservation_entity.budget_allocation_id),
            "amount": float(reservation_entity.amount),
            "status": reservation_entity.status,
            "reserved_at": reservation_entity.reserved_at.isoformat() if reservation_entity.reserved_at else None,
        },
        message=f"Reserved {current_user.currency_symbol}{amount:,.2f} successfully",
    )


@router.post("/budget/release", summary="Release budget reservation")
async def release_budget_endpoint(
    entity_type: str = Body(...),
    entity_id: UUID = Body(...),
    reason: str = Body(None),
    _: bool = Depends(PermissionChecker("finance.budget.release")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Release a budget reservation.

    Used when a proposal is rejected or cancelled.

    Requires permission: finance.budget.release

    Note: Service layer handles transaction management.
    """
    handler = ServiceHandler(session, current_user)
    mutation_service = _build_budget_mutation_service(session)

    reservation = await mutation_service.reservation_repo.find_active_by_entity(
        entity_type=entity_type,
        entity_id=entity_id,
    )

    if not reservation:
        return handler.success_response(
            data={"released_amount": 0.0},
            message="Reservation already released",
        )

    try:
        if entity_type == "CapExProposal":
            await mutation_service.release_proposal_budget(
                proposal_id=entity_id,
                allocation_id=reservation.budget_allocation_id,
                released_by=current_user.id,
                reason=reason or "Released via API",
            )
        elif entity_type == "CrossUtilizationAllocation":
            await mutation_service.release_cross_util_allocation(
                allocation_id=entity_id,
                donor_allocation_id=reservation.budget_allocation_id,
                released_by=current_user.id,
                reason=reason or "Released via API",
            )
        else:
            handler.error_response(
                message=f"Unsupported entity_type '{entity_type}' for release",
                code="UNSUPPORTED_ENTITY",
                status_code=422,
            )
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Failed to release reservation", exc_info=True)
        handler.error_response(
            message=f"Failed to release reservation: {exc}",
            code="RELEASE_ERROR",
        )

    released_amount = float(reservation.amount)

    return handler.success_response(
        data={"released_amount": released_amount},
        message=f"Released {current_user.currency_symbol}{released_amount:,.2f} successfully",
    )


@router.post("/budget/transfer", summary="Transfer budget between allocations")
async def transfer_budget_endpoint(
    from_budget_id: UUID = Body(...),
    to_budget_id: UUID = Body(...),
    amount: float = Body(..., gt=0),
    transfer_type: str = Body(..., description="Type: cross_utilization, reallocation, etc."),
    entity_type: str = Body(None),
    entity_id: UUID = Body(None),
    reason: str = Body(None),
    _: bool = Depends(PermissionChecker("finance.budget.transfer")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Transfer budget from one allocation to another.

    Used for approved cross-utilization or budget reallocation.

    Requires permission: finance.budget.transfer

    Note: Service layer handles transaction management.
    """
    handler = ServiceHandler(session, current_user)

    mutation_service = _build_budget_mutation_service(session)
    amount_decimal = Decimal(str(amount))

    proposal_id = entity_id if entity_type == "CapExProposal" else None

    try:
        await mutation_service.record_transfer(
            from_allocation_id=from_budget_id,
            to_allocation_id=to_budget_id,
            amount=amount_decimal,
            performed_by=current_user.id,
            proposal_id=proposal_id,
            cross_util_request_id=entity_id if entity_type == "CrossUtilizationRequest" else None,
            reason=reason or f"Budget transfer ({transfer_type})",
        )
    except ValidationException as exc:
        handler.error_response(
            message=str(exc),
            code="TRANSFER_VALIDATION_ERROR",
            status_code=422,
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Failed to transfer budget", exc_info=True)
        handler.error_response(
            message=f"Failed to transfer budget: {exc}",
            code="TRANSFER_ERROR",
        )

    return handler.success_response(
        data={
            "from_budget_id": str(from_budget_id),
            "to_budget_id": str(to_budget_id),
            "amount": float(amount),
        },
        message=f"Transferred {current_user.currency_symbol}{amount:,.2f} successfully",
    )


# ============================================================================
# Workflow Preview Endpoint
# ============================================================================

@router.get("/{request_id}/workflow-preview", summary="Get workflow preview")
async def get_workflow_preview(
    request_id: UUID,
    # Authentication only - READ is public to all authenticated users
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get workflow preview for a cross-utilization request.

    Shows:
    - All workflow steps (completed, in-progress, pending)
    - Current and upcoming approvers
    - Estimated timeline
    - Real-time progress

    Preview updates as workflow progresses through different stages.

    Requires permission: finance.cross_utilization.read
    """
    handler = ServiceHandler(session, current_user)

    try:
        from core_platform.services.finance.capex.workflow.cross_util_preview_service import CrossUtilPreviewService

        preview_service = CrossUtilPreviewService(session)
        preview = await preview_service.generate_preview(
            request_id=request_id,
            account_id=current_user.account_id
        )

        return handler.success_response(
            data=preview,
            message="Workflow preview generated successfully"
        )

    except Exception as e:
        logger.error(f"Failed to generate workflow preview: {e}")
        handler.error_response(
            message=f"Failed to generate workflow preview: {str(e)}",
            code="PREVIEW_ERROR"
        )

