"""
Approval Threshold API Router

Endpoints for managing approval threshold configurations.
"""

from typing import List, Optional
from uuid import UUID
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.contracts.v1.finance.approval_threshold import (
    ApprovalThresholdCreateRequest,
    ApprovalThresholdUpdateRequest,
    ApprovalThresholdResponse,
    ApprovalThresholdListResponse,
    ApprovalThresholdFilters,
)
from api_gateway.mappers.finance.approval_threshold import ApprovalThresholdMapper
from api_gateway.dependencies.auth import CurrentUser, get_current_user
from api_gateway.middleware.authorization import PermissionChecker
from core_platform.db.async_session import get_async_session
from core_platform.entities.finance.capex.approval_threshold import ApprovalThreshold
from core_platform.repositories.finance.approval_threshold_repository import ApprovalThresholdRepository
from core_platform.exceptions import ResourceNotFoundException

router = APIRouter(prefix="/approval-thresholds", tags=["Approval Thresholds"])


@router.post("", response_model=ApprovalThresholdResponse, status_code=201)
async def create_threshold(
    request: ApprovalThresholdCreateRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    _: bool = Depends(PermissionChecker("finance.approval_threshold.create")),
):
    """
    Create a new approval threshold.

    Requires: approval_threshold.create permission
    """
    repo = ApprovalThresholdRepository(session)

    # Create threshold
    threshold = ApprovalThreshold(
        account_id=current_user.account_id,
        workspace_id=request.workspace_id,
        playbook_id=request.playbook_id,
        min_amount=request.min_amount,
        max_amount=request.max_amount,
        approval_role=request.approval_role,
        approval_level=request.approval_level,
        approval_title=request.approval_title,
        description=request.description,
        auto_approve_below=request.auto_approve_below,
        skip_if_budgeted=request.skip_if_budgeted,
        skip_if_recurring=request.skip_if_recurring,
        is_active=request.is_active,
        created_by=current_user.id,
        updated_by=current_user.id,
    )

    created = await repo.create(threshold)
    return ApprovalThresholdMapper.to_response(created)


@router.get("", response_model=ApprovalThresholdListResponse)
async def list_thresholds(
    workspace_id: UUID = Query(..., description="Workspace ID to filter by"),
    playbook_id: Optional[UUID] = Query(None, description="Optional playbook ID filter"),
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=1000),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    _: bool = Depends(PermissionChecker("finance.approval_threshold.read")),
):
    """
    List approval thresholds with pagination and filtering.

    Requires: approval_threshold.read permission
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
    
    repo = ApprovalThresholdRepository(session)

    # Get thresholds for workspace
    thresholds = await repo.get_thresholds_for_workspace(
        workspace_id=workspace_id,
        active_only=is_active if is_active is not None else False
    )

    # Filter by playbook if provided
    if playbook_id:
        thresholds = [t for t in thresholds if t.playbook_id == playbook_id]

    # Apply pagination
    total = len(thresholds)
    start = (page - 1) * page_size
    end = start + page_size
    paginated_thresholds = thresholds[start:end]

    return ApprovalThresholdListResponse(
        items=ApprovalThresholdMapper.to_list_response(paginated_thresholds),
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{threshold_id}", response_model=ApprovalThresholdResponse)
async def get_threshold(
    threshold_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    _: bool = Depends(PermissionChecker("finance.approval_threshold.read")),
):
    """
    Get a specific approval threshold by ID.

    Requires: approval_threshold.read permission
    """
    repo = ApprovalThresholdRepository(session)

    threshold = await repo.get_by_id(threshold_id)
    if not threshold:
        raise ResourceNotFoundException(f"Approval threshold {threshold_id} not found")

    return ApprovalThresholdMapper.to_response(threshold)


@router.put("/{threshold_id}", response_model=ApprovalThresholdResponse)
async def update_threshold(
    threshold_id: UUID,
    request: ApprovalThresholdUpdateRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    _: bool = Depends(PermissionChecker("finance.approval_threshold.update")),
):
    """
    Update an existing approval threshold.

    Requires: approval_threshold.update permission
    """
    repo = ApprovalThresholdRepository(session)

    # Get existing threshold
    threshold = await repo.get_by_id(threshold_id)
    if not threshold:
        raise ResourceNotFoundException(f"Approval threshold {threshold_id} not found")

    # Update fields
    update_data = request.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(threshold, field, value)

    threshold.updated_by = current_user.id

    updated = await repo.update(threshold)
    return ApprovalThresholdMapper.to_response(updated)


@router.delete("/{threshold_id}", status_code=204)
async def delete_threshold(
    threshold_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    _: bool = Depends(PermissionChecker("finance.approval_threshold.delete")),
):
    """
    Delete (soft delete) an approval threshold.

    Requires: approval_threshold.delete permission
    """
    repo = ApprovalThresholdRepository(session)

    threshold = await repo.get_by_id(threshold_id)
    if not threshold:
        raise ResourceNotFoundException(f"Approval threshold {threshold_id} not found")

    await repo.delete_by_id(threshold_id, soft=True, current_user_id=current_user.id)

