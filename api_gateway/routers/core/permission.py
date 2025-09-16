"""
Permission Router - Clean Architecture

Uses Pydantic models for request validation to generate proper Swagger documentation.
Handles permission management endpoints.
No business logic, delegates to PermissionService.
"""

from typing import Dict, Any, Optional, List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Query, Body
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import get_current_user, CurrentUser
from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.middleware.authorization import PermissionChecker
from api_gateway.utils.error_responses import APIErrorResponse, handle_service_result_error
from core_platform.db.async_session import get_async_session
from core_platform.services.core.permission_service import PermissionService
from core_platform.services.core.permission_registry import registry, PermissionLevel
from core_platform.utils.logging import get_logger
from core_platform.utils.rbac_validation import RBACValidation, PermissionValidation
from api_gateway.contracts.v1.core.permission import (
    CreatePermissionRequest,
    UpdatePermissionRequest,
    CheckPermissionRequest,
    CheckPermissionsBatchRequest
)

logger = get_logger(__name__)

router = APIRouter(
    prefix="/permissions",
    tags=["Permissions"],
    responses={404: {"description": "Not found"}}
)


# ============================================================================
# Permission Management Endpoints
# ============================================================================

@router.get("/")
async def list_permissions(
    category: Optional[str] = Query(None, description="Filter by category"),
    is_system: Optional[bool] = Query(None, description="Filter system permissions"),
    search: Optional[str] = Query(None, description="Search in key or description"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("role.read"))
) -> Dict[str, Any]:
    """
    List all permissions with optional filtering and pagination.

    Requires: role.read permission
    """
    handler = ServiceHandler(session, current_user)

    try:
        # Validate pagination parameters
        pagination = RBACValidation.validate_pagination_params(page, page_size)

        # Validate and sanitize search
        search = RBACValidation.validate_search_params(search)

        service = PermissionService(session)

        filters = {}
        if category is not None:
            filters['category'] = category
        if is_system is not None:
            filters['is_system'] = is_system
        if search:
            filters['search'] = search

        result = await service.list_permissions(
            account_id=current_user.account_id,
            filters=filters,
            page=pagination["page"],
            page_size=pagination["page_size"]
        )

        if not result.success:
            raise handle_service_result_error(result, "Failed to list permissions")

        # Extract data and pagination info from service result
        # The service returns permissions in result.data["permissions"]
        items = result.data.get("permissions", [])
        total = result.data.get("total", 0)

        # Calculate pagination metadata
        total_pages = (total + page_size - 1) // page_size if total > 0 else 1
        has_next = page < total_pages
        has_prev = page > 1

        # Transform items to response format
        permission_items = []
        for perm in items:
            permission_items.append({
                "id": str(perm.get("id")) if perm.get("id") else None,
                "key": perm.get("key"),
                "description": perm.get("description"),
                "category": perm.get("category"),
                "is_system": perm.get("is_system", False),
                "created_at": perm.get("created_at"),
                "updated_at": perm.get("updated_at")
            })

        return handler.success_response(
            data=permission_items,
            message=f"Found {len(permission_items)} permissions",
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

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error listing permissions: {e}", exc_info=True)
        handler.error_response(
            message="An unexpected error occurred while listing permissions",
            code="PERMISSION_LIST_ERROR",
            status_code=500
        )


@router.get("/registry")
async def get_permission_registry(
    level: Optional[str] = Query(None, description="Filter by permission level"),
    category: Optional[str] = Query(None, description="Filter by category"),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("role.read"))
) -> Dict[str, Any]:
    """
    Get permissions from the registry (all available permissions).
    
    Requires: role.read permission
    """
    try:
        # Get permissions from registry
        if level:
            try:
                level_enum = PermissionLevel(level.lower())
                permissions = registry.list_by_level(level_enum)
            except ValueError:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid level. Must be one of: {[l.value for l in PermissionLevel]}"
                )
        elif category:
            permissions = registry.list_by_category(category)
        else:
            permissions = registry.list_all()
        
        # Format response
        permissions_data = []
        for perm in permissions:
            permissions_data.append({
                "key": perm.key,
                "name": perm.name,
                "description": perm.description,
                "level": perm.level.value,
                "category": perm.category,
                "dependencies": perm.dependencies,
                "implies": perm.implies,
                "requires_context": perm.requires_context
            })
        
        return {
            "permissions": permissions_data,
            "total": len(permissions_data),
            "categories": registry.get_categories()
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting permission registry: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get permission registry"
        )


