"""
Approval Matrix API Router (Simplified)

Endpoints for managing approval matrices with JSON levels.
Uses path-based routing with playbook slugs.
"""

from typing import Optional, Dict, Any
from uuid import UUID
from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.contracts.v1.finance.capex.approval_matrix import (
    ApprovalMatrixCreateRequest,
    ApprovalMatrixUpdateRequest,
    ApprovalMatrixResponse,
    ApprovalMatrixListResponse,
    ApprovalMatrixFilters,
    ResolveApprovalMatrixRequest,
    ResolveApprovalMatrixResponse
)
from api_gateway.mappers.finance.capex.approval_matrix import ApprovalMatrixMapper
from api_gateway.dependencies.auth import CurrentUser, get_current_user
from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.dependencies.context_resolver import resolve_context, ResolvedContext
from api_gateway.middleware.authorization import PermissionChecker
from core_platform.db.async_session import get_async_session
from core_platform.repositories.finance.capex.approval_matrix_repository import ApprovalMatrixRepository
from core_platform.repositories.core.business_role import BusinessRoleRepository
from core_platform.services.finance.capex.approval_matrix_service import ApprovalMatrixService

router = APIRouter(prefix="/playbooks/{playbook_slug}/approval-matrices", tags=["Approval Matrices"])


# ========== Approval Matrix Endpoints ==========

@router.post("", status_code=201)
async def create_matrix(
    request: ApprovalMatrixCreateRequest,
    ctx: ResolvedContext = Depends(resolve_context),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    _: bool = Depends(PermissionChecker("finance.approval_matrix.create")),
) -> Dict[str, Any]:
    """
    Create a new approval matrix with JSON approval levels.

    Uses path-based routing: /playbooks/{playbook_slug}/approval-matrices
    Playbook and workspace context automatically resolved from URL.

    Requires: finance.approval_matrix.create permission

    Example:
    ```json
    {
      "name": "5-10L Budgeted",
      "conditions": {"amount_min": 500001, "amount_max": 1000000},
      "approval_levels": [
        {"level": 1, "business_role_code": "GM", "sla_hours": 24},
        {"level": 2, "business_role_code": "VP", "sla_hours": 48}
      ],
      "priority": 50
    }
    ```
    """
    handler = ServiceHandler(session, current_user)

    # Initialize service
    matrix_repo = ApprovalMatrixRepository(session)
    business_role_repo = BusinessRoleRepository(session)
    service = ApprovalMatrixService(matrix_repo, business_role_repo)

    # Convert approval_levels to dict format
    levels_data = [level.model_dump() for level in request.approval_levels]

    result = await service.create_matrix(
        account_id=current_user.account_id,
        name=request.name,
        conditions=request.conditions,
        approval_levels=levels_data,
        priority=request.priority,
        workspace_id=ctx.workspace_id,  # From resolved context
        playbook_id=ctx.playbook_id,    # From resolved context
        description=request.description,
        current_user_id=current_user.id
    )

    if not result.success:
        if result.status == "CONFLICT":
            raise HTTPException(status_code=409, detail=result.message)
        raise HTTPException(status_code=400, detail=result.message)

    response_data = ApprovalMatrixMapper.matrix_to_response(result.data).model_dump(mode='json')

    return handler.success_response(
        data=response_data,
        message=result.message
    )


@router.get("")
async def list_matrices(
    ctx: ResolvedContext = Depends(resolve_context),
    is_active: Optional[bool] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=1000),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    _: bool = Depends(PermissionChecker("finance.approval_matrix.read")),
) -> Dict[str, Any]:
    """
    List all approval matrices for the account.

    Uses path-based routing: /playbooks/{playbook_slug}/approval-matrices
    Playbook and workspace context automatically resolved from URL.

    Requires: finance.approval_matrix.read permission

    Query params:
    - is_active: Filter by active status
    - page: Page number (default 1)
    - page_size: Items per page (default 100)
    """
    handler = ServiceHandler(session, current_user)

    # Initialize service
    matrix_repo = ApprovalMatrixRepository(session)
    business_role_repo = BusinessRoleRepository(session)
    service = ApprovalMatrixService(matrix_repo, business_role_repo)

    result = await service.list_matrices(
        account_id=current_user.account_id,
        workspace_id=ctx.workspace_id,  # From resolved context
        playbook_id=ctx.playbook_id,    # From resolved context
        active_only=is_active if is_active is not None else True
    )

    if not result.success:
        raise HTTPException(status_code=400, detail=result.message)

    matrices = result.data
    total = len(matrices)

    # Transform to response dicts
    items = [ApprovalMatrixMapper.matrix_to_response(m).model_dump(mode='json') for m in matrices]

    # Calculate pagination
    total_pages = (total + page_size - 1) // page_size if total > 0 else 1

    return handler.success_response(
        data=items,
        message=f"Retrieved {len(items)} approval matrices",
        meta={
            "pagination": {
                "page": page,
                "page_size": page_size,
                "total": total,
                "total_pages": total_pages,
                "has_next": page < total_pages,
                "has_prev": page > 1
            },
            "filters_applied": {
                "is_active": is_active
            }
        }
    )


