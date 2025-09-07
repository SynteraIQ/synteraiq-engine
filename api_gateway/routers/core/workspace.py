"""
Workspace Router - Migrated to ServiceHandler

Workspace management with clean ServiceHandler pattern.
"""

from typing import Dict, Any, List, Optional
from uuid import UUID
from fastapi import APIRouter, Query, Body, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.dependencies.auth import CurrentUser, get_current_user
from core_platform.db.async_session import get_async_session
from api_gateway.validators.core.workspace import WorkspaceValidator
from api_gateway.mappers.core.workspace import WorkspaceMapper
from api_gateway.middleware.authorization import PermissionChecker
from api_gateway.contracts.v1.core.workspace import (
    WorkspaceCreateRequest,
    WorkspaceSetupRequest,
    WorkspaceUpdateRequest,
    WorkspaceMemberAddRequest,
    WorkspaceMemberUpdateRequest
)
from core_platform.services.core.workspace_service import WorkspaceService

router = APIRouter(prefix="/workspaces", tags=["Workspaces"])


# ============================================================================
# Helper Functions for Consistent Data Transformation
# ============================================================================
def transform_workspace_entity_to_response(workspace: Any) -> Dict[str, Any]:
    """Transform workspace entity to response with consistent enrichment."""
    return WorkspaceMapper.to_response_dict(workspace)


def transform_workspace_entities_to_response(workspaces: List[Any]) -> List[Dict[str, Any]]:
    """Transform multiple workspace entities to response list."""
    return [transform_workspace_entity_to_response(workspace) for workspace in workspaces]


def transform_workspace_detail_to_response(workspace_data: Any) -> Dict[str, Any]:
    """Transform workspace detail data to response."""
    if isinstance(workspace_data, dict):
        return WorkspaceMapper.to_detail_dict(workspace_data)
    else:
        return WorkspaceMapper.to_response_dict(workspace_data)


def transform_member_to_response(member: Any) -> Dict[str, Any]:
    """Transform workspace member to response."""
    if isinstance(member, dict):
        return WorkspaceMapper.to_member_dict(member)
    else:
        # Convert entity to dict
        member_dict = {
            "user_id": str(member.user_id) if hasattr(member, 'user_id') else None,
            "workspace_id": str(member.workspace_id) if hasattr(member, 'workspace_id') else None,
            "email": member.email if hasattr(member, 'email') else None,
            "first_name": member.first_name if hasattr(member, 'first_name') else None,
            "last_name": member.last_name if hasattr(member, 'last_name') else None,
            "role": member.role if hasattr(member, 'role') else None,
            "permissions": member.permissions if hasattr(member, 'permissions') else [],
            "is_active": member.is_active if hasattr(member, 'is_active') else True,
            "joined_at": member.joined_at if hasattr(member, 'joined_at') else None
        }
        return WorkspaceMapper.to_member_dict(member_dict)


def transform_settings_to_response(settings_data: Any) -> Dict[str, Any]:
    """Transform workspace settings to response."""
    if isinstance(settings_data, dict):
        return settings_data
    else:
        return {
            "settings": settings_data.settings if hasattr(settings_data, 'settings') else {},
            "metadata": settings_data.metadata if hasattr(settings_data, 'metadata') else {}
        }


