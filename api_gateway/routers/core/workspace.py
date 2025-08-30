"""
Workspace Router - Clean Architecture Implementation

Clean architecture pattern:
- No Pydantic models in router signatures
- All business logic in service layer
- Uses Dict[str, Any] for request/response
- Validator handles input validation
- Mapper transforms service results
"""

import logging
from typing import Dict, Any, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status, Body, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import get_current_user, CurrentUser
from api_gateway.dependencies.common import get_request_id, get_client_ip, get_user_agent
from api_gateway.utils.audit import audit_logger, AuditAction
from api_gateway.middleware.cache import add_cache_headers, CacheControl
from api_gateway.middleware.rate_limit import limiter
from core_platform.db.async_session import get_async_session
from api_gateway.validators.core.workspace import WorkspaceValidator
from api_gateway.mappers.core.workspace import WorkspaceMapper
from core_platform.services.core.workspace_service import WorkspaceService
from core_platform.services.core.rbac_service import RbacService
from core_platform.exceptions.business import (
    ResourceNotFoundException,
    DuplicateResourceException,
    ValidationException
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/workspaces", tags=["Workspaces"])


# ============================================================================
# List Workspaces
# ============================================================================

@router.get("")
@limiter.limit("60 per minute")  # List operations
async def list_workspaces(
    request: Request,
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> Dict[str, Any]:
    """List all workspaces for the current account."""
    try:
        logger.info(f"Listing workspaces for user: {current_user.email}")
        
        # Check permission
        rbac_service = RbacService(session, current_user.id)
        has_permission = await rbac_service.check_permission("workspace.read")
        
        if not has_permission:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": "Permission denied to list workspaces",
                    "code": "PERMISSION_DENIED"
                }
            )
        
        # Validate filters
        is_valid, validated_filters, error_msg = WorkspaceValidator.validate_list_filters(
            page=page,
            page_size=page_size,
            is_active=is_active,
            account_id=str(current_user.account_id)
        )
        
        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": error_msg,
                    "code": "VALIDATION_ERROR"
                }
            )
        
        # Get workspaces from service
        workspace_service = WorkspaceService(session)
        result = await workspace_service.list_workspaces(
            account_id=current_user.account_id,
            is_active=validated_filters["is_active"],
            limit=validated_filters["page_size"],
            offset=(validated_filters["page"] - 1) * validated_filters["page_size"]
        )
        
        # Transform to response using mapper
        response = WorkspaceMapper.to_list_response_dict(
            workspaces=result.get("workspaces", []),
            total=result.get("total", 0)
        )
        
        # Add pagination metadata
        response["page"] = page
        response["page_size"] = page_size
        response["total_pages"] = (response["total"] + page_size - 1) // page_size if response["total"] > 0 else 1
        response["has_next"] = page < response["total_pages"]
        response["has_prev"] = page > 1
        
        # Cache headers handled by middleware
        # # if response:
        #     # add_cache_headers(
        #         response,
        #         cache_control=CacheControl.private(90),  # Cache for 90 seconds
        #         etag=f"workspaces-{current_user.account_id}-{response['total']}"
        #     )
        
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error listing workspaces: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to list workspaces",
                "code": "LIST_ERROR"
            }
        )


# ============================================================================
# Get Workspace by ID
# ============================================================================

