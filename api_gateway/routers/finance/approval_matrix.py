"""
Approval Matrix API Router

Endpoints for managing approval matrices, chains, and levels.
"""

from typing import Optional, List
from uuid import UUID
from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.contracts.v1.finance.approval_matrix import (
    ApprovalChainCreateRequest,
    ApprovalChainUpdateRequest,
    ApprovalChainResponse,
    ApprovalChainListResponse,
    ApprovalMatrixCreateRequest,
    ApprovalMatrixUpdateRequest,
    ApprovalMatrixResponse,
    ApprovalMatrixListResponse,
    ApprovalMatrixFilters,
    ResolveApprovalChainRequest,
    ResolveApprovalChainResponse
)
from api_gateway.mappers.finance.approval_matrix import ApprovalMatrixMapper
from api_gateway.dependencies.auth import CurrentUser, get_current_user
from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.middleware.authorization import PermissionChecker
from core_platform.db.async_session import get_async_session
from core_platform.services.finance.approval_matrix_service import ApprovalMatrixService
from core_platform.exceptions import ResourceNotFoundException

router = APIRouter(prefix="/approval-matrices", tags=["Approval Matrices"])


# ========== Approval Chain Endpoints ==========

@router.post("/chains", response_model=ApprovalChainResponse, status_code=201)
async def create_chain(
    request: ApprovalChainCreateRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    _: bool = Depends(PermissionChecker("finance.approval_matrix.create")),
):
    """
    Create a new approval chain with levels.

    Requires: finance.approval_matrix.create permission
    """
    service = ApprovalMatrixService(session)

    # Convert level requests to dict
    levels_data = [level.model_dump() for level in request.levels]

    result = await service.create_chain_with_levels(
        account_id=current_user.account_id,
        name=request.name,
        levels=levels_data,
        description=request.description,
        current_user_id=current_user.id
    )

    if not result.success:
        if result.status == "CONFLICT":
            raise HTTPException(status_code=409, detail=result.message)
        raise HTTPException(status_code=400, detail=result.message)

    return ApprovalMatrixMapper.chain_to_response(result.data)


@router.get("/chains")
async def list_chains(
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    _: bool = Depends(PermissionChecker("finance.approval_matrix.read")),
):
    """
    List all approval chains for the account.

    Requires: finance.approval_matrix.read permission
    """
    handler = ServiceHandler(session, current_user)
    service = ApprovalMatrixService(session)

    chains = await service.chain_repo.find_by_account(
        account_id=current_user.account_id,
        active_only=True
    )

    response_data = ApprovalChainListResponse(
        items=ApprovalMatrixMapper.chains_to_list_response(chains),
        total=len(chains)
    )

    return handler.success_response(
        data=response_data.model_dump(mode='json'),
        message=f"Retrieved {len(chains)} approval chains"
    )


@router.get("/chains/{chain_id}", response_model=ApprovalChainResponse)
async def get_chain(
    chain_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    _: bool = Depends(PermissionChecker("finance.approval_matrix.read")),
):
    """
    Get a specific approval chain with levels.

    Requires: finance.approval_matrix.read permission
    """
    service = ApprovalMatrixService(session)

    chain = await service.get_approval_chain_with_levels(chain_id)
    if not chain:
        raise ResourceNotFoundException(f"Approval chain {chain_id} not found")

    return ApprovalMatrixMapper.chain_to_response(chain)


@router.put("/chains/{chain_id}", response_model=ApprovalChainResponse)
async def update_chain(
    chain_id: UUID,
    request: ApprovalChainUpdateRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    _: bool = Depends(PermissionChecker("finance.approval_matrix.update")),
):
    """
    Update an approval chain (metadata only, not levels).

    Requires: finance.approval_matrix.update permission
    """
    service = ApprovalMatrixService(session)

    chain = await service.chain_repo.get_by_id(chain_id)
    if not chain:
        raise ResourceNotFoundException(f"Approval chain {chain_id} not found")

    # Update fields
    update_data = request.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(chain, field, value)

    chain.updated_by = current_user.id

    updated = await service.chain_repo.update(chain)
    return ApprovalMatrixMapper.chain_to_response(updated)


@router.delete("/chains/{chain_id}", status_code=204)
async def delete_chain(
    chain_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    _: bool = Depends(PermissionChecker("finance.approval_matrix.delete")),
):
    """
    Delete an approval chain (fails if used by active matrices).

    Requires: finance.approval_matrix.delete permission
    """
    service = ApprovalMatrixService(session)
    result = await service.delete_chain(chain_id, current_user_id=current_user.id)

    if not result.success:
        if result.status == "NOT_FOUND":
            raise HTTPException(status_code=404, detail=result.message)
        if result.status == "CONFLICT":
            raise HTTPException(status_code=409, detail=result.message)
        raise HTTPException(status_code=400, detail=result.message)


# ========== Approval Matrix Endpoints ==========

@router.post("", response_model=ApprovalMatrixResponse, status_code=201)
async def create_matrix(
    request: ApprovalMatrixCreateRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    _: bool = Depends(PermissionChecker("finance.approval_matrix.create")),
):
    """
    Create a new approval matrix.

    Requires: finance.approval_matrix.create permission
    """
    service = ApprovalMatrixService(session)

    result = await service.create_matrix(
        account_id=current_user.account_id,
        name=request.name,
        conditions=request.conditions,
        approval_chain_id=request.approval_chain_id,
        priority=request.priority,
        workspace_id=request.workspace_id,
        playbook_id=request.playbook_id,
        description=request.description,
        current_user_id=current_user.id
    )

    if not result.success:
        if result.status == "NOT_FOUND":
            raise HTTPException(status_code=404, detail=result.message)
        raise HTTPException(status_code=400, detail=result.message)

    return ApprovalMatrixMapper.matrix_to_response(result.data)


