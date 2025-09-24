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

@router.get("/catalog")
@router.get("/catalog/")  # Handle trailing slash
async def get_permission_catalog(
    include_system: bool = Query(False, description="Include system and telemetry permissions"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("role.read"))
) -> Dict[str, Any]:
    """
    Get the complete catalog of available permissions grouped by category.

    Returns all system permissions organized by their categories with
    metadata including risk levels, dependencies, and descriptions.

    Requires: role.read permission
    """
    logger.info(f"User {current_user.email} requesting permission catalog")

    try:
        # Get the permission registry instance
        permission_registry = registry

        # Get all permission definitions from the registry
        all_permissions = permission_registry.get_all()

        # Group permissions by category with enhanced metadata - properly ordered
        permission_groups = {
            "account": {
                "group": "Account",
                "group_key": "account",
                "description": "Permissions related to account operations",
                "icon": "building",
                "order": 1,
                "permissions": []
            },
            "workspace": {
                "group": "Workspace",
                "group_key": "workspace",
                "description": "Permissions related to workspace operations",
                "icon": "briefcase",
                "order": 2,
                "permissions": []
            },
            "department": {
                "group": "Department",
                "group_key": "department",
                "description": "Permissions related to department operations",
                "icon": "sitemap",
                "order": 3,
                "permissions": []
            },
            "role": {
                "group": "Roles",
                "group_key": "role",
                "description": "Permissions related to role and permission management",
                "icon": "shield",
                "order": 4,
                "permissions": []
            },
            "user": {
                "group": "User",
                "group_key": "user",
                "description": "Permissions related to user operations",
                "icon": "users",
                "order": 5,
                "permissions": []
            },
            "budget": {
                "group": "Budget",
                "group_key": "budget",
                "description": "Budget management and planning",
                "icon": "dollar-sign",
                "order": 6,
                "permissions": []
            },
            "capex.aop": {
                "group": "CapEx - AOP",
                "group_key": "capex.aop",
                "description": "Annual Operating Plan management",
                "icon": "calendar",
                "order": 7,
                "permissions": []
            },
            "capex.project": {
                "group": "CapEx - Projects",
                "group_key": "capex.project",
                "description": "CapEx project management",
                "icon": "folder-open",
                "order": 8,
                "permissions": []
            },
            "capex.proposal": {
                "group": "CapEx - Proposals",
                "group_key": "capex.proposal",
                "description": "CapEx proposal management",
                "icon": "file-text",
                "order": 9,
                "permissions": []
            },
            "capex.approval": {
                "group": "CapEx - Approvals",
                "group_key": "capex.approval",
                "description": "CapEx approval workflow",
                "icon": "check-circle",
                "order": 10,
                "permissions": []
            },
            "templates": {
                "group": "Templates",
                "group_key": "templates",
                "description": "Document and workflow templates",
                "icon": "file-copy",
                "order": 11,
                "permissions": []
            },
            "knowledge": {
                "group": "Knowledge",
                "group_key": "knowledge",
                "description": "Knowledge base and documentation",
                "icon": "book",
                "order": 12,
                "permissions": []
            },
            "workflow": {
                "group": "Workflow",
                "group_key": "workflow",
                "description": "Workflow operations",
                "icon": "git-branch",
                "order": 13,
                "permissions": []
            },
            "system": {
                "group": "System",
                "group_key": "system",
                "description": "System-level administrative permissions",
                "icon": "settings",
                "order": 999,
                "permissions": []
            },
            "telemetry": {
                "group": "Telemetry",
                "group_key": "telemetry",
                "description": "System telemetry and monitoring",
                "icon": "activity",
                "order": 1000,
                "permissions": []
            }
        }

        # Process each permission and add to appropriate group
        for perm_def in all_permissions.values():
            # Determine the category
            category = perm_def.category

            # Skip system and telemetry permissions if not requested
            if not include_system and category in ['system', 'telemetry']:
                continue

            # Special handling for CapEx permissions
            if category == 'capex':
                # First check if it's budget related - should go to budget category
                if 'budget' in perm_def.key:
                    category = 'budget'
                # Check if it's proposal, approval, AOP, or project related
                elif 'aop' in perm_def.key:
                    category = 'capex.aop'
                elif 'project' in perm_def.key:
                    category = 'capex.project'
                elif 'proposal' in perm_def.key:
                    category = 'capex.proposal'
                elif 'approval' in perm_def.key or 'approve' in perm_def.key or 'reject' in perm_def.key:
                    category = 'capex.approval'
                else:
                    category = 'capex.proposal'  # Default to proposal

            # Budget and Templates stay in their own categories
            # No special handling needed as they should already be categorized correctly

            # Initialize category if not exists
            if category not in permission_groups:
                # Skip unknown categories if system/telemetry are excluded
                if not include_system and category not in permission_groups:
                    continue
                permission_groups[category] = {
                    "group": category.title().replace('_', ' ').replace('.', ' - '),
                    "group_key": category,
                    "description": f"Permissions for {category}",
                    "icon": "folder",
                    "order": 100,
                    "permissions": []
                }

            # Build permission entry
            permission_entry = {
                "id": perm_def.key,
                "name": perm_def.name,
                "description": perm_def.description,
                "dependencies": perm_def.dependencies,
            }

            # Add implies if present
            if perm_def.implies:
                permission_entry["implies"] = perm_def.implies

            permission_groups[category]["permissions"].append(permission_entry)

        # Filter out System and Telemetry if not requested
        if not include_system:
            permission_groups.pop('system', None)
            permission_groups.pop('telemetry', None)

        # Convert to list format and sort by order
        permissions_list = sorted(
            [group for group in permission_groups.values() if group["permissions"]],
            key=lambda x: x["order"]
        )

        # Calculate metadata
        total_permissions = sum(len(group["permissions"]) for group in permissions_list)

        logger.info(f"Permission catalog retrieved successfully: {total_permissions} permissions in {len(permissions_list)} groups")

        return {
            "success": True,
            "data": {
                "permissions": permissions_list,
                "metadata": {
                    "total_permissions": total_permissions,
                    "total_groups": len(permissions_list),
                    "version": "1.0.0",
                    "last_updated": "2024-01-21T10:30:00Z"
                }
            }
        }

    except Exception as e:
        logger.error(f"Error getting permission catalog: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve permission catalog"
        )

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
    logger.info(f"User {current_user.email} accessing permission registry with level={level}, category={category}")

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
        
        logger.info(f"Registry returned {len(permissions_data)} permissions for user {current_user.email}")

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
    logger.info(f"Admin {current_user.email} initiating permission registry sync")

    try:
        result = await registry.sync_to_database(session)

        if not result.success:
            logger.error(f"Registry sync failed: {result.message}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result.message
            )

        logger.info(f"Registry sync completed successfully: {result.data}")
        return result.data if result.data else {"message": "Registry synchronized successfully"}
        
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
    logger.info(f"User {current_user.email} fetching permission: {permission_key}")

    # Handle edge cases where permission_key might be invalid
    if not permission_key or permission_key in ['catalog/', 'catalog']:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Invalid permission key: '{permission_key}'. Did you mean to call /catalog endpoint?"
        )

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
        if not permission:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Permission '{permission_key}' not found"
            )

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