@router.get("/{workspace_id}")
@limiter.limit("60 per minute")  # Read operations
async def get_workspace(
    request: Request,
    workspace_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> Dict[str, Any]:
    """Get workspace by ID with details."""
    try:
        logger.info(f"Getting workspace: {workspace_id}")
        
        # Check permission
        rbac_service = RbacService(session, current_user.id)
        has_permission = await rbac_service.check_permission("workspace.read")
        
        # Also check if user is member of this workspace
        workspace_service = WorkspaceService(session)
        is_member = await workspace_service.is_user_member(
            workspace_id=workspace_id,
            user_id=current_user.id
        )
        
        if not has_permission and not is_member:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": "Permission denied to view workspace",
                    "code": "PERMISSION_DENIED"
                }
            )
        
        # Get workspace from service
        workspace_data = await workspace_service.get_workspace_with_details(workspace_id)
        
        if not workspace_data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "message": f"Workspace with ID {workspace_id} not found",
                    "code": "WORKSPACE_NOT_FOUND"
                }
            )
        
        # Add cache headers for workspace data
        # Cache headers handled by middleware
        # # if response:
        #     # add_cache_headers(
        #         response,
        #         cache_control=CacheControl.private(180),  # Cache for 3 minutes
        #         etag=f"workspace-{workspace_id}-{workspace_data.get('updated_at', 'unknown')}"
        #     )
        
        # Transform to response using mapper
        return WorkspaceMapper.to_detail_dict(workspace_data)
        
    except HTTPException:
        raise
    except ResourceNotFoundException as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "message": str(e),
                "code": "WORKSPACE_NOT_FOUND"
            }
        )
    except Exception as e:
        logger.error(f"Error getting workspace: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to get workspace",
                "code": "GET_ERROR"
            }
        )


# ============================================================================
# Create Workspace
# ============================================================================

@router.post("", status_code=status.HTTP_201_CREATED)
@limiter.limit("20 per minute")  # Workspace creation
async def create_workspace(
    request: Request,
    request_body: Dict[str, Any] = Body(...),
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    user_agent: str = Depends(get_user_agent),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """Create a new workspace."""
    try:
        # Check permission
        rbac_service = RbacService(session, current_user.id)
        has_permission = await rbac_service.check_permission("workspace.create")
        
        if not has_permission:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": "Permission denied to create workspaces",
                    "code": "PERMISSION_DENIED"
                }
            )
        
        # Validate request
        is_valid, validated_data, error_msg = WorkspaceValidator.validate_create_workspace(request_body)
        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": f"Validation error: {error_msg}",
                    "code": "VALIDATION_ERROR"
                }
            )
        
        logger.info(f"Creating workspace: {validated_data['name']}")
        
        # Create workspace through service
        workspace_service = WorkspaceService(session)
        workspace = await workspace_service.create_workspace(
            account_id=current_user.account_id,
            name=validated_data["name"],
            slug=validated_data["slug"],
            description=validated_data.get("description"),
            metadata=validated_data.get("metadata", {}),
            settings=validated_data.get("settings", {}),
            is_default=validated_data.get("is_default", False),
            created_by=current_user.id
        )
        
        logger.info(f"Workspace created successfully: {workspace.name}")
        
        # Audit log workspace creation
        audit_logger.log(
            action=AuditAction.WORKSPACE_CREATE,
            user_id=current_user.id,
            account_id=current_user.account_id,
            entity_type="workspace",
            entity_id=workspace.id,
            ip_address=client_ip,
            user_agent=user_agent,
            request_id=request_id,
            details={
                "workspace_name": validated_data["name"],
                "workspace_slug": validated_data["slug"],
                "is_default": validated_data.get("is_default", False),
                "created_by": current_user.email
            }
        )
        
        # Transform to response using mapper
        return WorkspaceMapper.to_response_dict(workspace)
        
    except HTTPException:
        raise
    except DuplicateResourceException as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "message": str(e),
                "code": "DUPLICATE_WORKSPACE",
                "field": "slug" if "slug" in str(e).lower() else "name"
            }
        )
    except ValidationException as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "message": str(e),
                "code": "VALIDATION_ERROR"
            }
        )
    except Exception as e:
        logger.error(f"Error creating workspace: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to create workspace",
                "code": "CREATE_ERROR"
            }
        )


# ============================================================================
# Update Workspace
# ============================================================================

