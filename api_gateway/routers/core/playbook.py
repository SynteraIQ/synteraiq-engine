"""
Core Playbook Router

Playbook management endpoints with granular RBAC, proper contracts, and logging
"""

import logging
from typing import Optional, Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Body
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import get_async_session
from core_platform.services.playbook_service import PlaybookService
from api_gateway.dependencies.auth import get_current_user, CurrentUser
from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.middleware.authorization import PermissionChecker
from api_gateway.utils.pagination_helper import build_paginated_response
from api_gateway.contracts.v1.core.playbook import (
    PlaybookCreateRequest,
    PlaybookUpdateRequest,
    PlaybookListResponse,
    PlaybookDetailResponse,
    PlaybookCreateResponse,
    PlaybookSeedResponse
)
from api_gateway.mappers.core.playbook import PlaybookMapper

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/core/playbooks", tags=["Playbooks"])


# ==========================================
# USER ENDPOINTS (Read Access)
# ==========================================

@router.get("", dependencies=[Depends(PermissionChecker("playbook.read"))])
async def list_playbooks(
    workspace_id: Optional[UUID] = Query(None),
    department_id: Optional[UUID] = Query(None),
    domain: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    is_custom: Optional[bool] = Query(None),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    List available playbooks for the account with pagination

    Permissions: playbook.read
    """
    handler = ServiceHandler(session, current_user)
    logger.info(f"Listing playbooks for account {current_user.account_id}, user {current_user.id}")

    service = PlaybookService(session)
    result = await service.list_playbooks(
        account_id=current_user.account_id,
        workspace_id=workspace_id,
        department_id=department_id,
        domain=domain,
        status=status,
        is_custom=is_custom
    )

    if not result.success:
        return handler.error_response(
            message=result.message,
            code="LIST_ERROR"
        )

    # Use mapper to transform entities to response
    items = PlaybookMapper.to_list_response(result.data)
    total = len(items)

    logger.info(f"Retrieved {total} playbooks for account {current_user.account_id}")

    # Build filters_applied dict for transparency
    filters_applied = {}
    if workspace_id:
        filters_applied["workspace_id"] = str(workspace_id)
    if department_id:
        filters_applied["department_id"] = str(department_id)
    if domain:
        filters_applied["domain"] = domain
    if status:
        filters_applied["status"] = status
    if is_custom is not None:
        filters_applied["is_custom"] = is_custom

    return build_paginated_response(
        handler=handler,
        data=items,
        message=f"Found {total} playbooks",
        page=page,
        page_size=page_size,
        total=total,
        filters_applied=filters_applied if filters_applied else None
    )


@router.get("/by-slug/{slug}", response_model=PlaybookDetailResponse, dependencies=[Depends(PermissionChecker("playbook.read"))])
async def get_playbook_by_slug(
    slug: str,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> PlaybookDetailResponse:
    """
    Get playbook details by slug

    Permissions: playbook.read
    """
    try:
        logger.info(f"Getting playbook with slug '{slug}' for account {current_user.account_id}")

        service = PlaybookService(session)
        result = await service.get_playbook_by_slug(
            slug=slug,
            account_id=current_user.account_id
        )

        if not result.success:
            status_code = 404 if result.status.value == "not_found" else 500
            raise HTTPException(status_code=status_code, detail=result.message)

        # Use mapper to transform entity to response
        playbook_response = PlaybookMapper.to_response(result.data)

        return PlaybookDetailResponse(success=True, data=playbook_response)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting playbook by slug '{slug}': {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to get playbook")


@router.get("/{playbook_id}", response_model=PlaybookDetailResponse, dependencies=[Depends(PermissionChecker("playbook.read"))])
async def get_playbook(
    playbook_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> PlaybookDetailResponse:
    """
    Get playbook details by ID

    Permissions: playbook.read
    """
    try:
        logger.info(f"Getting playbook {playbook_id} for account {current_user.account_id}")

        service = PlaybookService(session)
        result = await service.get_playbook(
            playbook_id=playbook_id,
            account_id=current_user.account_id
        )

        if not result.success:
            status_code = 404 if result.status.value == "not_found" else 500
            raise HTTPException(status_code=status_code, detail=result.message)

        # Use mapper to transform entity to response
        playbook_response = PlaybookMapper.to_response(result.data)

        return PlaybookDetailResponse(success=True, data=playbook_response)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting playbook {playbook_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to get playbook")


# ==========================================
# ACCOUNT ADMIN ENDPOINTS
# ==========================================

@router.post("", response_model=PlaybookCreateResponse, dependencies=[Depends(PermissionChecker("playbook.create"))])
async def create_playbook(
    request: PlaybookCreateRequest = Body(...),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> PlaybookCreateResponse:
    """
    Create a custom playbook

    Permissions: playbook.create (account admins)
    """
    try:
        logger.info(f"Creating playbook '{request.code}' for account {current_user.account_id}")

        service = PlaybookService(session)
        result = await service.create_playbook(
            account_id=current_user.account_id,
            code=request.code,
            name=request.name,
            version=request.version,
            domain=request.domain,
            description=request.description,
            manifest=request.manifest,
            workspace_id=request.workspace_id,
            department_id=request.department_id,
            is_custom=True,
            status=request.status,
            user_id=current_user.id
        )

        if not result.success:
            if result.status.value == "already_exists":
                raise HTTPException(status_code=409, detail=result.message)
            raise HTTPException(status_code=400, detail=result.message)

        pb = result.data
        return PlaybookCreateResponse(
            success=True,
            message="Playbook created successfully",
            data={
                "id": str(pb.id),
                "code": pb.code,
                "name": pb.name,
                "version": pb.version
            }
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating playbook: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to create playbook")


@router.put("/{playbook_id}", dependencies=[Depends(PermissionChecker("playbook.update"))])
async def update_playbook(
    playbook_id: UUID,
    request: PlaybookUpdateRequest = Body(...),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """
    Update a playbook

    Permissions: playbook.update (account admins)
    """
    try:
        logger.info(f"Updating playbook {playbook_id} for account {current_user.account_id}")

        service = PlaybookService(session)
        result = await service.update_playbook(
            playbook_id=playbook_id,
            account_id=current_user.account_id,
            user_id=current_user.id,
            name=request.name,
            version=request.version,
            domain=request.domain,
            description=request.description,
            manifest=request.manifest,
            status=request.status
        )

        if not result.success:
            status_code = 404 if result.status.value == "not_found" else 400
            raise HTTPException(status_code=status_code, detail=result.message)

        return {"success": True, "message": "Playbook updated successfully"}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating playbook {playbook_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to update playbook")


@router.delete("/{playbook_id}", dependencies=[Depends(PermissionChecker("playbook.delete"))])
async def delete_playbook(
    playbook_id: UUID,
    reason: Optional[str] = Query(None),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """
    Delete (soft delete) a playbook

    Permissions: playbook.delete (account admins)
    """
    try:
        logger.info(f"Deleting playbook {playbook_id} for account {current_user.account_id}")

        service = PlaybookService(session)
        result = await service.delete_playbook(
            playbook_id=playbook_id,
            account_id=current_user.account_id,
            user_id=current_user.id,
            reason=reason
        )

        if not result.success:
            status_code = 404 if result.status.value == "not_found" else 500
            raise HTTPException(status_code=status_code, detail=result.message)

        return {"success": True, "message": "Playbook deleted successfully"}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting playbook {playbook_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to delete playbook")


# ==========================================
# SYSTEM ADMIN ENDPOINTS
# ==========================================

@router.post("/seed", response_model=PlaybookSeedResponse, dependencies=[Depends(PermissionChecker("admin.playbook.seed"))])
async def seed_native_playbooks(
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> PlaybookSeedResponse:
    """
    Seed native playbooks for the account (idempotent)

    Creates or updates native playbooks from predefined definitions.
    Safe to call multiple times.

    Permissions: admin.playbook.seed (system admin only)
    """
    try:
        logger.info(f"Seeding native playbooks for account {current_user.account_id} by user {current_user.id}")

        service = PlaybookService(session)
        result = await service.seed_native_playbooks(
            account_id=current_user.account_id,
            user_id=current_user.id
        )

        if not result.success:
            raise HTTPException(status_code=400, detail=result.message)

        summary = result.data["summary"]
        message = (
            f"Seeding completed: {summary['created_count']} created, "
            f"{summary['updated_count']} updated, {summary['skipped_count']} skipped"
        )

        logger.info(f"Seeding completed for account {current_user.account_id}: {message}")

        return PlaybookSeedResponse(
            success=True,
            message=message,
            data=result.data
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error seeding playbooks: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to seed playbooks")