@router.get("/{matrix_id}")
async def get_matrix(
    matrix_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    _: bool = Depends(PermissionChecker("finance.approval_matrix.read")),
) -> Dict[str, Any]:
    """
    Get a specific approval matrix by ID.

    Requires: finance.approval_matrix.read permission
    """
    handler = ServiceHandler(session, current_user)
    matrix_repo = ApprovalMatrixRepository(session)

    matrix = await matrix_repo.get_by_id(matrix_id)

    if not matrix:
        raise HTTPException(status_code=404, detail=f"Approval matrix {matrix_id} not found")

    # Verify account access
    if matrix.account_id != current_user.account_id:
        raise HTTPException(status_code=403, detail="Access denied")

    response_data = ApprovalMatrixMapper.matrix_to_response(matrix).model_dump(mode='json')

    return handler.success_response(
        data=response_data,
        message="Approval matrix retrieved successfully"
    )


@router.put("/{matrix_id}")
async def update_matrix(
    matrix_id: UUID,
    request: ApprovalMatrixUpdateRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    _: bool = Depends(PermissionChecker("finance.approval_matrix.update")),
) -> Dict[str, Any]:
    """
    Update an approval matrix.

    Requires: finance.approval_matrix.update permission
    """
    handler = ServiceHandler(session, current_user)

    # Initialize service
    matrix_repo = ApprovalMatrixRepository(session)
    business_role_repo = BusinessRoleRepository(session)
    service = ApprovalMatrixService(matrix_repo, business_role_repo)

    # Build update data
    update_data = request.model_dump(exclude_unset=True)

    # Convert approval_levels if present
    if 'approval_levels' in update_data and update_data['approval_levels']:
        update_data['approval_levels'] = [
            level.model_dump() if hasattr(level, 'model_dump') else level
            for level in update_data['approval_levels']
        ]

    result = await service.update_matrix(
        matrix_id=matrix_id,
        update_data=update_data,
        current_user_id=current_user.id
    )

    if not result.success:
        if result.status == "NOT_FOUND":
            raise HTTPException(status_code=404, detail=result.message)
        raise HTTPException(status_code=400, detail=result.message)

    response_data = ApprovalMatrixMapper.matrix_to_response(result.data).model_dump(mode='json')

    return handler.success_response(
        data=response_data,
        message=result.message
    )


@router.delete("/{matrix_id}")
async def delete_matrix(
    matrix_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    _: bool = Depends(PermissionChecker("finance.approval_matrix.delete")),
) -> Dict[str, Any]:
    """
    Soft delete an approval matrix.

    Requires: finance.approval_matrix.delete permission
    """
    handler = ServiceHandler(session, current_user)

    # Initialize service
    matrix_repo = ApprovalMatrixRepository(session)
    business_role_repo = BusinessRoleRepository(session)
    service = ApprovalMatrixService(matrix_repo, business_role_repo)

    result = await service.delete_matrix(
        matrix_id=matrix_id,
        current_user_id=current_user.id
    )

    if not result.success:
        if result.status == "NOT_FOUND":
            raise HTTPException(status_code=404, detail=result.message)
        raise HTTPException(status_code=400, detail=result.message)

    return handler.success_response(
        data=None,
        message=result.message
    )


# ========== Resolution Endpoint ==========

@router.post("/resolve")
async def resolve_matrix(
    request: ResolveApprovalMatrixRequest,
    ctx: ResolvedContext = Depends(resolve_context),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    _: bool = Depends(PermissionChecker("finance.approval_matrix.read")),
) -> Dict[str, Any]:
    """
    Resolve which approval matrix matches the given proposal conditions.

    Uses path-based routing: /playbooks/{playbook_slug}/approval-matrices/resolve
    Playbook and workspace context automatically resolved from URL.

    Requires: finance.approval_matrix.read permission

    This is used during proposal submission to determine the approval flow.
    """
    handler = ServiceHandler(session, current_user)

    # Initialize service
    matrix_repo = ApprovalMatrixRepository(session)
    business_role_repo = BusinessRoleRepository(session)
    service = ApprovalMatrixService(matrix_repo, business_role_repo)

    result = await service.resolve_approval_matrix_for_proposal(
        account_id=current_user.account_id,
        amount=float(request.amount),
        category=request.category or "general",
        workspace_id=ctx.workspace_id,  # From resolved context
        playbook_id=ctx.playbook_id,    # From resolved context
        is_budgeted=request.is_budgeted,
        department_id=request.department_id,
        urgency=request.urgency
    )

    if not result.success:
        if result.status == "NOT_FOUND":
            return handler.success_response(
                data={
                    "matrix": None,
                    "message": result.message
                },
                message=result.message
            )
        raise HTTPException(status_code=400, detail=result.message)

    matrix_data = ApprovalMatrixMapper.matrix_to_response(result.data).model_dump(mode='json')

    return handler.success_response(
        data={
            "matrix": matrix_data,
            "message": result.message
        },
        message=result.message
    )
