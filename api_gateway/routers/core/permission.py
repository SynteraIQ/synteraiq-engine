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
from core_platform.configuration.permission_loader import (
    get_all_permissions,
    get_permission_categories,
    get_permissions_grouped,
    get_permission_by_key
)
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

@router.get("/catalog")
async def get_permission_catalog(
    include_system: bool = Query(True, description="Include system permissions"),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("role.read"))
) -> Dict[str, Any]:
    """
    Get the complete catalog of available permissions grouped by category.

    Loads directly from permissions.json - KISS approach.
    No database, no sync, just read the file.

    Requires: role.read permission
    """
    logger.info(f"User {current_user.email} requesting permission catalog")

    try:
        # Load permissions grouped by category - simple!
        grouped = get_permissions_grouped()
        
        # Filter out system if not requested
        if not include_system:
            grouped = {k: v for k, v in grouped.items() if k not in ['system', 'audit']}
        
        # Convert to object format (UI expects object with category keys)
        permissions_dict = {}
        total_permissions = 0
        
        for cat_key, cat_data in grouped.items():
            # Transform permissions
            visible_perms = [
                {
                    "id": perm['key'],
                    "name": perm.get('ui_display_name', perm['name']),
                    "label": perm.get('ui_display_name', perm['name']),  # For RoleForm compatibility
                    "description": perm.get('description', '')
                }
                for perm in cat_data['permissions']
                if perm.get('ui_visible', True)
            ]
            
            if visible_perms:  # Only include categories with visible permissions
                permissions_dict[cat_key] = {
                    "group": cat_data['name'],
                    "group_key": cat_key,
                    "description": cat_data['description'],
                    "order": cat_data['ui_order'],
                    "permissions": visible_perms
                }
                total_permissions += len(visible_perms)
        
        logger.info(f"✅ Permission catalog: {total_permissions} permissions in {len(permissions_dict)} groups")

        return {
            "success": True,
            "data": {
                "permissions": permissions_dict,
                "summary": {
                    "total_permissions": total_permissions,
                    "total_categories": len(permissions_dict),
                    "categories": list(permissions_dict.keys())
                }
            }
        }

    except Exception as e:
        logger.error(f"Error getting permission catalog: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve permission catalog"
        )

@router.get("")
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
    logger.info(f"User {current_user.email} listing permissions with filters: category={category}, is_system={is_system}, search={search}")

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

        logger.info(f"Successfully retrieved {len(permission_items)} permissions for user {current_user.email}")

        return {
            "success": True,
            "data": permission_items,
            "message": f"Found {len(permission_items)} permissions",
            "meta": {
                "pagination": {
                    "page": page,
                    "page_size": page_size,
                    "total": total,
                    "total_pages": total_pages,
                    "has_next": has_next,
                    "has_prev": has_prev
                }
            }
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error listing permissions: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred while listing permissions"
        )


@router.get("/{permission_key:path}")
async def get_permission(
    permission_key: str,
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("role.read"))
) -> Dict[str, Any]:
    """
    Get a specific permission by key from permissions.json.

    Requires: role.read permission
    """
    logger.info(f"User {current_user.email} fetching permission: {permission_key}")

    # Handle edge cases
    if not permission_key or permission_key in ['catalog/', 'catalog']:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Invalid permission key: '{permission_key}'. Did you mean to call /catalog endpoint?"
        )

    try:
        # Load from JSON - simple!
        permission = get_permission_by_key(permission_key)

        if not permission:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Permission '{permission_key}' not found"
            )

        return {
            "key": permission['key'],
            "name": permission['name'],
            "description": permission.get('description', ''),
            "category": permission.get('category', ''),
            "ui_visible": permission.get('ui_visible', True),
            "ui_display_name": permission.get('ui_display_name', permission['name'])
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting permission: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get permission"
        )


# Permissions are defined in permissions.json only
# No create/update/delete endpoints - edit the JSON file directly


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

        service = PermissionService(session)
        result = await service.check_permission(
            user_id=user_id,
            permission_key=permission_key,
            account_id=current_user.account_id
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

        service = PermissionService(session)
        result = await service.check_permissions_batch(
            user_id=user_id,
            permission_keys=permission_keys,
            account_id=current_user.account_id
        )

        if not result.success:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result.message
            )

        return {
            "permissions": result.data,
            "user_id": str(user_id),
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
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("user.read"))
) -> Dict[str, Any]:
    """
    Get all permissions for a user (account-level).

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
            account_id=current_user.account_id
        )

        if not result.success:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result.message
            )

        return {
            "user_id": str(user_id),
            "permissions": result.data,
            "total": len(result.data)
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting user permissions: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get user permissions"
        )