@router.get("/registry/sync")
async def sync_registry_to_database(
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("system.admin"))
) -> Dict[str, Any]:
    """
    Synchronize permission registry with database.
    
    Creates missing permissions and updates existing ones.
    Requires: system.admin permission
    """
    try:
        result = await registry.sync_to_database(session)
        
        if not result.success:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result.message
            )
        
        return result.data
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error syncing permission registry: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to sync permission registry"
        )


@router.get("/{permission_key:path}")
async def get_permission(
    permission_key: str,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("role.read"))
) -> Dict[str, Any]:
    """
    Get a specific permission by key.
    
    Requires: role.read permission
    """
    try:
        service = PermissionService(session)
        result = await service.get_permission_by_key(permission_key)
        
        if not result.success:
            if result.warnings:  # Permission not found
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Permission '{permission_key}' not found"
                )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result.message
            )
        
        permission = result.data
        return {
            "id": str(permission.id),
            "key": permission.key,
            "description": permission.description,
            "category": permission.category,
            "is_system": permission.is_system_permission,
            "created_at": permission.created_at.isoformat() if permission.created_at else None
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting permission: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get permission"
        )


@router.post("/")
async def create_permission(
    request_body: CreatePermissionRequest,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("role.admin"))
) -> Dict[str, Any]:
    """
    Create a new permission.
    
    Requires: role.admin permission
    
    Request body:
    - key: Permission key (e.g., "resource.action")
    - description: Human-readable description
    - category: Permission category
    - is_system: Whether this is a system permission (default: false)
    """
    try:
        # Convert Pydantic model to dict
        request_data = request_body.model_dump()
        
        service = PermissionService(session)
        result = await service.create_permission(
            key=request_data["key"],
            description=request_data.get("description"),
            category=request_data.get("category", "custom"),
            is_system=False,
            created_by=current_user.id
        )
        
        if not result.success:
            if "DUPLICATE_PERMISSION" in result.errors:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=result.message
                )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result.message
            )
        
        permission = result.data
        return {
            "id": str(permission.id),
            "key": permission.key,
            "description": permission.description,
            "category": permission.category,
            "is_system": permission.is_system_permission,
            "created_at": permission.created_at.isoformat() if permission.created_at else None,
            "message": "Permission created successfully"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating permission: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create permission"
        )


@router.put("/{permission_id}")
async def update_permission(
    permission_id: UUID,
    request_body: UpdatePermissionRequest,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("role.admin"))
) -> Dict[str, Any]:
    """
    Update a permission.
    
    Requires: role.admin permission
    Note: System permissions cannot be modified
    """
    try:
        # Convert Pydantic model to dict
        update_data = request_body.model_dump(exclude_none=True)
        
        service = PermissionService(session)
        result = await service.update_permission(
            permission_id=permission_id,
            data=update_data,
            updated_by=current_user.id
        )
        
        if not result.success:
            if "PERMISSION_NOT_FOUND" in result.errors:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=result.message
                )
            if "PERMISSION_IMMUTABLE" in result.errors:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=result.message
                )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result.message
            )
        
        permission = result.data
        return {
            "id": str(permission.id),
            "key": permission.key,
            "description": permission.description,
            "category": permission.category,
            "is_system": permission.is_system_permission,
            "updated_at": permission.updated_at.isoformat() if permission.updated_at else None,
            "message": "Permission updated successfully"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating permission: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update permission"
        )


@router.delete("/{permission_id}")
async def delete_permission(
    permission_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("role.admin"))
) -> Dict[str, Any]:
    """
    Delete a permission.
    
    Requires: role.admin permission
    Note: System permissions cannot be deleted
    """
    try:
        service = PermissionService(session)
        result = await service.delete_permission(permission_id)
        
        if not result.success:
            if "PERMISSION_NOT_FOUND" in result.errors:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=result.message
                )
            if "PERMISSION_IMMUTABLE" in result.errors:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=result.message
                )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result.message
            )
        
        return {
            "success": True,
            "message": "Permission deleted successfully"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting permission: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete permission"
        )


# ============================================================================
# Permission Checking Endpoints
# ============================================================================

