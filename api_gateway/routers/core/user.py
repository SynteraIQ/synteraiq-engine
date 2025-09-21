"""
User Router - Migrated to ServiceHandler

User management with clean ServiceHandler pattern.
"""

from typing import Dict, Any, List, Optional
from uuid import UUID
from fastapi import APIRouter, Query, Body, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.dependencies.auth import CurrentUser, get_current_user
from core_platform.db.async_session import get_async_session
from api_gateway.validators.core.user import UserValidator
from api_gateway.mappers.core.user import UserMapper
from api_gateway.middleware.authorization import PermissionChecker
from api_gateway.contracts.v1.core.user import (
    UserCreateRequest,
    UserUpdateRequest,
    PasswordChangeRequest,
    AdminPasswordResetRequest,
    UserRoleUpdateRequest
)

from core_platform.services.core.user_service import UserService

router = APIRouter(prefix="/users", tags=["Users"])


# ============================================================================
# Helper Functions for Consistent Data Transformation
# ============================================================================
def transform_user_entity_to_response(user: Any) -> Dict[str, Any]:
    """Transform user entity to response with consistent enrichment."""
    return UserMapper.to_response_dict(user)


def transform_user_entities_to_response(users: List[Any]) -> List[Dict[str, Any]]:
    """Transform multiple user entities to response list."""
    return [transform_user_entity_to_response(user) for user in users]


def transform_role_to_response(role: Any) -> Dict[str, Any]:
    """Transform role entity/dict to response."""
    if isinstance(role, dict):
        return {
            "id": str(role.get("id")) if role.get("id") else None,
            "name": role.get("name"),
            "description": role.get("description"),
            "permissions": role.get("permissions", [])
        }
    else:
        return {
            "id": str(role.id) if hasattr(role, 'id') else None,
            "name": role.name if hasattr(role, 'name') else None,
            "description": role.description if hasattr(role, 'description') else None,
            "permissions": role.permissions if hasattr(role, 'permissions') else []
        }