@router.put("/{workspace_id}")
@limiter.limit("30 per minute")  # Update operations
async def update_workspace(
    request: Request,
    workspace_id: UUID,
    request_body: Dict[str, Any] = Body(...),
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    user_agent: str = Depends(get_user_agent),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """Update a workspace."""
    try:
        # Check permission
        rbac_service = RbacService(session, current_user.id)
        has_permission = await rbac_service.check_permission("workspace.update")
        
        if not has_permission:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": "Permission denied to update workspaces",
                    "code": "PERMISSION_DENIED"
                }
            )
        
        # Validate request
        is_valid, validated_data, error_msg = WorkspaceValidator.validate_update_workspace(request_body)
        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": f"Validation error: {error_msg}",
                    "code": "VALIDATION_ERROR"
                }
            )
        
        logger.info(f"Updating workspace: {workspace_id}")
        
        # Update workspace through service
        workspace_service = WorkspaceService(session)
        updated_workspace = await workspace_service.update_workspace(
            workspace_id=workspace_id,
            update_data=validated_data,
            updated_by=current_user.id
        )
        
        logger.info(f"Workspace updated successfully: {workspace_id}")
        
        # Audit log workspace update
        audit_logger.log(
            action=AuditAction.WORKSPACE_UPDATE,
            user_id=current_user.id,
            account_id=current_user.account_id,
            entity_type="workspace",
            entity_id=workspace_id,
            ip_address=client_ip,
            user_agent=user_agent,
            request_id=request_id,
            details={
                "updated_fields": list(validated_data.keys()),
                "workspace_id": str(workspace_id),
                "updated_by": current_user.email
            }
        )
        
        # Transform to response using mapper
        return WorkspaceMapper.to_response_dict(updated_workspace)
        
    except HTTPException:
        raise
    except ResourceNotFoundException as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "message": str(e),
                "code": "WORKSPACE_NOT_FOUND"
            }
        )
    except ValidationException as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "message": str(e),
                "code": "VALIDATION_ERROR"
            }
        )
    except Exception as e:
        logger.error(f"Error updating workspace: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to update workspace",
                "code": "UPDATE_ERROR"
            }
        )


# ============================================================================
# Delete Workspace
# ============================================================================

@router.delete("/{workspace_id}", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit("10 per minute")  # Strict limit for deletion
async def delete_workspace(
    request: Request,
    workspace_id: UUID,
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    user_agent: str = Depends(get_user_agent),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> None:
    """Soft delete a workspace."""
    try:
        # Check permission
        rbac_service = RbacService(session, current_user.id)
        has_permission = await rbac_service.check_permission("workspace.delete")
        
        if not has_permission:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": "Permission denied to delete workspaces",
                    "code": "PERMISSION_DENIED"
                }
            )
        
        logger.info(f"Deleting workspace: {workspace_id}")
        
        # Delete workspace through service
        workspace_service = WorkspaceService(session)
        await workspace_service.delete_workspace(
            workspace_id=workspace_id,
            deleted_by=current_user.id
        )
        
        logger.info(f"Workspace deleted successfully: {workspace_id}")
        
        # Audit log workspace deletion
        audit_logger.log(
            action=AuditAction.WORKSPACE_DELETE,
            user_id=current_user.id,
            account_id=current_user.account_id,
            entity_type="workspace",
            entity_id=workspace_id,
            ip_address=client_ip,
            user_agent=user_agent,
            request_id=request_id,
            details={
                "workspace_id": str(workspace_id),
                "deleted_by": current_user.email,
                "deletion_type": "soft_delete"
            }
        )
        
    except HTTPException:
        raise
    except ResourceNotFoundException as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "message": str(e),
                "code": "WORKSPACE_NOT_FOUND"
            }
        )
    except Exception as e:
        logger.error(f"Error deleting workspace: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to delete workspace",
                "code": "DELETE_ERROR"
            }
        )


# ============================================================================
# Workspace Members
# ============================================================================

