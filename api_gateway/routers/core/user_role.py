"""
User Role Assignment Router - Clean Architecture

Handles user-role assignment endpoints.
No business logic, delegates to UserRoleService.
"""

from typing import Dict, Any, Optional, List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Query, Body
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import get_current_user, CurrentUser
from api_gateway.middleware.authorization import PermissionChecker
from core_platform.db.async_session import get_async_session
from core_platform.services.core.user_role_service import UserRoleService
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)

router = APIRouter(
    prefix="/user-roles",
    tags=["User Roles"],
    responses={404: {"description": "Not found"}}
)


# ============================================================================
# Role Assignment Endpoints
# ============================================================================

@router.post("/assign")
async def assign_role_to_user(
    request_body: Dict[str, Any] = Body(...),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("role.assign"))
) -> Dict[str, Any]:
    """
    Assign a role to a user.
    
    Requires: role.assign permission
    
    Request body:
    - user_id: User to assign role to (required)
    - role_id: Role to assign (required)
    - scope: Assignment scope - account/workspace/resource (default: account)
    - workspace_id: Workspace context (required for workspace scope)
    - resource_type: Resource type (required for resource scope)
    - resource_id: Resource ID (required for resource scope)
    - expires_at: Optional expiration date (ISO format)
    """
    try:
        # Validate required fields
        if not request_body.get("user_id"):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="User ID is required"
            )
        
        if not request_body.get("role_id"):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Role ID is required"
            )
        
        user_id = UUID(request_body["user_id"])
        role_id = UUID(request_body["role_id"])
        scope = request_body.get("scope", "account")
        
        # Validate scope
        if scope not in ["account", "workspace", "resource"]:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Invalid scope. Must be one of: account, workspace, resource"
            )
        
        workspace_id = None
        if request_body.get("workspace_id"):
            workspace_id = UUID(request_body["workspace_id"])
        
        resource_id = None
        if request_body.get("resource_id"):
            resource_id = UUID(request_body["resource_id"])
        
        service = UserRoleService(session)
        result = await service.assign_role(
            user_id=user_id,
            role_id=role_id,
            scope=scope,
            account_id=current_user.account_id,
            workspace_id=workspace_id,
            resource_type=request_body.get("resource_type"),
            resource_id=resource_id,
            assigned_by=current_user.id,
            expires_at=request_body.get("expires_at")
        )
        
        if not result.success:
            if "DUPLICATE" in str(result.errors):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=result.message
                )
            if "NOT_FOUND" in str(result.errors):
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=result.message
                )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result.message
            )
        
        assignment = result.data
        return {
            "assignment_id": str(assignment.id),
            "user_id": str(assignment.user_id),
            "role_id": str(assignment.role_id),
            "scope": assignment.scope,
            "workspace_id": str(assignment.workspace_id) if assignment.workspace_id else None,
            "assigned_at": assignment.assigned_at.isoformat() if assignment.assigned_at else None,
            "message": "Role assigned successfully"
        }
        
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid UUID format: {e}"
        )
    except Exception as e:
        logger.error(f"Error assigning role: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to assign role"
        )


@router.post("/assign-batch")
async def bulk_assign_role(
    request_body: Dict[str, Any] = Body(...),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("role.assign"))
) -> Dict[str, Any]:
    """
    Assign a role to multiple users at once.
    
    Requires: role.assign permission
    
    Request body:
    - user_ids: List of user IDs (required)
    - role_id: Role to assign (required)
    - scope: Assignment scope (default: account)
    - workspace_id: Workspace context (optional)
    """
    try:
        # Validate required fields
        user_ids = request_body.get("user_ids", [])
        if not user_ids:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="User IDs are required"
            )
        
        if not request_body.get("role_id"):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Role ID is required"
            )
        
        # Convert to UUIDs
        user_uuids = [UUID(uid) for uid in user_ids]
        role_id = UUID(request_body["role_id"])
        scope = request_body.get("scope", "account")
        
        workspace_id = None
        if request_body.get("workspace_id"):
            workspace_id = UUID(request_body["workspace_id"])
        
        service = UserRoleService(session)
        result = await service.bulk_assign_role(
            user_ids=user_uuids,
            role_id=role_id,
            scope=scope,
            account_id=current_user.account_id,
            workspace_id=workspace_id,
            assigned_by=current_user.id
        )
        
        if not result.success:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result.message
            )
        
        return result.data
        
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid UUID format: {e}"
        )
    except Exception as e:
        logger.error(f"Error in bulk role assignment: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to bulk assign role"
        )


@router.delete("/assignments/{assignment_id}")
async def remove_role_assignment(
    assignment_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("role.assign"))
) -> Dict[str, Any]:
    """
    Remove a specific role assignment.
    
    Requires: role.assign permission
    """
    try:
        service = UserRoleService(session)
        result = await service.remove_assignment(assignment_id)
        
        if not result.success:
            if "NOT_FOUND" in str(result.errors):
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=result.message
                )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result.message
            )
        
        return {
            "success": True,
            "message": "Role assignment removed successfully"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error removing role assignment: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to remove role assignment"
        )


