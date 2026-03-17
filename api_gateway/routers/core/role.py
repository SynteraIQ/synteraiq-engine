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
from sqlalchemy.exc import IntegrityError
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
from api_gateway.utils.pagination_helper import build_paginated_response
from core_platform.exceptions import (
    ResourceNotFoundException,
    DuplicateResourceException,
    ValidationException
)

from core_platform.services.core.user_role_service import UserRoleService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/roles", tags=["Roles"])


def _log_integrity_error(e: IntegrityError, operation: str, role_name: Optional[str] = None) -> None:
    """Log IntegrityError with optional PG details for diagnostics."""
    orig = getattr(e, "orig", None)
    pgcode = getattr(orig, "pgcode", None) if orig else None
    name_ctx = f" name={role_name!r}" if role_name else ""
    logger.warning(
        "Constraint violation on %s%s: %s (pgcode=%s)",
        operation, name_ctx, e, pgcode,
        exc_info=False,
    )


# ============================================================================
# Endpoints
# ============================================================================

@router.get("")
@limiter.limit("60 per minute")  # Read operations
async def list_roles(
    request: Request,
    include_system: bool = Query(True, description="Include system roles"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    search: Optional[str] = Query(None, description="Search by name or description"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """List all roles for the current account with pagination.

    Supports:
    - Database-level pagination for efficiency
    - Filter by system roles
    - Text search by name or description

    All roles are account-level only (no workspace scoping).

    Requires: role.read permission"""
    handler = ServiceHandler(session, current_user)

    try:
        from core_platform.repositories.core.role import RoleRepository
        role_repo = RoleRepository(session)

        # Get paginated roles with database-level pagination
        roles, total, total_pages = await role_repo.find_by_account_with_pagination(
            account_id=current_user.account_id,
            page=page,
            page_size=page_size,
            include_system=include_system,
            search=search,
            load_permissions=True
        )

        # Get user counts for the paginated roles
        service = RoleService(session)
        role_ids = [role.id for role in roles]
        user_counts = await service.get_role_user_counts(role_ids, session) if role_ids else {}

        # Attach user_count to each role
        for role in roles:
            role.user_count = user_counts.get(role.id, 0)

        # Transform to response format
        items = [RoleMapper.to_response_dict(role) for role in roles]

        return build_paginated_response(
            handler=handler,
            data=items,
            message=f"Found {len(items)} roles",
            page=page,
            page_size=page_size,
            total=total,
            filters_applied={
                "include_system": include_system,
                "search": search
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
    current_user: CurrentUser = Depends(get_current_user)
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


@router.post("")  # Returns 200 to match frontend expectation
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

        # Commit before returning so any commit failure (e.g. constraint) is surfaced
        # before the client receives success; dependency cleanup commit is then a no-op.
        try:
            await session.commit()
            logger.info("Role created and committed: %s (%s)", role.name, role.id)
        except IntegrityError as e:
            await session.rollback()
            _log_integrity_error(e, "role create", validated_data.get("name"))
            raise HTTPException(
                status_code=409,
                detail="Role with this name or slug already exists for this account. Use a different name or edit the existing role."
            ) from e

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
        handler = ServiceHandler(session, current_user)
        return handler.success_response(
            data=RoleMapper.to_response_dict(role),
            message=f"Role '{role.name}' created successfully"
        )

    except DuplicateResourceException as e:
        raise HTTPException(status_code=409, detail=str(e))
    except IntegrityError as e:
        _log_integrity_error(e, "role create", None)
        raise HTTPException(
            status_code=409,
            detail="Role with this name or slug already exists for this account. Use a different name or edit the existing role."
        ) from e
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
        handler = ServiceHandler(session, current_user)
        return handler.success_response(
            data=result.data["role"],
            message=result.message
        )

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

        # Assign role at account level only
        assignment_result = await service.assign_role_to_user(
            user_id=UUID(validated_data["user_id"]),
            role_id=UUID(validated_data["role_id"]),
            account_id=current_user.account_id,
            scope="account",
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
                    "scope": "account",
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