# ============================================================================
# List Workspaces
# ============================================================================
@router.get("")
async def list_workspaces(
    search: Optional[str] = Query(None, description="Search by name or description"),
    status: Optional[str] = Query(None, description="Filter by status"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    _: bool = Depends(PermissionChecker("workspace.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """List workspaces with pagination and filtering."""
    
    handler = ServiceHandler(session, current_user)
    
    filters = {}
    if search:
        filters["search"] = search
    if status:
        filters["status"] = status
    
    # Calculate offset for pagination
    offset = (page - 1) * page_size
    
    service_result = await handler.execute_service(
        service_class=WorkspaceService,
        method_name="list_workspaces_paginated",
        account_id=current_user.account_id,
        limit=page_size,
        offset=offset,
        search=search,
        status=status
    )
    
    # Handle ServiceResult - check if it was successful
    if not service_result.success:
        return handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "LIST_ERROR",
            status_code=500
        )
    
    # Transform items using mapper
    items = []
    for workspace_data in service_result.data["items"]:
        items.append(transform_workspace_entity_to_response(workspace_data))
    
    # Calculate pagination metadata
    total = service_result.data["total"]
    total_pages = (total + page_size - 1) // page_size if total > 0 else 1
    has_next = page < total_pages
    has_prev = page > 1
    
    return handler.success_response(
        data=items,
        message=f"Found {len(items)} workspaces",
        meta={
            "pagination": {
                "page": page,
                "page_size": page_size,
                "total": total,
                "total_pages": total_pages,
                "has_next": has_next,
                "has_prev": has_prev
            }
        }
    )


# ============================================================================
# Get Current Workspace
# ============================================================================
@router.get("/current")
async def get_current_workspace(
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get current workspace information."""
    
    handler = ServiceHandler(session, current_user)
    
    if not current_user.workspace_id:
        return handler.error_response("No current workspace", "NO_WORKSPACE", 400)
    
    service_result = await handler.execute_service(
        service_class=WorkspaceService,
        method_name="get_workspace_details",
        workspace_id=current_user.workspace_id,
        account_id=current_user.account_id
    )
    
    # Handle ServiceResult - check if it was successful
    if not service_result.success:
        return handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "WORKSPACE_ERROR",
            status_code=404 if "NOT_FOUND" in str(service_result.errors) else 500
        )
    
    if not service_result.data:
        return handler.not_found("Workspace", current_user.workspace_id)
    
    return handler.success_response(
        data=transform_workspace_detail_to_response(service_result.data),
        message="Current workspace retrieved successfully"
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
    """Get workspace details."""
    
    handler = ServiceHandler(session, current_user)
    
    service_result = await handler.execute_service(
        service_class=WorkspaceService,
        method_name="get_workspace_details",
        workspace_id=workspace_id,
        account_id=current_user.account_id
    )
    
    # Handle ServiceResult - check if it was successful
    if not service_result.success:
        return handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "WORKSPACE_ERROR",
            status_code=404 if "NOT_FOUND" in str(service_result.errors) else 500
        )
    
    if not service_result.data:
        return handler.not_found("Workspace", workspace_id)
    
    return handler.success_response(
        data=transform_workspace_detail_to_response(service_result.data),
        message="Workspace details retrieved successfully"
    )


# ============================================================================
# Create Workspace
# ============================================================================
@router.post("")
async def create_workspace(
    request_data: WorkspaceCreateRequest,
    _: bool = Depends(PermissionChecker("workspace.create")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Create a new workspace."""
    
    handler = ServiceHandler(session, current_user)
    
    # Convert Pydantic model to dict and add account context
    workspace_data = request_data.model_dump()
    workspace_data["account_id"] = current_user.account_id
    workspace_data["created_by"] = current_user.id
    
    # Execute with transaction
    async with session.begin():
        service_result = await handler.execute_service(
            service_class=WorkspaceService,
            method_name="create_workspace",
            **workspace_data
        )
    
    # Handle ServiceResult - check if it was successful
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "CREATE_ERROR",
            status_code=422 if "VALIDATION" in str(service_result.errors) else 500
        )
    
    return handler.success_response(
        data=transform_workspace_detail_to_response(service_result.data),
        message="Workspace created successfully"
    )


# ============================================================================
# Setup Workspace (Domain & Templates)
# ============================================================================
@router.post("/{workspace_id}/setup")
async def setup_workspace(
    workspace_id: UUID,
    request_data: WorkspaceSetupRequest,
    _: bool = Depends(PermissionChecker("workspace.admin")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Setup workspace with domain-specific configuration and templates.
    
    This endpoint:
    1. Enables a specific domain (finance, hr, etc.)
    2. Creates domain-specific workflow templates
    3. Sets up domain-specific roles if needed
    """
    
    handler = ServiceHandler(session, current_user)
    
    # Execute workspace setup with domain templates
    async with session.begin():
        service_result = await handler.execute_service(
            service_class=WorkspaceService,
            method_name="setup_workspace_domain",
            workspace_id=workspace_id,
            domain=request_data.domain,
            settings=request_data.settings,
            user_id=current_user.id
        )
    
    # Handle ServiceResult
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "SETUP_ERROR",
            status_code=422
        )
    
    return handler.success_response(
        data=service_result.data,
        message=f"Workspace setup completed for {request_data.domain} domain"
    )


# ============================================================================
# Update Workspace
# ============================================================================
@router.put("/{workspace_id}")
async def update_workspace(
    workspace_id: UUID,
    request_data: WorkspaceUpdateRequest,
    _: bool = Depends(PermissionChecker("workspace.update")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Update workspace information."""
    
    handler = ServiceHandler(session, current_user)
    
    # Convert Pydantic model to dict
    update_data = request_data.model_dump(exclude_none=True)
    
    # Execute with transaction
    async with session.begin():
        service_result = await handler.execute_service(
            service_class=WorkspaceService,
            method_name="update_workspace",
            workspace_id=workspace_id,
            account_id=current_user.account_id,
            **update_data
        )
    
    # Handle ServiceResult - check if it was successful
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "UPDATE_ERROR",
            status_code=422 if "VALIDATION" in str(service_result.errors) else 500
        )
    
    if not service_result.data:
        return handler.not_found("Workspace", workspace_id)
    
    return handler.success_response(
        data=transform_workspace_detail_to_response(service_result.data),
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
    """Soft delete a workspace."""
    
    handler = ServiceHandler(session, current_user)
    
    # Execute with transaction
    async with session.begin():
        service_result = await handler.execute_service(
            service_class=WorkspaceService,
            method_name="delete_workspace",
            workspace_id=workspace_id,
            account_id=current_user.account_id
        )
    
    # Handle ServiceResult - check if it was successful
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "DELETE_ERROR",
            status_code=404 if "NOT_FOUND" in str(service_result.errors) else 500
        )
    
    if not service_result.data:
        return handler.not_found("Workspace", workspace_id)
    
    return handler.success_response(
        message="Workspace deleted successfully"
    )


# ============================================================================
# Workspace Members
# ============================================================================
@router.get("/{workspace_id}/members")
async def get_workspace_members(
    workspace_id: UUID,
    role: Optional[str] = Query(None, description="Filter by role"),
    status: Optional[str] = Query(None, description="Filter by status"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    _: bool = Depends(PermissionChecker("workspace.members.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get workspace members."""
    
    handler = ServiceHandler(session, current_user)
    
    filters = {}
    if role:
        filters["role"] = role
    if status:
        filters["status"] = status
    
    # Calculate offset for pagination
    offset = (page - 1) * page_size
    
    service_result = await handler.execute_service(
        service_class=WorkspaceService,
        method_name="get_workspace_members",
        workspace_id=workspace_id,
        account_id=current_user.account_id,
        limit=page_size,
        offset=offset,
        **filters
    )
    
    # Handle ServiceResult - check if it was successful
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "MEMBERS_ERROR",
            status_code=500
        )
    
    # Transform items using mapper
    items = []
    for member_data in service_result.data["items"]:
        items.append(transform_member_to_response(member_data))
    
    # Calculate pagination metadata
    total = service_result.data["total"]
    total_pages = (total + page_size - 1) // page_size if total > 0 else 1
    has_next = page < total_pages
    has_prev = page > 1
    
    return handler.success_response(
        data=items,
        message=f"Found {len(items)} members",
        meta={
            "pagination": {
                "page": page,
                "page_size": page_size,
                "total": total,
                "total_pages": total_pages,
                "has_next": has_next,
                "has_prev": has_prev
            }
        }
    )


# ============================================================================
# Add Workspace Member
# ============================================================================
@router.post("/{workspace_id}/members")
async def add_workspace_member(
    workspace_id: UUID,
    request_data: WorkspaceMemberAddRequest,
    _: bool = Depends(PermissionChecker("workspace.members.create")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Add member to workspace."""
    
    handler = ServiceHandler(session, current_user)
    
    # Convert Pydantic model to dict
    member_data = request_data.model_dump()
    
    # Execute with transaction
    async with session.begin():
        service_result = await handler.execute_service(
            service_class=WorkspaceService,
            method_name="add_workspace_member",
            workspace_id=workspace_id,
            account_id=current_user.account_id,
            **member_data
        )
    
    # Handle ServiceResult - check if it was successful
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "ADD_MEMBER_ERROR",
            status_code=422 if "VALIDATION" in str(service_result.errors) else 500
        )
    
    return handler.success_response(
        data=transform_member_to_response(service_result.data),
        message="Member added to workspace successfully"
    )


# ============================================================================
# Update Workspace Member
# ============================================================================
@router.patch("/{workspace_id}/members/{user_id}")
async def update_workspace_member(
    workspace_id: UUID,
    user_id: UUID,
    request_data: WorkspaceMemberUpdateRequest,
    _: bool = Depends(PermissionChecker("workspace.members.update")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Update workspace member role or status."""
    
    handler = ServiceHandler(session, current_user)
    
    # Convert Pydantic model to dict
    update_data = request_data.model_dump(exclude_none=True)
    
    # Execute with transaction
    async with session.begin():
        service_result = await handler.execute_service(
            service_class=WorkspaceService,
            method_name="update_workspace_member",
            workspace_id=workspace_id,
            user_id=user_id,
            account_id=current_user.account_id,
            **update_data
        )
    
    # Handle ServiceResult - check if it was successful
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "UPDATE_MEMBER_ERROR",
            status_code=422 if "VALIDATION" in str(service_result.errors) else 500
        )
    
    if not service_result.data:
        handler.not_found("Workspace member", user_id)
    
    return handler.success_response(
        data=transform_member_to_response(service_result.data),
        message="Member updated successfully"
    )


# ============================================================================
# Remove Workspace Member
# ============================================================================
@router.delete("/{workspace_id}/members/{user_id}")
async def remove_workspace_member(
    workspace_id: UUID,
    user_id: UUID,
    _: bool = Depends(PermissionChecker("workspace.members.delete")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Remove member from workspace."""
    
    handler = ServiceHandler(session, current_user)
    
    # Execute with transaction
    async with session.begin():
        service_result = await handler.execute_service(
            service_class=WorkspaceService,
            method_name="remove_workspace_member",
            workspace_id=workspace_id,
            user_id=user_id,
            account_id=current_user.account_id
        )
    
    # Handle ServiceResult - check if it was successful
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "REMOVE_MEMBER_ERROR",
            status_code=404 if "NOT_FOUND" in str(service_result.errors) else 500
        )
    
    if not service_result.data:
        handler.not_found("Workspace member", user_id)
    
    return handler.success_response(
        message="Member removed from workspace successfully"
    )


# ============================================================================
# Workspace Settings
# ============================================================================
@router.get("/{workspace_id}/settings")
async def get_workspace_settings(
    workspace_id: UUID,
    _: bool = Depends(PermissionChecker("workspace.settings.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get workspace settings."""
    
    handler = ServiceHandler(session, current_user)
    
    service_result = await handler.execute_service(
        service_class=WorkspaceService,
        method_name="get_workspace_settings",
        workspace_id=workspace_id,
        account_id=current_user.account_id
    )
    
    # Handle ServiceResult - check if it was successful
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "SETTINGS_ERROR",
            status_code=404 if "NOT_FOUND" in str(service_result.errors) else 500
        )
    
    if not service_result.data:
        return handler.not_found("Workspace", workspace_id)
    
    return handler.success_response(
        data=transform_settings_to_response(service_result.data),
        message="Settings retrieved successfully"
    )


# ============================================================================
# Update Workspace Settings
# ============================================================================
@router.patch("/{workspace_id}/settings")
async def update_workspace_settings(
    workspace_id: UUID,
    request_data: WorkspaceUpdateRequest,
    _: bool = Depends(PermissionChecker("workspace.settings.update")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Update workspace settings."""
    
    handler = ServiceHandler(session, current_user)
    
    # Convert Pydantic model to dict
    settings_data = request_data.model_dump()
    
    # Execute with transaction
    async with session.begin():
        service_result = await handler.execute_service(
            service_class=WorkspaceService,
            method_name="update_workspace_settings",
            workspace_id=workspace_id,
            account_id=current_user.account_id,
            **settings_data
        )
    
    # Handle ServiceResult - check if it was successful
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "UPDATE_SETTINGS_ERROR",
            status_code=422 if "VALIDATION" in str(service_result.errors) else 500
        )
    
    if not service_result.data:
        return handler.not_found("Workspace", workspace_id)
    
    return handler.success_response(
        data=transform_settings_to_response(service_result.data),
        message="Settings updated successfully"
    )


# ============================================================================
# Workspace Activity
# ============================================================================
@router.get("/{workspace_id}/activity")
async def get_workspace_activity(
    workspace_id: UUID,
    days: int = Query(30, ge=1, le=365, description="Number of days"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    _: bool = Depends(PermissionChecker("workspace.activity.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get workspace activity history."""
    
    handler = ServiceHandler(session, current_user)
    
    return await handler.paginated_response(
        service_class=WorkspaceService,
        method_name="get_workspace_activity",
        page=page,
        page_size=page_size,
        workspace_id=workspace_id,
        account_id=current_user.account_id,
        days=days
    )


# ============================================================================
# Workspace Statistics
# ============================================================================
@router.get("/{workspace_id}/statistics")
async def get_workspace_statistics(
    workspace_id: UUID,
    _: bool = Depends(PermissionChecker("workspace.analytics")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get workspace statistics and metrics."""
    
    handler = ServiceHandler(session, current_user)
    
    service_result = await handler.execute_service(
        service_class=WorkspaceService,
        method_name="get_workspace_statistics",
        workspace_id=workspace_id,
        account_id=current_user.account_id
    )
    
    # Handle ServiceResult - check if it was successful
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "STATISTICS_ERROR",
            status_code=404 if "NOT_FOUND" in str(service_result.errors) else 500
        )
    
    if not service_result.data:
        return handler.not_found("Workspace", workspace_id)
    
    return handler.success_response(
        data=service_result.data,
        message="Statistics retrieved successfully"
    )