@router.get("/{workspace_id}/members")
@limiter.limit("60 per minute")  # Read operations
async def list_workspace_members(
    request: Request,
    workspace_id: UUID,
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
) -> Dict[str, Any]:
    """List workspace members."""
    try:
        logger.info(f"Listing members for workspace: {workspace_id}")
        
        # Check permission or membership
        workspace_service = WorkspaceService(session)
        is_member = await workspace_service.is_user_member(
            workspace_id=workspace_id,
            user_id=current_user.id
        )
        
        if not is_member:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": "Permission denied to view workspace members",
                    "code": "PERMISSION_DENIED"
                }
            )
        
        # Get members from service
        result = await workspace_service.list_workspace_members(
            workspace_id=workspace_id,
            limit=page_size,
            offset=(page - 1) * page_size
        )
        
        # Transform members using mapper
        members = [WorkspaceMapper.to_member_dict(member) for member in result.get("members", [])]
        
        # Add cache headers for member listing
        # Cache headers handled by middleware
        # # if response:
        #     # add_cache_headers(
        #         response,
        #         cache_control=CacheControl.private(120),  # Cache for 2 minutes
        #         etag=f"workspace-members-{workspace_id}-{result.get('total', 0)}"
        #     )
        
        return {
            "items": members,
            "total": result.get("total", 0),
            "page": page,
            "page_size": page_size
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error listing workspace members: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to list workspace members",
                "code": "LIST_MEMBERS_ERROR"
            }
        )


@router.post("/{workspace_id}/members", status_code=status.HTTP_201_CREATED)
@limiter.limit("30 per minute")  # Member management
async def add_workspace_member(
    request: Request,
    workspace_id: UUID,
    request_body: Dict[str, Any] = Body(...),
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    user_agent: str = Depends(get_user_agent),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """Add a member to workspace."""
    try:
        # Check permission
        rbac_service = RbacService(session, current_user.id)
        has_permission = await rbac_service.check_permission("workspace.manage_members")
        
        if not has_permission:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": "Permission denied to manage workspace members",
                    "code": "PERMISSION_DENIED"
                }
            )
        
        # Validate request
        is_valid, validated_data, error_msg = WorkspaceValidator.validate_add_member(request_body)
        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": f"Validation error: {error_msg}",
                    "code": "VALIDATION_ERROR"
                }
            )
        
        logger.info(f"Adding member to workspace: {workspace_id}")
        
        # Add member through service
        workspace_service = WorkspaceService(session)
        member = await workspace_service.add_workspace_member(
            workspace_id=workspace_id,
            user_id=validated_data["user_id"],
            role=validated_data["role"],
            permissions=validated_data.get("permissions", []),
            added_by=current_user.id
        )
        
        logger.info(f"Member added successfully to workspace: {workspace_id}")
        
        # Audit log member addition
        audit_logger.log(
            action=AuditAction.WORKSPACE_MEMBER_ADD,
            user_id=current_user.id,
            account_id=current_user.account_id,
            entity_type="workspace_member",
            entity_id=workspace_id,
            ip_address=client_ip,
            user_agent=user_agent,
            request_id=request_id,
            details={
                "workspace_id": str(workspace_id),
                "new_member_user_id": str(validated_data["user_id"]),
                "member_role": validated_data["role"],
                "permissions": validated_data.get("permissions", []),
                "added_by": current_user.email
            }
        )
        
        # Transform to response using mapper
        return WorkspaceMapper.to_member_dict(member)
        
    except HTTPException:
        raise
    except DuplicateResourceException as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "message": str(e),
                "code": "MEMBER_EXISTS"
            }
        )
    except ResourceNotFoundException as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "message": str(e),
                "code": "NOT_FOUND"
            }
        )
    except Exception as e:
        logger.error(f"Error adding workspace member: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to add workspace member",
                "code": "ADD_MEMBER_ERROR"
            }
        )