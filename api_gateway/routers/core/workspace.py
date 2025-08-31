"""
Workspace Router - Migrated to UnifiedHandler

Workspace management with complete UnifiedHandler integration.
"""

from typing import Dict, Any, List, Optional
from uuid import UUID
from fastapi import APIRouter, Query, Body, Depends

from api_gateway.dependencies.unified_handler import (
    UnifiedHandler,
    PaginationParams,
    OperationMode,
    IsolationLevel,
    get_handler,
    readonly_handler,
    transactional_handler,
    cached_handler,
    bulk_handler,
    get_pagination
)
from api_gateway.validators.core.workspace import WorkspaceValidator
from api_gateway.mappers.core.workspace import WorkspaceMapper
from api_gateway.middleware.authorization import PermissionChecker

from core_platform.services.core.workspace_service import WorkspaceService

router = APIRouter(prefix="/workspaces", tags=["Workspaces"])


# ============================================================================
# List Workspaces
# ============================================================================
@router.get("")
async def list_workspaces(
    search: Optional[str] = Query(None, description="Search by name or description"),
    status: Optional[str] = Query(None, description="Filter by status"),
    pagination: PaginationParams = Depends(get_pagination),
    _: bool = Depends(PermissionChecker("workspace.read")),
    handler: UnifiedHandler = Depends(cached_handler(300))  # 5 minutes cache
) -> Dict[str, Any]:
    """List workspaces with pagination and filtering."""
    
    filters = {}
    if search:
        filters["search"] = search
    if status:
        filters["status"] = status
    
    return await handler.paginate(
        operation=handler.service(WorkspaceService).list_workspaces,
        pagination=pagination,
        mapper=WorkspaceMapper.to_workspace_list_item,
        account_id=handler.current_user.account_id,
        **filters
    )


# ============================================================================
# Get Current Workspace
# ============================================================================
@router.get("/current")
async def get_current_workspace(
    handler: UnifiedHandler = Depends(cached_handler(300))
) -> Dict[str, Any]:
    """Get current workspace information."""
    
    if not handler.current_user.workspace_id:
        return handler.error("No current workspace", "NO_WORKSPACE", 400)
    
    result = await handler.execute(
        operation=handler.service(WorkspaceService).get_workspace_details,
        operation_name="get_current_workspace",
        with_cache=True,
        workspace_id=handler.current_user.workspace_id,
        account_id=handler.current_user.account_id
    )
    
    if not result:
        return handler.not_found("Workspace", handler.current_user.workspace_id)
    
    return WorkspaceMapper.to_workspace_detail_dict(result)


# ============================================================================
# Get Workspace Details
# ============================================================================
@router.get("/{workspace_id}")
async def get_workspace(
    workspace_id: UUID,
    _: bool = Depends(PermissionChecker("workspace.read")),
    handler: UnifiedHandler = Depends(cached_handler(300))
) -> Dict[str, Any]:
    """Get workspace details."""
    
    result = await handler.execute(
        operation=handler.service(WorkspaceService).get_workspace_details,
        operation_name="get_workspace",
        with_cache=True,
        workspace_id=workspace_id,
        account_id=handler.current_user.account_id
    )
    
    if not result:
        return handler.not_found("Workspace", workspace_id)
    
    return WorkspaceMapper.to_workspace_detail_dict(result)


