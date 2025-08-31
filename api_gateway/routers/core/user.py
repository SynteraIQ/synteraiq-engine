"""
User Router - Migrated to UnifiedHandler

User management with complete UnifiedHandler integration.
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
from api_gateway.validators.core.user import UserValidator
from api_gateway.mappers.core.user import UserMapper
from api_gateway.middleware.authorization import PermissionChecker

from core_platform.services.core.user_service import UserService

router = APIRouter(prefix="/users", tags=["Users"])


# ============================================================================
# Get Current User Profile
# ============================================================================
@router.get("/me")
async def get_current_user_profile(
    handler: UnifiedHandler = Depends(cached_handler(300))  # 5 minutes cache
) -> Dict[str, Any]:
    """Get current user profile information."""
    
    result = await handler.execute(
        operation=handler.service(UserService).get_user_profile,
        operation_name="get_current_user_profile",
        with_cache=True,
        user_id=handler.current_user.id
    )
    
    return UserMapper.to_profile_dict(result)


# ============================================================================
# Update Current User Profile
# ============================================================================
@router.patch("/me")
async def update_current_user_profile(
    request_data: Dict[str, Any] = Body(...),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Update current user profile."""
    
    # Validate input
    is_valid, validated_data, errors = handler.validate(
        data=request_data,
        validator=UserValidator.validate_profile_update
    )
    
    if not is_valid:
        return handler.error("Validation failed", "VALIDATION_ERROR", 422)
    
    result = await handler.execute(
        operation=handler.service(UserService).update_user_profile,
        operation_name="update_user_profile",
        with_transaction=True,
        user_id=handler.current_user.id,
        **validated_data
    )
    
    return handler.success(
        data=UserMapper.to_profile_dict(result),
        message="Profile updated successfully"
    )


# ============================================================================
# List Users
# ============================================================================
@router.get("")
async def list_users(
    search: Optional[str] = Query(None, description="Search by name or email"),
    role: Optional[str] = Query(None, description="Filter by role"),
    status: Optional[str] = Query(None, description="Filter by status"),
    workspace_id: Optional[UUID] = Query(None, description="Filter by workspace"),
    pagination: PaginationParams = Depends(get_pagination),
    _: bool = Depends(PermissionChecker("user.read")),
    handler: UnifiedHandler = Depends(cached_handler(60))  # 1 minute cache
) -> Dict[str, Any]:
    """List users with pagination and filtering."""
    
    filters = {}
    if search:
        filters["search"] = search
    if role:
        filters["role"] = role
    if status:
        filters["status"] = status
    if workspace_id:
        filters["workspace_id"] = workspace_id
    
    return await handler.paginate(
        operation=handler.service(UserService).list_users,
        pagination=pagination,
        mapper=UserMapper.to_user_list_item,
        account_id=handler.current_user.account_id,
        **filters
    )


# ============================================================================
# Get User Details
# ============================================================================
@router.get("/{user_id}")
async def get_user(
    user_id: UUID,
    _: bool = Depends(PermissionChecker("user.read")),
    handler: UnifiedHandler = Depends(cached_handler(300))
) -> Dict[str, Any]:
    """Get user details."""
    
    result = await handler.execute(
        operation=handler.service(UserService).get_user_details,
        operation_name="get_user",
        with_cache=True,
        user_id=user_id,
        account_id=handler.current_user.account_id
    )
    
    if not result:
        return handler.not_found("User", user_id)
    
    return UserMapper.to_user_detail_dict(result)


