"""
RBAC (Role-Based Access Control) Router

Provides endpoints for:
- Checking user permissions
- Managing roles and permissions
- Verifying access control

IMPORTANT: This router properly uses the service layer pattern.
No direct database access - all operations go through services.
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, model_validator
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import get_async_session
from core_platform.services.core.rbac_service import RbacService
from core_platform.exceptions.business import ResourceNotFoundException, ValidationException
from api_gateway.dependencies.auth import get_current_user, CurrentUser
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)

router = APIRouter(
    prefix="/api/v1/rbac",
    tags=["RBAC"],
    responses={404: {"description": "Not found"}}
)


# Request/Response Models
class PermissionCheckRequest(BaseModel):
    """Request model for permission check - supports both formats"""
    # New format
    permission_key: Optional[str] = None
    resource_id: Optional[UUID] = None
    resource_type: Optional[str] = None
    
    # Legacy format (frontend compatibility)
    user_id: Optional[UUID] = None
    module: Optional[str] = None
    resource: Optional[str] = None
    action: Optional[str] = None
    context: Optional[Dict[str, Any]] = None
    
    def get_permission_key(self) -> str:
        """Convert request to standard permission key format"""
        if self.permission_key:
            return self.permission_key
        elif self.module and self.action:
            # Convert module.action format: aop_management.read -> aop.read
            module_name = self.module.replace('_management', '').replace('_', '')
            return f"{module_name}.{self.action}"
        else:
            raise ValueError("Either permission_key or (module + action) must be provided")
    
    @model_validator(mode='after')
    def validate_request_format(self):
        """Validate that either permission_key or (module + action) is provided"""
        if not self.permission_key and not (self.module and self.action):
            raise ValueError("Either permission_key or (module + action) must be provided")
        return self


class PermissionCheckResponse(BaseModel):
    """Response model for permission check"""
    has_permission: bool
    permission_key: str
    user_id: UUID
    roles: List[str]
    message: Optional[str] = None


class UserPermissionsResponse(BaseModel):
    """Response model for user permissions"""
    user_id: UUID
    email: str
    roles: List[Dict[str, Any]]
    permissions: List[Dict[str, Any]]
    total_permissions: int


# Endpoints

@router.post(
    "/permission-check",
    response_model=PermissionCheckResponse,
    summary="Check if user has specific permission",
    description="Verify if the current user has a specific permission"
)
async def check_permission(
    request: PermissionCheckRequest,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> PermissionCheckResponse:
    """
    Check if the current user has a specific permission.
    
    Permission keys follow the format: resource.action
    Examples:
    - capex.create
    - capex.approve
    - user.delete
    - workflow.execute
    """
    # Use RBAC service to check permission
    rbac_service = RbacService(
        session=session,
        current_user_id=current_user.id
    )
    
    try:
        # Get permission key from request (supports both formats)
        permission_key = request.get_permission_key()
        
        # Check permission through service
        has_permission, role_names, message = await rbac_service.check_user_permission(
            user_id=current_user.id,
            permission_key=permission_key,
            resource_id=request.resource_id,
            resource_type=request.resource_type
        )
        
        return PermissionCheckResponse(
            has_permission=has_permission,
            permission_key=permission_key,
            user_id=current_user.id,
            roles=role_names,
            message=message
        )
        
    except ValidationException as e:
        # Re-raise validation errors so they're handled properly
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(e)
        )
    except ResourceNotFoundException as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except Exception as e:
        # Log unexpected errors
        logger.error(f"Unexpected error in permission check: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error checking permission"
        )


@router.get(
    "/my-permissions",
    response_model=UserPermissionsResponse,
    summary="Get current user's permissions",
    description="Get all permissions for the currently authenticated user"
)
async def get_my_permissions(
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> UserPermissionsResponse:
    """
    Get all permissions for the current user.
    
    Returns:
    - User's roles with their scopes
    - All permissions granted through those roles
    - Total permission count
    """
    # Use RBAC service to get user permissions
    rbac_service = RbacService(
        session=session,
        current_user_id=current_user.id
    )
    
    try:
        # Get detailed permissions through service
        permissions_data = await rbac_service.get_user_permissions_detail(
            user_id=current_user.id
        )
        
        return UserPermissionsResponse(**permissions_data)
        
    except ResourceNotFoundException as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error retrieving permissions: {str(e)}"
        )


@router.get(
    "/users/{user_id}/permissions",
    response_model=UserPermissionsResponse,
    summary="Get user's permissions",
    description="Get all permissions for a specific user (requires admin access)"
)
async def get_user_permissions(
    user_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> UserPermissionsResponse:
    """
    Get all permissions for a specific user.
    Requires admin access to view other users' permissions.
    """
    # Use RBAC service
    rbac_service = RbacService(
        session=session,
        current_user_id=current_user.id
    )
    
    try:
        # Check if current user has permission to view other user's permissions
        has_admin_permission = await rbac_service.check_admin_permission(
            user_id=current_user.id,
            target_user_id=user_id
        )
        
        if not has_admin_permission:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to view this user's permissions"
            )
        
        # Get detailed permissions through service
        permissions_data = await rbac_service.get_user_permissions_detail(
            user_id=user_id
        )
        
        return UserPermissionsResponse(**permissions_data)
        
    except HTTPException:
        raise
    except ResourceNotFoundException as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error retrieving user permissions: {str(e)}"
        )


@router.get(
    "/roles",
    summary="List all available roles",
    description="Get list of all available roles in the system"
)
async def list_roles(
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> List[Dict[str, Any]]:
    """
    List all available roles for the user's account.
    """
    from core_platform.repositories import AccountMembershipRepository
    
    # Get user's account
    membership_repo = AccountMembershipRepository(session)
    membership = await membership_repo.get_user_membership(current_user.id)
    
    if not membership:
        return []
    
    # Use RBAC service to get roles
    rbac_service = RbacService(
        session=session,
        current_user_id=current_user.id
    )
    
    try:
        roles = await rbac_service.get_account_roles(
            account_id=membership.account_id
        )
        return roles
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error retrieving roles: {str(e)}"
        )


@router.get(
    "/permissions",
    summary="List all available permissions",
    description="Get list of all available permissions in the system"
)
async def list_permissions(
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> List[Dict[str, Any]]:
    """
    List all available permissions for the user's account.
    """
    from core_platform.repositories import AccountMembershipRepository
    
    # Get user's account
    membership_repo = AccountMembershipRepository(session)
    membership = await membership_repo.get_user_membership(current_user.id)
    
    if not membership:
        return []
    
    # Use RBAC service to get permissions
    rbac_service = RbacService(
        session=session,
        current_user_id=current_user.id
    )
    
    try:
        permissions = await rbac_service.get_account_permissions(
            account_id=membership.account_id
        )
        return permissions
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error retrieving permissions: {str(e)}"
        )