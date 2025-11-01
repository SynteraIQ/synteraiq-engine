"""
Workspace Router - Simplified following proposal pattern
"""

from typing import Dict, Any, Optional
from uuid import UUID
from fastapi import APIRouter, Query, Body, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.dependencies.auth import CurrentUser, get_current_user
from core_platform.db.async_session import get_async_session
from api_gateway.middleware.authorization import PermissionChecker
from api_gateway.contracts.v1.core.workspace import (
    WorkspaceCreateRequest,
    WorkspaceUpdateRequest
)
from core_platform.services.core.workspace_service import WorkspaceService
from core_platform.utils.logging import get_logger
from api_gateway.utils.pagination_helper import build_paginated_response

logger = get_logger(__name__)
router = APIRouter(prefix="/workspaces", tags=["Workspaces"])


# ============================================================================
# Search and List Workspaces
# ============================================================================
@router.get("")
async def search_workspaces(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(15, ge=1, le=100, description="Items per page"),
    search: Optional[str] = Query(None, description="Search by name or description"),
    status: Optional[str] = Query(None, description="Filter by status"),
    _: bool = Depends(PermissionChecker("workspace.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Search and list workspaces with pagination and filtering.

    Supports:
    - Text search across name and description
    - Filter by status
    - Pagination

    Requires permission: workspace.read
    """
    handler = ServiceHandler(session, current_user)

    # Calculate offset
    offset = (page - 1) * page_size

    # Execute service
    service_result = await handler.execute_service(
        service_class=WorkspaceService,
        method_name="list_workspaces_paginated",
        account_id=current_user.account_id,
        limit=page_size,
        offset=offset,
        search=search,
        status=status
    )

    if not service_result.success:
        return handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "SEARCH_ERROR",
            status_code=500
        )

    # Extract data
    items = service_result.data.get("items", [])
    total = service_result.data.get("total", 0)

    logger.info(f"Found {len(items)} workspaces (page {page})")

    return build_paginated_response(
        handler=handler,
        data=items,
        message=f"Found {len(items)} workspaces",
        page=page,
        page_size=page_size,
        total=total,
        filters_applied={
            "search": search,
            "status": status
        }
    )


# ============================================================================
# Get Workspace Details
# ============================================================================
@router.get("/{workspace_id}")
async def get_workspace(
    workspace_id: UUID,
    _: bool = Depends(PermissionChecker("workspace.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get workspace details"""
    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=WorkspaceService,
        method_name="get_workspace_details",
        workspace_id=workspace_id,
        account_id=current_user.account_id
    )

    if not service_result.success:
        return handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "NOT_FOUND",
            status_code=404
        )

    return handler.success_response(
        data=service_result.data,
        message="Workspace retrieved successfully"
    )


# ============================================================================
# Create Workspace
# ============================================================================
@router.post("", status_code=status.HTTP_201_CREATED)
async def create_workspace(
    request: WorkspaceCreateRequest = Body(...),
    _: bool = Depends(PermissionChecker("workspace.create")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Create new workspace"""
    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=WorkspaceService,
        method_name="create_workspace",
        account_id=current_user.account_id,
        name=request.name,
        slug=request.slug,
        description=request.description,
        is_default=request.is_default,
        type=request.type,
        parent_id=request.parent_id,
        created_by=current_user.id
    )

    if not service_result.success:
        status_code = 409 if "DUPLICATE" in str(service_result.errors) else 500
        return handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "CREATE_ERROR",
            status_code=status_code
        )

    return handler.success_response(
        data=service_result.data,
        message="Workspace created successfully"
    )


# ============================================================================
# Update Workspace
# ============================================================================
@router.put("/{workspace_id}")
async def update_workspace(
    workspace_id: UUID,
    request: WorkspaceUpdateRequest = Body(...),
    _: bool = Depends(PermissionChecker("workspace.update")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Update workspace"""
    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=WorkspaceService,
        method_name="update_workspace",
        workspace_id=workspace_id,
        account_id=current_user.account_id,
        name=request.name,
        description=request.description,
        is_default=request.is_default,
        type=request.type,
        updated_by=current_user.id
    )

    if not service_result.success:
        status_code = 404 if "NOT_FOUND" in str(service_result.errors) else 500
        return handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "UPDATE_ERROR",
            status_code=status_code
        )

    return handler.success_response(
        data=service_result.data,
        message="Workspace updated successfully"
    )


# ============================================================================
# Delete Workspace
# ============================================================================
@router.delete("/{workspace_id}")
async def delete_workspace(
    workspace_id: UUID,
    _: bool = Depends(PermissionChecker("workspace.delete")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Delete workspace"""
    handler = ServiceHandler(session, current_user)

    service_result = await handler.execute_service(
        service_class=WorkspaceService,
        method_name="delete_workspace",
        workspace_id=workspace_id,
        account_id=current_user.account_id,
        deleted_by=current_user.id
    )

    if not service_result.success:
        status_code = 404 if "NOT_FOUND" in str(service_result.errors) else 500
        return handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "DELETE_ERROR",
            status_code=status_code
        )

    return handler.success_response(
        data=service_result.data,
        message="Workspace deleted successfully"
    )