@router.get("")
async def list_matrices(
    workspace_id: Optional[UUID] = Query(None, description="Workspace ID filter"),
    playbook_id: Optional[UUID] = Query(None, description="Playbook ID filter"),
    is_active: Optional[bool] = Query(None, description="Active status filter"),
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=1000),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    _: bool = Depends(PermissionChecker("finance.approval_matrix.read")),
):
    """
    List approval matrices with filters.

    Requires: finance.approval_matrix.read permission
    """
    # Validate optional playbook_id filter
    if playbook_id:
        from api_gateway.validators.playbook_validator import validate_playbook
        await validate_playbook(
            playbook_id=playbook_id,
            account_id=current_user.account_id,
            session=session,
            require_active=False  # Allow filtering by inactive playbooks
        )
    
    handler = ServiceHandler(session, current_user)
    service = ApprovalMatrixService(session)

    result = await service.list_matrices(
        account_id=current_user.account_id,
        workspace_id=workspace_id,
        playbook_id=playbook_id,
        active_only=is_active if is_active is not None else True
    )

    if not result.success:
        raise HTTPException(status_code=400, detail=result.message)

    matrices = result.data

    # Apply pagination
    total = len(matrices)
    start = (page - 1) * page_size
    end = start + page_size
    paginated = matrices[start:end]

    response_data = ApprovalMatrixListResponse(
        items=ApprovalMatrixMapper.matrices_to_list_response(paginated),
        total=total,
        page=page,
        page_size=page_size
    )

    return handler.success_response(
        data=response_data.model_dump(mode='json'),
        message=f"Retrieved {len(paginated)} of {total} approval matrices"
    )


@router.get("/{matrix_id}", response_model=ApprovalMatrixResponse)
async def get_matrix(
    matrix_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    _: bool = Depends(PermissionChecker("finance.approval_matrix.read")),
):
    """
    Get a specific approval matrix with chain and levels.

    Requires: finance.approval_matrix.read permission
    """
    service = ApprovalMatrixService(session)

    matrix = await service.matrix_repo.get_by_id(matrix_id)
    if not matrix:
        raise ResourceNotFoundException(f"Approval matrix {matrix_id} not found")

    return ApprovalMatrixMapper.matrix_to_response(matrix)


@router.put("/{matrix_id}", response_model=ApprovalMatrixResponse)
async def update_matrix(
    matrix_id: UUID,
    request: ApprovalMatrixUpdateRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    _: bool = Depends(PermissionChecker("finance.approval_matrix.update")),
):
    """
    Update an approval matrix.

    Requires: finance.approval_matrix.update permission
    """
    service = ApprovalMatrixService(session)

    update_data = request.model_dump(exclude_unset=True)
    result = await service.update_matrix(
        matrix_id=matrix_id,
        update_data=update_data,
        current_user_id=current_user.id
    )

    if not result.success:
        if result.status == "NOT_FOUND":
            raise HTTPException(status_code=404, detail=result.message)
        raise HTTPException(status_code=400, detail=result.message)

    return ApprovalMatrixMapper.matrix_to_response(result.data)


@router.delete("/{matrix_id}", status_code=204)
async def delete_matrix(
    matrix_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    _: bool = Depends(PermissionChecker("finance.approval_matrix.delete")),
):
    """
    Delete an approval matrix.

    Requires: finance.approval_matrix.delete permission
    """
    service = ApprovalMatrixService(session)
    result = await service.delete_matrix(matrix_id, current_user_id=current_user.id)

    if not result.success:
        if result.status == "NOT_FOUND":
            raise HTTPException(status_code=404, detail=result.message)
        raise HTTPException(status_code=400, detail=result.message)


# ========== Resolution Endpoint ==========

@router.post("/resolve", response_model=ResolveApprovalChainResponse)
async def resolve_approval_chain(
    request: ResolveApprovalChainRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    _: bool = Depends(PermissionChecker("finance.approval_matrix.read")),
):
    """
    Resolve the correct approval chain for a proposal.

    This is the main API used by proposal workflows to determine approvers.

    Requires: finance.approval_matrix.read permission
    """
    service = ApprovalMatrixService(session)

    result = await service.resolve_approval_chain(
        account_id=current_user.account_id,
        amount=request.amount,
        is_budgeted=request.is_budgeted,
        workspace_id=request.workspace_id,
        playbook_id=request.playbook_id,
        category=request.category,
        department_id=request.department_id,
        urgency=request.urgency
    )

    if not result.success:
        raise HTTPException(status_code=400, detail=result.message)

    chain = result.data

    if not chain:
        return ResolveApprovalChainResponse(
            chain=None,
            matched_matrix=None,
            message="No matching approval matrix found. Using default approval process."
        )

    # Find the matrix that was matched (for debugging/transparency)
    matrices_result = await service.list_matrices(
        account_id=current_user.account_id,
        workspace_id=request.workspace_id,
        playbook_id=request.playbook_id
    )

    matched_matrix = None
    if matrices_result.success:
        for matrix in matrices_result.data:
            if matrix.approval_chain_id == chain.id:
                matched_matrix = matrix
                break

    return ResolveApprovalChainResponse(
        chain=ApprovalMatrixMapper.chain_to_response(chain),
        matched_matrix=ApprovalMatrixMapper.matrix_to_response(matched_matrix) if matched_matrix else None,
        message=f"Matched: {matched_matrix.name}" if matched_matrix else "Resolved to chain"
    )