# ============================================================================
# Create Workspace
# ============================================================================
@router.post("")
async def create_workspace(
    request_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("workspace.create")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Create a new workspace."""
    
    # Validate input
    is_valid, validated_data, errors = handler.validate(
        data=request_data,
        validator=WorkspaceValidator.validate_create_workspace
    )
    
    if not is_valid:
        return handler.error("Validation failed", "VALIDATION_ERROR", 422)
    
    # Add account context
    validated_data["account_id"] = handler.current_user.account_id
    validated_data["created_by"] = handler.current_user.id
    
    result = await handler.execute(
        operation=handler.service(WorkspaceService).create_workspace,
        operation_name="create_workspace",
        with_transaction=True,
        **validated_data
    )
    
    return handler.success(
        data=WorkspaceMapper.to_workspace_detail_dict(result),
        message="Workspace created successfully"
    )


# ============================================================================
# Update Workspace
# ============================================================================
@router.put("/{workspace_id}")
async def update_workspace(
    workspace_id: UUID,
    request_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("workspace.update")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Update workspace information."""
    
    # Validate input
    is_valid, validated_data, errors = handler.validate(
        data=request_data,
        validator=WorkspaceValidator.validate_update_workspace
    )
    
    if not is_valid:
        return handler.error("Validation failed", "VALIDATION_ERROR", 422)
    
    result = await handler.execute(
        operation=handler.service(WorkspaceService).update_workspace,
        operation_name="update_workspace",
        with_transaction=True,
        workspace_id=workspace_id,
        account_id=handler.current_user.account_id,
        **validated_data
    )
    
    if not result:
        return handler.not_found("Workspace", workspace_id)
    
    return handler.success(
        data=WorkspaceMapper.to_workspace_detail_dict(result),
        message="Workspace updated successfully"
    )


# ============================================================================
# Delete Workspace
# ============================================================================
@router.delete("/{workspace_id}")
async def delete_workspace(
    workspace_id: UUID,
    _: bool = Depends(PermissionChecker("workspace.delete")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Soft delete a workspace."""
    
    result = await handler.execute(
        operation=handler.service(WorkspaceService).delete_workspace,
        operation_name="delete_workspace",
        with_transaction=True,
        workspace_id=workspace_id,
        account_id=handler.current_user.account_id
    )
    
    if not result:
        return handler.not_found("Workspace", workspace_id)
    
    return handler.success(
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
    pagination: PaginationParams = Depends(get_pagination),
    _: bool = Depends(PermissionChecker("workspace.members.read")),
    handler: UnifiedHandler = Depends(cached_handler(300))
) -> Dict[str, Any]:
    """Get workspace members."""
    
    filters = {}
    if role:
        filters["role"] = role
    if status:
        filters["status"] = status
    
    return await handler.paginate(
        operation=handler.service(WorkspaceService).get_workspace_members,
        pagination=pagination,
        mapper=WorkspaceMapper.to_member_list_item,
        workspace_id=workspace_id,
        account_id=handler.current_user.account_id,
        **filters
    )


# ============================================================================
# Add Workspace Member
# ============================================================================
@router.post("/{workspace_id}/members")
async def add_workspace_member(
    workspace_id: UUID,
    request_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("workspace.members.create")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Add member to workspace."""
    
    # Validate input
    is_valid, validated_data, errors = handler.validate(
        data=request_data,
        validator=WorkspaceValidator.validate_add_member
    )
    
    if not is_valid:
        return handler.error("Validation failed", "VALIDATION_ERROR", 422)
    
    result = await handler.execute(
        operation=handler.service(WorkspaceService).add_workspace_member,
        operation_name="add_workspace_member",
        with_transaction=True,
        workspace_id=workspace_id,
        account_id=handler.current_user.account_id,
        **validated_data
    )
    
    return handler.success(
        data=WorkspaceMapper.to_member_detail_dict(result),
        message="Member added to workspace successfully"
    )


# ============================================================================
# Update Workspace Member
# ============================================================================
@router.patch("/{workspace_id}/members/{user_id}")
async def update_workspace_member(
    workspace_id: UUID,
    user_id: UUID,
    request_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("workspace.members.update")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Update workspace member role or status."""
    
    # Validate input
    is_valid, validated_data, errors = handler.validate(
        data=request_data,
        validator=WorkspaceValidator.validate_update_member
    )
    
    if not is_valid:
        return handler.error("Validation failed", "VALIDATION_ERROR", 422)
    
    result = await handler.execute(
        operation=handler.service(WorkspaceService).update_workspace_member,
        operation_name="update_workspace_member",
        with_transaction=True,
        workspace_id=workspace_id,
        user_id=user_id,
        account_id=handler.current_user.account_id,
        **validated_data
    )
    
    if not result:
        return handler.not_found("Workspace member", user_id)
    
    return handler.success(
        data=WorkspaceMapper.to_member_detail_dict(result),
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
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Remove member from workspace."""
    
    result = await handler.execute(
        operation=handler.service(WorkspaceService).remove_workspace_member,
        operation_name="remove_workspace_member",
        with_transaction=True,
        workspace_id=workspace_id,
        user_id=user_id,
        account_id=handler.current_user.account_id
    )
    
    if not result:
        return handler.not_found("Workspace member", user_id)
    
    return handler.success(
        message="Member removed from workspace successfully"
    )


# ============================================================================
# Workspace Settings
# ============================================================================
@router.get("/{workspace_id}/settings")
async def get_workspace_settings(
    workspace_id: UUID,
    _: bool = Depends(PermissionChecker("workspace.settings.read")),
    handler: UnifiedHandler = Depends(cached_handler(300))
) -> Dict[str, Any]:
    """Get workspace settings."""
    
    result = await handler.execute(
        operation=handler.service(WorkspaceService).get_workspace_settings,
        operation_name="get_workspace_settings",
        with_cache=True,
        workspace_id=workspace_id,
        account_id=handler.current_user.account_id
    )
    
    if not result:
        return handler.not_found("Workspace", workspace_id)
    
    return WorkspaceMapper.to_settings_dict(result)


# ============================================================================
# Update Workspace Settings
# ============================================================================
@router.patch("/{workspace_id}/settings")
async def update_workspace_settings(
    workspace_id: UUID,
    request_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("workspace.settings.update")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Update workspace settings."""
    
    # Validate input
    is_valid, validated_data, errors = handler.validate(
        data=request_data,
        validator=WorkspaceValidator.validate_update_settings
    )
    
    if not is_valid:
        return handler.error("Validation failed", "VALIDATION_ERROR", 422)
    
    result = await handler.execute(
        operation=handler.service(WorkspaceService).update_workspace_settings,
        operation_name="update_workspace_settings",
        with_transaction=True,
        workspace_id=workspace_id,
        account_id=handler.current_user.account_id,
        **validated_data
    )
    
    if not result:
        return handler.not_found("Workspace", workspace_id)
    
    return handler.success(
        data=WorkspaceMapper.to_settings_dict(result),
        message="Settings updated successfully"
    )


# ============================================================================
# Workspace Activity
# ============================================================================
@router.get("/{workspace_id}/activity")
async def get_workspace_activity(
    workspace_id: UUID,
    days: int = Query(30, ge=1, le=365, description="Number of days"),
    pagination: PaginationParams = Depends(get_pagination),
    _: bool = Depends(PermissionChecker("workspace.activity.read")),
    handler: UnifiedHandler = Depends(cached_handler(300))
) -> Dict[str, Any]:
    """Get workspace activity history."""
    
    return await handler.paginate(
        operation=handler.service(WorkspaceService).get_workspace_activity,
        pagination=pagination,
        mapper=WorkspaceMapper.to_activity_item,
        workspace_id=workspace_id,
        account_id=handler.current_user.account_id,
        days=days
    )


# ============================================================================
# Workspace Statistics
# ============================================================================
@router.get("/{workspace_id}/statistics")
async def get_workspace_statistics(
    workspace_id: UUID,
    _: bool = Depends(PermissionChecker("workspace.analytics")),
    handler: UnifiedHandler = Depends(cached_handler(3600))  # 1 hour cache
) -> Dict[str, Any]:
    """Get workspace statistics and metrics."""
    
    result = await handler.execute(
        operation=handler.service(WorkspaceService).get_workspace_statistics,
        operation_name="get_workspace_statistics",
        with_cache=True,
        workspace_id=workspace_id,
        account_id=handler.current_user.account_id
    )
    
    if not result:
        return handler.not_found("Workspace", workspace_id)
    
    return handler.success(
        data=result,
        message="Statistics retrieved successfully"
    )