# ============================================================================
# Get Current User Profile
# ============================================================================
@router.get("/me")
async def get_current_user_profile(
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get current user profile information."""
    
    handler = ServiceHandler(session, current_user)
    
    service_result = await handler.execute_service(
        service_class=UserService,
        method_name="get_by_id",
        user_id=current_user.id
    )
    
    # Handle ServiceResult - check if it was successful
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "USER_ERROR",
            status_code=404 if "NOT_FOUND" in str(service_result.errors) else 500
    )
    
    return handler.success_response(
        data=UserMapper.to_profile_dict(service_result.data["user"]),
        message="User profile retrieved successfully"
    )


# ============================================================================
# Update Current User Profile
# ============================================================================
@router.patch("/me")
async def update_current_user_profile(
    request_data: UserUpdateRequest,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Update current user profile."""
    
    handler = ServiceHandler(session, current_user)
    
    # Convert Pydantic model to dict
    update_data = request_data.model_dump(exclude_none=True)
    
    # Execute with transaction
    # Session already manages transaction via dependency
    result = await handler.execute_service(
        service_class=UserService,
        method_name="update_user_profile",
        user_id=current_user.id,
        **update_data
    )
    
    return handler.success_response(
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
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    _: bool = Depends(PermissionChecker("user.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """List users with pagination and filtering."""
    
    handler = ServiceHandler(session, current_user)
    
    filters = {}
    if search:
        filters["search"] = search
    if role:
        filters["role"] = role
    if status:
        filters["status"] = status
    if workspace_id:
        filters["workspace_id"] = workspace_id
    
    # Calculate offset for pagination
    offset = (page - 1) * page_size
    
    service_result = await handler.execute_service(
        service_class=UserService,
        method_name="list_users",
        account_id=current_user.account_id,
        limit=page_size,
        offset=offset,
        current_workspace_id=current_user.workspace_id,  # Pass current user's workspace
        **filters
    )
    
    # Handle ServiceResult - check if it was successful
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "LIST_ERROR",
            status_code=500
    )
    
    # Transform items using mapper
    items = []
    for user_data in service_result.data["items"]:
        items.append(UserMapper.to_response_dict(user_data))
    
    # Calculate pagination metadata
    total = service_result.data["total"]
    total_pages = (total + page_size - 1) // page_size if total > 0 else 1
    has_next = page < total_pages
    has_prev = page > 1
    
    return handler.success_response(
        data=items,
        message=f"Found {len(items)} users",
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
# Get User Details
# ============================================================================
@router.get("/{user_id}")
async def get_user(
    user_id: UUID,
    _: bool = Depends(PermissionChecker("user.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get user details."""
    
    handler = ServiceHandler(session, current_user)
    
    result = await handler.execute_service(
        service_class=UserService,
        method_name="get_user_by_id",
        user_id=user_id
    )
    
    if not result:
        handler.not_found("User", user_id)
    
    return handler.success_response(
        data=transform_user_entity_to_response(result),
        message="User details retrieved successfully"
    )


# ============================================================================
# Create User
# ============================================================================
@router.post("")
async def create_user(
    request_data: UserCreateRequest,
    _: bool = Depends(PermissionChecker("user.create")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Create a new user."""
    
    handler = ServiceHandler(session, current_user)
    
    # Convert Pydantic model to dict and add account context
    user_data = request_data.model_dump(exclude_none=True)
    user_data["account_id"] = current_user.account_id
    user_data["created_by"] = current_user.id
    
    # Extract lists for special handling (all many-to-many relationships)
    workspace_ids = user_data.pop("workspace_ids", None)
    role_ids = user_data.pop("role_ids", None)
    department_ids = user_data.pop("department_ids", None)

    # Execute service - use create_user directly with session
    # The create_user method handles workspace memberships internally
    user, temp_password = await handler.execute_service(
        service_class=UserService,
        method_name="create_user",
        session=session,  # Pass the session
        email=user_data.get("email"),
        first_name=user_data.get("first_name"),
        last_name=user_data.get("last_name"),
        password=user_data.get("password"),
        account_id=current_user.account_id,
        workspace_ids=workspace_ids,
        role_slug=None,  # TODO: Convert role_id to role_slug if needed
        send_welcome_email=False,
        current_user_id=current_user.id,
        phone=user_data.get("phone"),
        timezone=user_data.get("timezone"),
        language=user_data.get("language")
    )

    # TODO: Handle role and department assignments if role_ids or department_ids are provided
    # These would need separate service calls to handle many-to-many relationships:
    # - UserRole table for role assignments
    # - UserDepartment table for department assignments

    return handler.success_response(
        data=transform_user_entity_to_response(user),
        message="User created successfully"
    )


# ============================================================================
# Update User
# ============================================================================
@router.put("/{user_id}")
async def update_user(
    user_id: UUID,
    request_data: UserUpdateRequest,
    _: bool = Depends(PermissionChecker("user.update")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Update user information."""
    
    handler = ServiceHandler(session, current_user)
    
    # Convert Pydantic model to dict
    update_data = request_data.model_dump(exclude_none=True)
    
    # Execute service (session already manages transaction)
    result = await handler.execute_service(
        service_class=UserService,
        method_name="update_user",
        user_id=user_id,
        account_id=current_user.account_id,
        **update_data
    )
    
    if not result:
        handler.not_found("User", user_id)
    
    return handler.success_response(
        data=transform_user_entity_to_response(result),
        message="User updated successfully"
    )


# ============================================================================
# Delete User
# ============================================================================
@router.delete("/{user_id}")
async def delete_user(
    user_id: UUID,
    _: bool = Depends(PermissionChecker("user.delete")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Soft delete a user."""
    
    handler = ServiceHandler(session, current_user)
    
    # Execute with transaction
    # Session already manages transaction via dependency
    result = await handler.execute_service(
        service_class=UserService,
        method_name="delete_user",
        user_id=user_id,
        account_id=current_user.account_id
    )
    
    if not result:
        handler.not_found("User", user_id)
    
    return handler.success_response(
        data=result,
        message="User deleted successfully"
    )


# ============================================================================
# Change User Password
# ============================================================================
@router.post("/{user_id}/password")
async def change_user_password(
    user_id: UUID,
    request_data: AdminPasswordResetRequest,
    _: bool = Depends(PermissionChecker("user.password")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Change user password (admin only)."""
    
    handler = ServiceHandler(session, current_user)
    
    # Convert Pydantic model to dict
    password_data = request_data.model_dump()
    
    # Execute with transaction
    # Session already manages transaction via dependency
    result = await handler.execute_service(
        service_class=UserService,
        method_name="change_user_password",
        user_id=user_id,
        account_id=current_user.account_id,
        **password_data
    )
    
    if not result:
        handler.not_found("User", user_id)
    
    return handler.success_response(
        data=result,
        message="Password changed successfully"
    )


# ============================================================================
# Change Own Password
# ============================================================================
@router.post("/me/password")
async def change_own_password(
    request_data: PasswordChangeRequest,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Change own password."""
    
    handler = ServiceHandler(session, current_user)
    
    # Convert Pydantic model to dict
    password_data = request_data.model_dump()
    
    # Execute with transaction
    # Session already manages transaction via dependency
    result = await handler.execute_service(
        service_class=UserService,
        method_name="change_own_password",
        user_id=current_user.id,
        **password_data
    )
    
    return handler.success_response(
        data=result,
        message="Password changed successfully"
    )


# ============================================================================
# User Roles Management
# ============================================================================
@router.get("/{user_id}/roles")
async def get_user_roles(
    user_id: UUID,
    # _: bool = Depends(PermissionChecker("user.roles.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get user roles."""
    
    handler = ServiceHandler(session, current_user)
    
    result = await handler.execute_service(
        service_class=UserService,
        method_name="get_user_roles",
        user_id=user_id,
        account_id=current_user.account_id
    )
    
    if not result:
        handler.not_found("User", user_id)
    
    return handler.success_response(
        data={
            "user_id": user_id,
            "roles": [transform_role_to_response(role) for role in result.get("roles", [])],
            "permissions": result.get("permissions", [])
        },
        message="User roles retrieved successfully"
    )


# ============================================================================
# Assign User Roles
# ============================================================================
@router.post("/{user_id}/roles")
async def assign_user_roles(
    user_id: UUID,
    request_data: UserRoleUpdateRequest,
    _: bool = Depends(PermissionChecker("user.roles.update")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Assign roles to user."""
    
    handler = ServiceHandler(session, current_user)
    
    # Convert Pydantic model to dict
    roles_data = request_data.model_dump()
    
    # Execute with transaction
    # Session already manages transaction via dependency
    result = await handler.execute_service(
        service_class=UserService,
        method_name="assign_user_roles",
        user_id=user_id,
        account_id=current_user.account_id,
        **roles_data
    )
    
    if not result:
        handler.not_found("User", user_id)
    
    return handler.success_response(
        data={
            "user_id": user_id,
            "roles": [transform_role_to_response(role) for role in result.get("roles", [])]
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
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    _: bool = Depends(PermissionChecker("user.activity.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get user activity history."""
    
    handler = ServiceHandler(session, current_user)
    
    return await handler.paginated_response(
        service_class=UserService,
        method_name="get_user_activity",
        page=page,
        page_size=page_size,
        user_id=user_id,
        account_id=current_user.account_id,
        days=days
    )


# ============================================================================
# User Statistics
# ============================================================================
@router.get("/statistics/summary")
async def get_user_statistics(
    workspace_id: Optional[UUID] = Query(None, description="Filter by workspace"),
    _: bool = Depends(PermissionChecker("user.analytics")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get user statistics and metrics."""
    
    handler = ServiceHandler(session, current_user)
    
    result = await handler.execute_service(
        service_class=UserService,
        method_name="get_user_statistics",
        account_id=current_user.account_id,
        workspace_id=workspace_id
    )
    
    return handler.success_response(
        data=result,
        message="Statistics retrieved successfully"
    )