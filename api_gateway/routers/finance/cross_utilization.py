"""
Cross-Utilization Router - Clean Architecture

Budget reallocation API with full audit trail, logging, and permissions.
"""

import logging
from typing import Dict, Any, List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import get_current_user, CurrentUser
from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.middleware.authorization import PermissionChecker
from core_platform.db.async_session import get_async_session
from api_gateway.mappers.finance import CrossUtilizationMapper
from core_platform.services.finance.cross_utilization_service import CrossUtilizationService
from api_gateway.contracts.v1.finance.cross_utilization import (
    CrossUtilizationRequestCreate,
    CrossUtilizationAllocateRequest,
    CrossUtilizationUpdateRequest,
    CrossUtilizationFilters,
    CrossUtilizationRequestResponse,
    CrossUtilizationRequestListResponse
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/cross-utilization", tags=["Cross-Utilization"])


# ============================================================================
# Helper Functions
# ============================================================================

def transform_request_to_response(request: Any) -> CrossUtilizationRequestResponse:
    """Transform request entity to response."""
    return CrossUtilizationMapper.request_to_response(request)


def transform_requests_to_list(requests: List[Any]) -> List[CrossUtilizationRequestResponse]:
    """Transform multiple request entities to response list."""
    return CrossUtilizationMapper.requests_to_list_response(requests)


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

    response = transform_request_to_response(service_result.data)
    return handler.success_response(
        data=response.model_dump(mode='json'),
        message="Cross-utilization request created successfully"
    )


@router.get("/{request_id}", summary="Get cross-utilization request")
async def get_request(
    request_id: UUID,
    _: bool = Depends(PermissionChecker("finance.cross_utilization.read")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get cross-utilization request by ID.

    Requires permission: finance.cross_utilization.read
    """
    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=CrossUtilizationService,
        method_name="get_request_with_allocations",
        request_id=request_id
    )

    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "GET_ERROR"
        )

    # service_result.data is a tuple (request, allocations)
    request_entity, _ = service_result.data
    response = transform_request_to_response(request_entity)

    return handler.success_response(
        data=response.model_dump(mode='json'),
        message="Request retrieved successfully"
    )


@router.get("/by-proposal/{proposal_id}", summary="Get cross-utilization request by proposal ID")
async def get_request_by_proposal(
    proposal_id: UUID,
    _: bool = Depends(PermissionChecker("finance.cross_utilization.read")),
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
    from core_platform.entities.finance.cross_utilization_request import CrossUtilizationRequest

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

    response = transform_request_to_response(request_entity)

    return handler.success_response(
        data=response.model_dump(mode='json'),
        message="Request retrieved successfully"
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
    
    Creates CrossUtilizationAllocation records linking to projects.
    Updates CrossUtilizationRequest.total_allocated.
    
    If total_allocated >= requested_amount: Triggers SPG auto-completion.
    
    Requires permission: finance.cross_utilization.allocate
    """
    handler = ServiceHandler(session, current_user)
    
    from core_platform.entities.finance.cross_utilization_request import CrossUtilizationRequest
    from core_platform.entities.finance.cross_utilization_allocation import CrossUtilizationAllocation
    from core_platform.repositories.finance import CrossUtilizationRequestRepository
    from decimal import Decimal
    from uuid import uuid4
    
    repo = CrossUtilizationRequestRepository(session)
    
    # Get the request
    request_entity = await repo.get_by_id(request_id)
    if not request_entity:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cross-utilization request not found"
        )
    
    # Validate allocations
    if not allocations or len(allocations) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one allocation is required"
        )
    
    # Create allocation records
    total_allocated = Decimal("0.00")
    created_allocations = []
    
    for alloc_data in allocations:
        aop_project_id = alloc_data.get('aop_project_id')
        allocated_amount = Decimal(str(alloc_data.get('allocated_amount', 0)))
        
        if not aop_project_id or allocated_amount <= 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid allocation data"
            )
        
        # For demo: Use aop_project_id as donor_budget_id
        # In production, you'd lookup the actual BudgetAllocation entity
        allocation = CrossUtilizationAllocation(
            id=uuid4(),
            account_id=current_user.account_id,
            request_id=request_id,
            donor_budget_id=aop_project_id,  # Simplified for demo
            allocated_amount=allocated_amount,
            status='pending',
            allocated_by=current_user.id,
            donor_name=f"AOP Project",  # Could fetch actual name
            donor_code=str(aop_project_id)[:8]
        )
        
        session.add(allocation)
        created_allocations.append(allocation)
        total_allocated += allocated_amount
    
    # Update request total
    request_entity.total_allocated = total_allocated
    
    await session.flush()
    await session.commit()
    
    # Check if SPG should auto-complete
    should_auto_complete_spg = total_allocated >= request_entity.requested_amount
    
    return handler.success_response(
        data={
            "request_id": str(request_id),
            "total_allocated": float(total_allocated),
            "requested_amount": float(request_entity.requested_amount),
            "allocations_count": len(created_allocations),
            "should_auto_complete_spg": should_auto_complete_spg,
            "shortfall": float(max(Decimal("0"), request_entity.requested_amount - total_allocated))
        },
        message=f"Allocated ₹{total_allocated:,.2f} from {len(created_allocations)} project(s)"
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
    response = transform_request_to_response(request_entity)

    return handler.success_response(
        data=response.model_dump(mode='json'),
        message=f"Allocated ₹{request_entity.total_allocated:,.0f} from {len(allocations_data)} sources"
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
        method_name="apply_budget_transfer",
        request_id=request_id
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
    response = transform_request_to_response(request_entity)

    return handler.success_response(
        data=response.model_dump(mode='json'),
        message="Budget transfer completed successfully"
    )


@router.get("", summary="List cross-utilization requests")
async def list_requests(
    filters: CrossUtilizationFilters = Depends(),
    _: bool = Depends(PermissionChecker("finance.cross_utilization.read")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    List cross-utilization requests with pagination and filters.

    Requires permission: finance.cross_utilization.read
    """
    handler = ServiceHandler(session, current_user)

    # For now, use repository directly (can wrap in service later)
    from core_platform.repositories.finance import CrossUtilizationRequestRepository

    repo = CrossUtilizationRequestRepository(session)

    # Apply filters
    # Note: workspace_id can be None for account-level cross-utilization requests
    workspace_id = filters.workspace_id or current_user.workspace_id

    if filters.playbook_id:
        requests = await repo.list_by_playbook(
            playbook_id=filters.playbook_id,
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
    items = transform_requests_to_list(paginated_requests)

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
    await session.commit()

    return handler.success_response(
        data={"id": str(request_id)},
        message="Request deleted successfully"
    )