# ============================================================================
# Create User
# ============================================================================
@router.post("")
async def create_user(
    request_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("user.create")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Create a new user."""
    
    # Validate input
    is_valid, validated_data, errors = handler.validate(
        data=request_data,
        validator=UserValidator.validate_create_user
    )
    
    if not is_valid:
        return handler.error("Validation failed", "VALIDATION_ERROR", 422)
    
    # Add account context
    validated_data["account_id"] = handler.current_user.account_id
    
    result = await handler.execute(
        operation=handler.service(UserService).create_user,
        operation_name="create_user",
        with_transaction=True,
        **validated_data
    )
    
    return handler.success(
        data=UserMapper.to_user_detail_dict(result),
        message="User created successfully"
    )


# ============================================================================
# Update User
# ============================================================================
@router.put("/{user_id}")
async def update_user(
    user_id: UUID,
    request_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("user.update")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Update user information."""
    
    # Validate input
    is_valid, validated_data, errors = handler.validate(
        data=request_data,
        validator=UserValidator.validate_update_user
    )
    
    if not is_valid:
        return handler.error("Validation failed", "VALIDATION_ERROR", 422)
    
    result = await handler.execute(
        operation=handler.service(UserService).update_user,
        operation_name="update_user",
        with_transaction=True,
        user_id=user_id,
        account_id=handler.current_user.account_id,
        **validated_data
    )
    
    if not result:
        return handler.not_found("User", user_id)
    
    return handler.success(
        data=UserMapper.to_user_detail_dict(result),
        message="User updated successfully"
    )


# ============================================================================
# Delete User
# ============================================================================
@router.delete("/{user_id}")
async def delete_user(
    user_id: UUID,
    _: bool = Depends(PermissionChecker("user.delete")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Soft delete a user."""
    
    result = await handler.execute(
        operation=handler.service(UserService).delete_user,
        operation_name="delete_user",
        with_transaction=True,
        user_id=user_id,
        account_id=handler.current_user.account_id
    )
    
    if not result:
        return handler.not_found("User", user_id)
    
    return handler.success(
        message="User deleted successfully"
    )


# ============================================================================
# Change User Password
# ============================================================================
@router.post("/{user_id}/password")
async def change_user_password(
    user_id: UUID,
    request_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("user.password")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Change user password (admin only)."""
    
    # Validate input
    is_valid, validated_data, errors = handler.validate(
        data=request_data,
        validator=UserValidator.validate_password_change
    )
    
    if not is_valid:
        return handler.error("Validation failed", "VALIDATION_ERROR", 422)
    
    result = await handler.execute(
        operation=handler.service(UserService).change_user_password,
        operation_name="change_password",
        with_transaction=True,
        user_id=user_id,
        account_id=handler.current_user.account_id,
        **validated_data
    )
    
    if not result:
        return handler.not_found("User", user_id)
    
    return handler.success(
        message="Password changed successfully"
    )


# ============================================================================
# Change Own Password
# ============================================================================
@router.post("/me/password")
async def change_own_password(
    request_data: Dict[str, Any] = Body(...),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Change own password."""
    
    # Validate input
    is_valid, validated_data, errors = handler.validate(
        data=request_data,
        validator=UserValidator.validate_own_password_change
    )
    
    if not is_valid:
        return handler.error("Validation failed", "VALIDATION_ERROR", 422)
    
    result = await handler.execute(
        operation=handler.service(UserService).change_own_password,
        operation_name="change_own_password",
        with_transaction=True,
        user_id=handler.current_user.id,
        **validated_data
    )
    
    return handler.success(
        message="Password changed successfully"
    )


# ============================================================================
# User Roles Management
# ============================================================================
@router.get("/{user_id}/roles")
async def get_user_roles(
    user_id: UUID,
    _: bool = Depends(PermissionChecker("user.roles.read")),
    handler: UnifiedHandler = Depends(cached_handler(300))
) -> Dict[str, Any]:
    """Get user roles."""
    
    result = await handler.execute(
        operation=handler.service(UserService).get_user_roles,
        operation_name="get_user_roles",
        with_cache=True,
        user_id=user_id,
        account_id=handler.current_user.account_id
    )
    
    if not result:
        return handler.not_found("User", user_id)
    
    return {
        "user_id": user_id,
        "roles": [UserMapper.to_role_dict(role) for role in result.get("roles", [])],
        "permissions": result.get("permissions", [])
    }


# ============================================================================
# Assign User Roles
# ============================================================================
@router.post("/{user_id}/roles")
async def assign_user_roles(
    user_id: UUID,
    request_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("user.roles.update")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Assign roles to user."""
    
    # Validate input
    is_valid, validated_data, errors = handler.validate(
        data=request_data,
        validator=UserValidator.validate_assign_roles
    )
    
    if not is_valid:
        return handler.error("Validation failed", "VALIDATION_ERROR", 422)
    
    result = await handler.execute(
        operation=handler.service(UserService).assign_user_roles,
        operation_name="assign_user_roles",
        with_transaction=True,
        user_id=user_id,
        account_id=handler.current_user.account_id,
        **validated_data
    )
    
    if not result:
        return handler.not_found("User", user_id)
    
    return handler.success(
        data={
            "user_id": user_id,
            "roles": [UserMapper.to_role_dict(role) for role in result.get("roles", [])]
        },
        message="Roles assigned successfully"
    )


# ============================================================================
# User Activity
# ============================================================================
@router.get("/{user_id}/activity")
async def get_user_activity(
    user_id: UUID,
    days: int = Query(30, ge=1, le=365, description="Number of days"),
    pagination: PaginationParams = Depends(get_pagination),
    _: bool = Depends(PermissionChecker("user.activity.read")),
    handler: UnifiedHandler = Depends(cached_handler(300))
) -> Dict[str, Any]:
    """Get user activity history."""
    
    return await handler.paginate(
        operation=handler.service(UserService).get_user_activity,
        pagination=pagination,
        mapper=UserMapper.to_activity_item,
        user_id=user_id,
        account_id=handler.current_user.account_id,
        days=days
    )


# ============================================================================
# User Statistics
# ============================================================================
@router.get("/statistics/summary")
async def get_user_statistics(
    workspace_id: Optional[UUID] = Query(None, description="Filter by workspace"),
    _: bool = Depends(PermissionChecker("user.analytics")),
    handler: UnifiedHandler = Depends(cached_handler(3600))  # 1 hour cache
) -> Dict[str, Any]:
    """Get user statistics and metrics."""
    
    result = await handler.execute(
        operation=handler.service(UserService).get_user_statistics,
        operation_name="get_user_statistics",
        with_cache=True,
        account_id=handler.current_user.account_id,
        workspace_id=workspace_id
    )
    
    return handler.success(
        data=result,
        message="Statistics retrieved successfully"
    )