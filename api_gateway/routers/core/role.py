"""
Role Router - Clean Architecture

Uses Pydantic models for request validation to generate proper Swagger documentation.
Validation through dedicated validator layer.
"""

import logging
from typing import List, Optional, Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Body, Request, Response, Query
from pydantic import BaseModel, Field

from api_gateway.dependencies.auth import get_current_user, CurrentUser
from api_gateway.dependencies.common import get_request_id, get_client_ip, get_user_agent
from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.utils.audit import audit_logger, AuditAction
from api_gateway.middleware.authorization import PermissionChecker
from sqlalchemy.ext.asyncio import AsyncSession
from core_platform.db.async_session import get_async_session
from api_gateway.middleware.cache import add_cache_headers, CacheControl
from api_gateway.middleware.rate_limit import limiter
from core_platform.services.core.role_service import RoleService
from api_gateway.mappers.core.role import RoleMapper
from api_gateway.validators.core import RoleValidator
from api_gateway.contracts.v1.core.role import (
    CreateRoleRequest,
    UpdateRoleRequest,
    AssignRoleRequest,
    PermissionCheckRequest
)
from core_platform.exceptions import (
    ResourceNotFoundException,
    DuplicateResourceException,
    ValidationException
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/roles", tags=["Roles"])


# ============================================================================
# Endpoints
# ============================================================================

@router.get("")
@limiter.limit("60 per minute")  # Read operations
async def list_roles(
    request: Request,
    workspace_id: Optional[UUID] = Query(None, description="Filter by workspace ID (optional)"),
    include_system: bool = Query(True, description="Include system roles"),
    include_parent_roles: bool = Query(True, description="Include account-level roles when filtering by workspace"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("role.read"))
) -> Dict[str, Any]:
    """List roles based on user's permissions.

    - Account Admins: See all roles across all workspaces
    - Workspace Admins: See roles for their workspace(s)
    - Others: See roles they have access to

    Requires: role.read permission"""
    handler = ServiceHandler(session, current_user)

    try:
        service = RoleService(session)

        # Check if user has account-level admin role
        from core_platform.services.core.user_role_service import UserRoleService
        user_role_service = UserRoleService(session)
        user_roles_result = await user_role_service.get_user_roles(
            user_id=current_user.id,
            account_id=current_user.account_id
        )

        # Check if user has account_admin role or similar high-level role
        is_account_admin = False
        if user_roles_result.success and user_roles_result.data:
            roles = user_roles_result.data.get('roles', [])
            is_account_admin = any(
                role.get('role_slug') in ['account_admin', 'super_admin', 'owner']
                for role in roles
            )

        # Determine filtering based on user's role
        filter_workspace_id = None
        if not is_account_admin:
            # Non-account admins see only their workspace roles
            filter_workspace_id = workspace_id or current_user.workspace_id
        elif workspace_id:
            # Account admin can optionally filter by workspace
            filter_workspace_id = workspace_id

        # Get all roles with user counts
        roles = await service.list_roles(
            account_id=current_user.account_id,
            workspace_id=filter_workspace_id,
            include_parent_roles=include_parent_roles if filter_workspace_id else True,
            include_system=include_system,
            include_user_counts=True  # Include user count for each role
        )

        # Calculate pagination
        total = len(roles)
        total_pages = (total + page_size - 1) // page_size if total > 0 else 1
        has_next = page < total_pages
        has_prev = page > 1

        # Paginate roles
        start_idx = (page - 1) * page_size
        end_idx = start_idx + page_size
        paginated_roles = roles[start_idx:end_idx]

        # Transform to response format
        items = [RoleMapper.to_response_dict(role) for role in paginated_roles]

        return handler.success_response(
            data=items,
            message=f"Found {len(items)} roles",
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

    except Exception as e:
        logger.error(f"Error listing roles: {e}")
        handler.error_response(str(e), "ROLE_LIST_ERROR", 500)


@router.get("/{role_id}")
@limiter.limit("60 per minute")  # Read operations
async def get_role(
    request: Request,
    role_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("role.read"))
) -> Dict[str, Any]:
    """Get a specific role by ID.

    Requires: role.read permission"""
    try:
        service = RoleService(session)
        role = await service.get_role(role_id)
        
        if not role:
            raise HTTPException(
                status_code=404,
                detail=f"Role {role_id} not found"
            )
        
        # Check access - system roles are accessible to all, custom roles only to same account
        if not role.is_system and role.account_id:
            if role.account_id != current_user.account_id:
                raise HTTPException(
                    status_code=403,
                    detail="Access denied to this role"
                )
        
        # Add cache headers for role data
        # if response:
            # Cache headers handled by middleware
        
        # Transform to response format
        return RoleMapper.to_response_dict(role)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting role: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("", status_code=201)
@limiter.limit("20 per minute")  # Role creation
async def create_role(
    request: Request,
    request_body: CreateRoleRequest,
    session: AsyncSession = Depends(get_async_session),
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    user_agent: str = Depends(get_user_agent),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("role.create"))
) -> Dict[str, Any]:
    """Create a new custom role for the account.

    Requires: role.create permission"""
    try:
        if not current_user.account_id:
            raise HTTPException(
                status_code=400,
                detail="Account ID is required to create roles"
            )
        
        # Convert Pydantic model to dict for validator
        request_dict = request_body.model_dump()
        
        # Validate request using validator
        is_valid, validated_data, error_msg = RoleValidator.validate_create(request_dict)
        if not is_valid:
            raise HTTPException(
                status_code=422,
                detail=f"Validation error: {error_msg}"
            )
        
        service = RoleService(session)
        
        role = await service.create_role(
            name=validated_data["name"],
            account_id=current_user.account_id,
            description=validated_data.get("description"),
            permissions=validated_data.get("permissions", []),
            created_by=current_user.id
        )
        
        # Audit log role creation (non-blocking)
        try:
            audit_logger.log(
                action=AuditAction.ROLE_CREATE,
                user_id=current_user.id,
                account_id=current_user.account_id,
                entity_type="role",
                entity_id=role.id,
                ip_address=client_ip,
                user_agent=user_agent,
                request_id=request_id,
                details={
                    "role_name": validated_data["name"],
                    "permissions_count": len(validated_data.get("permissions", [])),
                    "description": validated_data.get("description"),
                    "created_by": current_user.email
                }
            )
        except Exception as e:
            logger.warning(f"Failed to audit role creation: {e}")
            # Continue without failing the operation
        
        # Transform to response format
        return RoleMapper.to_response_dict(role)
        
    except DuplicateResourceException as e:
        raise HTTPException(status_code=409, detail=str(e))
    except ValidationException as e:
        raise HTTPException(status_code=422, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating role: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/{role_id}")
@limiter.limit("20 per minute")  # Role update
async def update_role(
    request: Request,
    role_id: UUID,
    request_body: UpdateRoleRequest,
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    user_agent: str = Depends(get_user_agent),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("role.update"))
) -> Dict[str, Any]:
    """Update an existing custom role.

    Requires: role.update permission"""
    try:
        # Initialize service with session
        service = RoleService(session)

        # Prepare update data
        update_data = {
            "updated_by": current_user.id
        }

        # Only include fields that were provided
        if request_body.name is not None:
            update_data["name"] = request_body.name
        if request_body.description is not None:
            update_data["description"] = request_body.description
        if request_body.permissions is not None:
            update_data["permissions"] = request_body.permissions

        # Call service to update role
        result = await service.update(role_id, update_data)

        if not result.success:
            if "ROLE_NOT_FOUND" in result.errors:
                raise HTTPException(status_code=404, detail=f"Role {role_id} not found")
            elif "ROLE_IMMUTABLE" in result.errors:
                raise HTTPException(status_code=403, detail="Cannot modify system roles")
            else:
                raise HTTPException(status_code=400, detail=result.message)

        # Audit log role update (non-blocking)
        try:
            audit_logger.log(
                action=AuditAction.ROLE_UPDATE,
                user_id=current_user.id,
                account_id=current_user.account_id,
                entity_type="role",
                entity_id=role_id,
                ip_address=client_ip,
                user_agent=user_agent,
                request_id=request_id,
                details={
                    "role_id": str(role_id),
                    "changes": update_data,
                    "updated_by": current_user.email
                }
            )
        except Exception as e:
            logger.warning(f"Failed to audit role update: {e}")
            # Continue without failing the operation

        # The service returns a dict with the role data already transformed
        return result.data["role"]

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating role: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/{role_id}")
@limiter.limit("20 per minute")  # Role deletion - destructive operation
async def delete_role(
    request: Request,
    role_id: UUID,
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    user_agent: str = Depends(get_user_agent),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("role.delete"))
) -> Dict[str, Any]:
    """Delete a custom role (soft delete).

    Cannot delete:
    - System roles (returns 403)
    - Roles assigned to users (returns 409)

    Requires: role.delete permission"""
    handler = ServiceHandler(session, current_user)

    try:
        # Initialize service with session
        service = RoleService(session)

        # Call service to delete role (soft delete)
        result = await service.delete(role_id)

        if not result.success:
            # Handle specific error cases
            if "ROLE_NOT_FOUND" in result.errors:
                raise HTTPException(
                    status_code=404,
                    detail={
                        "message": f"Role {role_id} not found",
                        "code": "ROLE_NOT_FOUND",
                        "field": "role_id"
                    }
                )
            elif "ROLE_IMMUTABLE" in result.errors:
                raise HTTPException(
                    status_code=403,
                    detail={
                        "message": "Cannot delete system roles",
                        "code": "ROLE_IMMUTABLE",
                        "field": "role_id",
                        "suggestions": ["System roles are protected and cannot be deleted"]
                    }
                )
            elif "ROLE_IN_USE" in result.errors:
                # Role is assigned to users
                assigned_count = result.metadata.get("assigned_users_count", 0)
                raise HTTPException(
                    status_code=409,
                    detail={
                        "message": f"Cannot delete role that is assigned to {assigned_count} user(s)",
                        "code": "ROLE_IN_USE",
                        "field": "role_id",
                        "metadata": {
                            "assigned_users_count": assigned_count
                        },
                        "suggestions": [
                            "Remove this role from all users before deleting",
                            "Use the /roles/assign endpoint to manage role assignments"
                        ]
                    }
                )
            else:
                # Generic error
                raise HTTPException(
                    status_code=400,
                    detail={
                        "message": result.message,
                        "code": "DELETE_FAILED",
                        "errors": result.errors
                    }
                )

        # Success - audit log role deletion
        try:
            audit_logger.log(
                action=AuditAction.ROLE_DELETE,
                user_id=current_user.id,
                account_id=current_user.account_id,
                entity_type="role",
                entity_id=role_id,
                ip_address=client_ip,
                user_agent=user_agent,
                request_id=request_id,
                success=True,
                details={
                    "role_id": str(role_id),
                    "deleted_by": current_user.email,
                    "soft_delete": True
                }
            )
        except Exception as e:
            logger.warning(f"Failed to audit role deletion: {e}")
            # Continue without failing the operation

        return handler.success_response(
            data={"deleted": True},
            message=f"Role {role_id} deleted successfully",
            meta={"role_id": str(role_id), "soft_delete": True}
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting role {role_id}: {e}", exc_info=True)
        return handler.error_response(
            message="An unexpected error occurred while deleting the role",
            code="SYSTEM_ERROR",
            status_code=500
        )


@router.post("/assign")
@limiter.limit("30 per minute")  # Role assignment operations
async def assign_role_to_user(
    request: Request,
    request_body: AssignRoleRequest,
    session: AsyncSession = Depends(get_async_session),
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    user_agent: str = Depends(get_user_agent),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Assign a role to a user."""
    try:
        # Convert Pydantic model to dict for validator
        request_dict = request_body.model_dump()
        
        # Validate request
        is_valid, validated_data, error_msg = RoleValidator.validate_assign(request_dict)
        if not is_valid:
            raise HTTPException(
                status_code=422,
                detail=f"Validation error: {error_msg}"
            )
        
        service = RoleService(session)
        
        # Get role name for response
        role = await service.get_role(UUID(validated_data["role_id"]))
        
        # Determine workspace_id based on scope
        scope = validated_data.get("scope", "account")
        workspace_id = None
        if scope == "workspace" and validated_data.get("workspace_id"):
            workspace_id = UUID(validated_data["workspace_id"])
        
        # Debug logging
        logger.info(f"Role assignment - scope: {scope}, requested_workspace_id: {validated_data.get('workspace_id')}, final_workspace_id: {workspace_id}, account_id: {current_user.account_id}")
        
        
        assignment_result = await service.assign_role_to_user(
            user_id=UUID(validated_data["user_id"]),
            role_id=UUID(validated_data["role_id"]),
            account_id=current_user.account_id,
            scope=scope,
            workspace_id=workspace_id,
            assigned_by=current_user.id
        )
        
        # Check if assignment was successful
        if not assignment_result.success:
            logger.error(f"Role assignment failed: {assignment_result.message}, errors: {assignment_result.errors}")
            raise HTTPException(
                status_code=400,
                detail={
                    "message": f"Failed to assign role: {assignment_result.message}",
                    "errors": assignment_result.errors,
                    "details": assignment_result.metadata
                }
            )
        
        # Audit log role assignment (non-blocking)
        try:
            audit_logger.log(
                action=AuditAction.ROLE_ASSIGN,
                user_id=current_user.id,
                account_id=current_user.account_id,
                entity_type="user_role",
                entity_id=str(validated_data["user_id"]),
                ip_address=client_ip,
                user_agent=user_agent,
                request_id=request_id,
                details={
                    "target_user_id": str(validated_data["user_id"]),
                    "role_id": str(validated_data["role_id"]),
                    "role_name": role.name if role else "Unknown",
                    "scope": scope,
                    "workspace_id": str(workspace_id) if workspace_id else None,
                    "assigned_by": current_user.email
                }
            )
        except Exception as e:
            logger.warning(f"Failed to audit role assignment: {e}")
            # Continue without failing the operation
        
        # Check if role was already assigned
        if assignment_result.data and assignment_result.data.get("already_assigned"):
            return {
                "success": True,
                "message": "Role was already assigned to this user",
                "user_id": str(validated_data["user_id"]),
                "role_id": str(validated_data["role_id"]),
                "role_name": role.name if role else None,
                "already_assigned": True
            }
        
        return {
            "success": True,
            "message": "Role assigned successfully",
            "user_id": str(validated_data["user_id"]),
            "role_id": str(validated_data["role_id"]),
            "role_name": role.name if role else None
        }
        
    except ValidationException as e:
        raise HTTPException(status_code=422, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error assigning role: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/assign")
@limiter.limit("30 per minute")  # Role removal operations
async def remove_role_from_user(
    request: Request,
    user_id: UUID,
    role_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    user_agent: str = Depends(get_user_agent),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Remove a role from a user."""
    try:
        service = RoleService(session)
        
        # Get role info before removal for audit
        role = await service.get_role(role_id)
        
        success = await service.remove_role_from_user(
            user_id=user_id,
            role_id=role_id
        )
        
        # Audit log role removal (non-blocking)
        try:
            audit_logger.log(
                action=AuditAction.ROLE_REMOVE,
                user_id=current_user.id,
                account_id=current_user.account_id,
                entity_type="user_role",
                entity_id=user_id,
                success=success,
                ip_address=client_ip,
                user_agent=user_agent,
                request_id=request_id,
                details={
                    "target_user_id": str(user_id),
                    "role_id": str(role_id),
                    "role_name": role.name if role else "Unknown",
                    "removed_by": current_user.email
                }
            )
        except Exception as e:
            logger.warning(f"Failed to audit role removal: {e}")
            # Continue without failing the operation
        
        return {
            "success": success,
            "message": "Role removed successfully" if success else "Failed to remove role"
        }
        
    except ResourceNotFoundException as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"Error removing role: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/user/{user_id}")
@limiter.limit("60 per minute")  # Read operations
async def get_user_roles(
    request: Request,
    user_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
) -> Dict[str, Any]:
    """Get all roles assigned to a user."""
    try:
        service = RoleService(session)
        roles = await service.get_user_roles(user_id)
        
        # Add cache headers for user roles
        # if response:
            # Cache headers handled by middleware
        
        return {
            "user_id": str(user_id),
            "roles": [RoleMapper.to_response_dict(role) for role in roles],
            "total": len(roles)
        }
        
    except Exception as e:
        logger.error(f"Error getting user roles: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================================
# Permission Check Endpoint (for UI compatibility)
# ============================================================================

@router.post("/permission-check")
@limiter.limit("100 per minute")  # High frequency for UI permission checks
async def check_permission(
    request: Request,
    request_body: PermissionCheckRequest,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Check if a user has a specific permission.
    
    This endpoint is used by the UI to check permissions dynamically.
    """
    try:
        # Convert Pydantic model to dict for validator
        request_dict = request_body.model_dump()
        
        # Validate request
        is_valid, validated_data, error_msg = RoleValidator.validate_permission_check(request_dict)
        if not is_valid:
            raise HTTPException(
                status_code=422,
                detail=f"Validation error: {error_msg}"
            )
        
        # Use current user's ID if not specified
        user_id = UUID(validated_data["user_id"]) if validated_data.get("user_id") else current_user.id
        
        # Initialize Role service
        service = RoleService(session)
        
        # Check permission
        has_permission, role_names, message = await service.check_user_permission(
            user_id=user_id,
            permission_key=validated_data["permission_key"],
            resource_type=validated_data.get("resource_type"),
            resource_id=UUID(validated_data["resource_id"]) if validated_data.get("resource_id") else None
        )
        
        return {
            "has_permission": has_permission,
            "permission_key": validated_data["permission_key"],
            "user_id": str(user_id),
            "roles": role_names,
            "message": message
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error checking permission: {e}")
        raise HTTPException(status_code=500, detail=str(e))