@router.post("/check")
async def check_permission(
    request_body: CheckPermissionRequest,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Check if a user has a specific permission.
    
    Request body:
    - permission_key: Permission to check (required)
    - user_id: User to check (optional, defaults to current user)
    - workspace_id: Workspace context (optional)
    """
    try:
        # Convert Pydantic model to dict
        request_data = request_body.model_dump()
        
        permission_key = request_data["permission_key"]
        
        # Validate permission key format
        RBACValidation.validate_permission_key_format(permission_key)
        
        # Default to current user if not specified
        user_id = request_data.get("user_id")
        if user_id:
            user_id = RBACValidation.validate_uuid_format(user_id, "user_id")
        else:
            user_id = current_user.id
        
        # Only allow checking own permissions unless admin
        if user_id != current_user.id:
            perm_service = PermissionService(session)
            admin_check = await perm_service.check_permission(
                user_id=current_user.id,
                permission_key="user.admin",
                account_id=current_user.account_id
            )
            if not admin_check.success or not admin_check.data:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cannot check permissions for other users"
                )
        
        workspace_id = request_body.get("workspace_id")
        if workspace_id:
            workspace_id = UUID(workspace_id)
        
        service = PermissionService(session)
        result = await service.check_permission(
            user_id=user_id,
            permission_key=permission_key,
            account_id=current_user.account_id,
            workspace_id=workspace_id
        )
        
        if not result.success:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result.message
            )
        
        return {
            "has_permission": result.data,
            "permission_key": permission_key,
            "user_id": str(user_id),
            "workspace_id": str(workspace_id) if workspace_id else None,
            "message": f"Permission {'granted' if result.data else 'denied'}"
        }
        
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid UUID format: {e}"
        )
    except Exception as e:
        logger.error(f"Error checking permission: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to check permission"
        )


@router.post("/check-batch")
async def check_permissions_batch(
    request_body: CheckPermissionsBatchRequest,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Check multiple permissions at once.
    
    Request body:
    - permission_keys: List of permissions to check (required)
    - user_id: User to check (optional, defaults to current user)
    - workspace_id: Workspace context (optional)
    """
    try:
        # Convert Pydantic model to dict
        request_data = request_body.model_dump()
        
        permission_keys = request_data["permission_keys"]
        # Validate permission keys
        permission_keys = PermissionValidation.validate_permission_batch(permission_keys)
        
        # Default to current user if not specified
        user_id = request_data.get("user_id")
        if user_id:
            user_id = RBACValidation.validate_uuid_format(user_id, "user_id")
        else:
            user_id = current_user.id
        
        # Only allow checking own permissions unless admin
        if user_id != current_user.id:
            perm_service = PermissionService(session)
            admin_check = await perm_service.check_permission(
                user_id=current_user.id,
                permission_key="user.admin",
                account_id=current_user.account_id
            )
            if not admin_check.success or not admin_check.data:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cannot check permissions for other users"
                )
        
        workspace_id = request_body.get("workspace_id")
        if workspace_id:
            workspace_id = UUID(workspace_id)
        
        service = PermissionService(session)
        result = await service.check_permissions_batch(
            user_id=user_id,
            permission_keys=permission_keys,
            account_id=current_user.account_id,
            workspace_id=workspace_id
        )
        
        if not result.success:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result.message
            )
        
        return {
            "permissions": result.data,
            "user_id": str(user_id),
            "workspace_id": str(workspace_id) if workspace_id else None,
            "summary": {
                "total_checked": len(permission_keys),
                "granted": sum(1 for v in result.data.values() if v),
                "denied": sum(1 for v in result.data.values() if not v)
            }
        }
        
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid UUID format: {e}"
        )
    except Exception as e:
        logger.error(f"Error checking permissions batch: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to check permissions"
        )


@router.get("/user/{user_id}")
async def get_user_permissions(
    user_id: UUID,
    workspace_id: Optional[UUID] = Query(None, description="Filter by workspace"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("user.read"))
) -> Dict[str, Any]:
    """
    Get all permissions for a user.
    
    Requires: user.read permission
    """
    try:
        # Only allow viewing own permissions unless admin
        if user_id != current_user.id:
            perm_service = PermissionService(session)
            admin_check = await perm_service.check_permission(
                user_id=current_user.id,
                permission_key="user.admin",
                account_id=current_user.account_id
            )
            if not admin_check.success or not admin_check.data:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cannot view permissions for other users"
                )
        
        service = PermissionService(session)
        result = await service.get_user_permissions(
            user_id=user_id,
            account_id=current_user.account_id,
            workspace_id=workspace_id
        )
        
        if not result.success:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result.message
            )
        
        return {
            "user_id": str(user_id),
            "permissions": result.data,
            "total": len(result.data),
            "workspace_id": str(workspace_id) if workspace_id else None
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting user permissions: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get user permissions"
        )