@router.delete("/remove")
async def remove_role_from_user(
    user_id: UUID = Query(..., description="User ID"),
    role_id: UUID = Query(..., description="Role ID"),
    workspace_id: Optional[UUID] = Query(None, description="Workspace context"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("role.assign"))
) -> Dict[str, Any]:
    """
    Remove a specific role from a user.
    
    Requires: role.assign permission
    """
    try:
        service = UserRoleService(session)
        result = await service.remove_role_from_user(
            user_id=user_id,
            role_id=role_id,
            account_id=current_user.account_id,
            workspace_id=workspace_id
        )
        
        if not result.success:
            if "NOT_FOUND" in str(result.errors):
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=result.message
                )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result.message
            )
        
        return {
            "success": True,
            "message": "Role removed from user successfully"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error removing role from user: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to remove role from user"
        )


# ============================================================================
# Query Endpoints
# ============================================================================

@router.get("/user/{user_id}")
async def get_user_roles(
    user_id: UUID,
    workspace_id: Optional[UUID] = Query(None, description="Filter by workspace"),
    include_inherited: bool = Query(True, description="Include inherited roles"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("user.read"))
) -> Dict[str, Any]:
    """
    Get all roles assigned to a user.
    
    Requires: user.read permission
    """
    try:
        # Only allow viewing own roles unless admin
        if user_id != current_user.id:
            from core_platform.services.core.permission_service import PermissionService
            perm_service = PermissionService(session)
            admin_check = await perm_service.check_permission(
                user_id=current_user.id,
                permission_key="user.admin",
                account_id=current_user.account_id
            )
            if not admin_check.success or not admin_check.data:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cannot view roles for other users"
                )
        
        service = UserRoleService(session)
        result = await service.get_user_roles(
            user_id=user_id,
            account_id=current_user.account_id,
            workspace_id=workspace_id,
            include_inherited=include_inherited
        )
        
        if not result.success:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result.message
            )
        
        return result.data
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting user roles: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get user roles"
        )


@router.get("/role/{role_id}/users")
async def get_role_users(
    role_id: UUID,
    workspace_id: Optional[UUID] = Query(None, description="Filter by workspace"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(50, ge=1, le=100, description="Items per page"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("role.read"))
) -> Dict[str, Any]:
    """
    Get all users assigned to a role.
    
    Requires: role.read permission
    """
    try:
        service = UserRoleService(session)
        result = await service.get_role_users(
            role_id=role_id,
            account_id=current_user.account_id,
            workspace_id=workspace_id,
            page=page,
            page_size=page_size
        )
        
        if not result.success:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result.message
            )
        
        return result.data
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting role users: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get role users"
        )


@router.get("/assignments")
async def list_assignments(
    user_id: Optional[UUID] = Query(None, description="Filter by user"),
    role_id: Optional[UUID] = Query(None, description="Filter by role"),
    workspace_id: Optional[UUID] = Query(None, description="Filter by workspace"),
    scope: Optional[str] = Query(None, description="Filter by scope"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(50, ge=1, le=100, description="Items per page"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    _: bool = Depends(PermissionChecker("role.read"))
) -> Dict[str, Any]:
    """
    List role assignments with filtering.
    
    Requires: role.read permission
    """
    try:
        # Build query based on filters
        from sqlalchemy import select, func
        from core_platform.entities.core.rbac import UserRole, Role
        from core_platform.entities.core.user import User
        
        stmt = select(UserRole, Role, User).join(
            Role, UserRole.role_id == Role.id
        ).join(
            User, UserRole.user_id == User.id
        ).where(
            UserRole.account_id == current_user.account_id,
            UserRole.deleted_at.is_(None)
        )
        
        # Apply filters
        if user_id:
            stmt = stmt.where(UserRole.user_id == user_id)
        if role_id:
            stmt = stmt.where(UserRole.role_id == role_id)
        if workspace_id:
            stmt = stmt.where(UserRole.workspace_id == workspace_id)
        if scope:
            stmt = stmt.where(UserRole.scope == scope)
        
        # Count total
        count_result = await session.execute(
            select(func.count()).select_from(stmt.subquery())
        )
        total = count_result.scalar()
        
        # Apply pagination
        offset = (page - 1) * page_size
        stmt = stmt.offset(offset).limit(page_size).order_by(UserRole.assigned_at.desc())
        
        result = await session.execute(stmt)
        assignments = result.all()
        
        # Format response
        assignments_data = []
        for user_role, role, user in assignments:
            assignments_data.append({
                "assignment_id": str(user_role.id),
                "user": {
                    "id": str(user.id),
                    "email": user.email,
                    "full_name": user.full_name
                },
                "role": {
                    "id": str(role.id),
                    "name": role.name,
                    "slug": role.slug
                },
                "scope": user_role.scope,
                "workspace_id": str(user_role.workspace_id) if user_role.workspace_id else None,
                "resource_type": user_role.resource_type,
                "resource_id": str(user_role.resource_id) if user_role.resource_id else None,
                "assigned_at": user_role.assigned_at.isoformat() if user_role.assigned_at else None,
                "assigned_by": str(user_role.assigned_by) if user_role.assigned_by else None,
                "expires_at": user_role.expires_at.isoformat() if user_role.expires_at else None
            })
        
        return {
            "assignments": assignments_data,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": (total + page_size - 1) // page_size
        }
        
    except Exception as e:
        logger.error(f"Error listing assignments: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to list assignments"
        )