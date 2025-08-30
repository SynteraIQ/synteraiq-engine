"""
Role Router - Clean Architecture

No Pydantic models in router signatures.
Uses plain dictionaries for request/response.
Validation through dedicated validator layer.
"""

import logging
from typing import List, Optional, Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Body
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import get_current_user, CurrentUser
from core_platform.db.async_session import get_async_session
from core_platform.services.core.role_service import RoleService
from api_gateway.mappers.core.role_mapper import RoleMapper
from api_gateway.validators.role_validator import RoleValidator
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

@router.get("/")
async def list_roles(
    include_system: bool = True,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """List all roles available to the current account."""
    try:
        service = RoleService(session)
        
        roles = await service.list_roles(
            account_id=current_user.account_id,
            include_system=include_system
        )
        
        # Transform to response format
        return RoleMapper.to_list_response(roles)
        
    except Exception as e:
        logger.error(f"Error listing roles: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{role_id}")
async def get_role(
    role_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get a specific role by ID."""
    try:
        service = RoleService(session)
        role = await service.get_role(role_id)
        
        if not role:
            raise HTTPException(
                status_code=404,
                detail=f"Role {role_id} not found"
            )
        
        # Check access - system roles are accessible to all, custom roles only to same account
        if not role.is_system_role and role.account_id:
            if role.account_id != current_user.account_id:
                raise HTTPException(
                    status_code=403,
                    detail="Access denied to this role"
                )
        
        # Transform to response format
        return RoleMapper.to_response_dict(role)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting role: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/", status_code=201)
async def create_role(
    request_body: Dict[str, Any] = Body(...),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Create a new custom role for the account."""
    try:
        if not current_user.account_id:
            raise HTTPException(
                status_code=400,
                detail="Account ID is required to create roles"
            )
        
        # Validate request using validator
        is_valid, validated_data, error_msg = RoleValidator.validate_create(request_body)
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


@router.post("/assign")
async def assign_role_to_user(
    request_body: Dict[str, Any] = Body(...),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Assign a role to a user."""
    try:
        # Validate request
        is_valid, validated_data, error_msg = RoleValidator.validate_assign(request_body)
        if not is_valid:
            raise HTTPException(
                status_code=422,
                detail=f"Validation error: {error_msg}"
            )
        
        service = RoleService(session)
        
        # Get role name for response
        role = await service.get_role(UUID(validated_data["role_id"]))
        
        await service.assign_role_to_user(
            user_id=UUID(validated_data["user_id"]),
            role_id=UUID(validated_data["role_id"]),
            scope=validated_data.get("scope", "account"),
            workspace_id=UUID(validated_data["workspace_id"]) if validated_data.get("workspace_id") else None,
            assigned_by=current_user.id
        )
        
        return {
            "success": True,
            "message": "Role assigned successfully",
            "user_id": validated_data["user_id"],
            "role_id": validated_data["role_id"],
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
async def remove_role_from_user(
    user_id: UUID,
    role_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Remove a role from a user."""
    try:
        service = RoleService(session)
        
        success = await service.remove_role_from_user(
            user_id=user_id,
            role_id=role_id
        )
        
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
async def get_user_roles(
    user_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get all roles assigned to a user."""
    try:
        service = RoleService(session)
        roles = await service.get_user_roles(user_id)
        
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
async def check_permission(
    request_body: Dict[str, Any] = Body(...),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Check if a user has a specific permission.
    
    This endpoint is used by the UI to check permissions dynamically.
    """
    try:
        # Validate request
        is_valid, validated_data, error_msg = RoleValidator.validate_permission_check(request_body)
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