"""
User Router for API Gateway

Handles user management endpoints.
"""

import logging
from typing import List, Optional, Dict, Any
from uuid import UUID
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field, EmailStr
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import get_async_session
from core_platform.entities.core import UserStatus, RoleScope
from core_platform.services.core.user_service import UserService
from core_platform.services.core.token_service import decode_token

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/users", tags=["Users"])
security = HTTPBearer()


# ============================================================================
# Request/Response Models
# ============================================================================

class UserCreateRequest(BaseModel):
    """Create user request."""
    email: EmailStr
    first_name: str = Field(..., min_length=1, max_length=100)
    last_name: str = Field(..., min_length=1, max_length=100)
    password: Optional[str] = Field(None, min_length=8, max_length=100)
    username: Optional[str] = Field(None, min_length=3, max_length=100)
    display_name: Optional[str] = Field(None, max_length=255)
    avatar_url: Optional[str] = Field(None, max_length=500)
    auto_verify_email: bool = Field(default=False)


class UserUpdateRequest(BaseModel):
    """Update user request."""
    first_name: Optional[str] = Field(None, min_length=1, max_length=100)
    last_name: Optional[str] = Field(None, min_length=1, max_length=100)
    display_name: Optional[str] = Field(None, max_length=255)
    avatar_url: Optional[str] = Field(None, max_length=500)
    username: Optional[str] = Field(None, min_length=3, max_length=100)
    preferences: Optional[Dict[str, Any]] = None
    notification_settings: Optional[Dict[str, Any]] = None


class PasswordChangeRequest(BaseModel):
    """Change password request."""
    current_password: str = Field(..., min_length=8)
    new_password: str = Field(..., min_length=8)


class PasswordResetRequest(BaseModel):
    """Reset password request (admin)."""
    new_password: str = Field(..., min_length=8)


class UserStatusUpdateRequest(BaseModel):
    """Update user status request."""
    status: UserStatus
    reason: Optional[str] = Field(None, max_length=500)


class RoleAssignmentRequest(BaseModel):
    """Assign role to user request."""
    role_id: UUID
    scope: RoleScope
    account_id: Optional[UUID] = None
    workspace_id: Optional[UUID] = None
    expires_at: Optional[datetime] = None


class UserResponse(BaseModel):
    """User response."""
    id: UUID
    email: str
    username: Optional[str]
    first_name: str
    last_name: str
    display_name: Optional[str]
    avatar_url: Optional[str]
    status: UserStatus
    email_verified: bool
    last_login_at: Optional[str]
    created_at: str
    updated_at: str
    
    @classmethod
    def from_entity(cls, user):
        """Create response from user entity."""
        return cls(
            id=user.id,
            email=user.email,
            username=user.username,
            first_name=user.first_name,
            last_name=user.last_name,
            display_name=user.display_name,
            avatar_url=user.avatar_url,
            status=user.status,
            email_verified=user.email_verified,
            last_login_at=user.last_login_at.isoformat() if user.last_login_at else None,
            created_at=user.created_at.isoformat() if user.created_at else "",
            updated_at=user.updated_at.isoformat() if user.updated_at else ""
        )
    
    class Config:
        from_attributes = True


class UserRoleResponse(BaseModel):
    """User role assignment response."""
    id: UUID
    user_id: UUID
    role_id: UUID
    role_name: Optional[str]
    scope: str
    account_id: Optional[UUID]
    account_name: Optional[str]
    workspace_id: Optional[UUID]
    workspace_name: Optional[str]
    assigned_by: Optional[UUID]
    expires_at: Optional[str]
    created_at: str
    
    @classmethod
    def from_entity(cls, user_role):
        """Create response from user role entity."""
        return cls(
            id=user_role.id,
            user_id=user_role.user_id,
            role_id=user_role.role_id,
            role_name=user_role.role.name if user_role.role else None,
            scope=user_role.scope,
            account_id=user_role.account_id,
            account_name=user_role.account.name if user_role.account else None,
            workspace_id=user_role.workspace_id,
            workspace_name=user_role.workspace.name if user_role.workspace else None,
            assigned_by=user_role.assigned_by,
            expires_at=user_role.expires_at.isoformat() if user_role.expires_at else None,
            created_at=user_role.created_at.isoformat() if user_role.created_at else ""
        )


class UserListResponse(BaseModel):
    """User list response."""
    users: List[UserResponse]
    total: int
    limit: int
    offset: int


class UserStatsResponse(BaseModel):
    """User statistics response."""
    user_id: str
    email: str
    full_name: str
    status: str
    email_verified: bool
    role_count: int
    account_count: int
    workspace_count: int
    accounts: List[Dict[str, str]]
    workspaces: List[Dict[str, str]]
    last_login_at: Optional[str]
    created_at: Optional[str]


# ============================================================================
# Helper Functions
# ============================================================================

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> Dict[str, Any]:
    """
    Get the current user from token.
    
    Args:
        credentials: JWT credentials
        
    Returns:
        User info from token
        
    Raises:
        HTTPException: If token is invalid
    """
    try:
        payload = decode_token(credentials.credentials)
        if not payload:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )
        return payload
        
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials"
        )


async def require_admin(
    current_user: Dict[str, Any] = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Require admin role for endpoint.
    
    Args:
        current_user: Current user from token
        
    Returns:
        Current user if admin
        
    Raises:
        HTTPException: If user is not admin
    """
    # Check for admin role in token
    roles = current_user.get("roles", [])
    if "admin" not in roles and "super_admin" not in roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    return current_user


# ============================================================================
# User Endpoints
# ============================================================================

@router.post("", response_model=UserResponse)
@router.post("/", response_model=UserResponse)
async def create_user(
    request: UserCreateRequest,
    session: AsyncSession = Depends(get_async_session),
    _: Dict[str, Any] = Depends(require_admin)
):
    """
    Create a new user.
    
    Requires admin privileges.
    """
    try:
        service = UserService(session)
        
        user = await service.create_user(
            email=request.email,
            first_name=request.first_name,
            last_name=request.last_name,
            password=request.password,
            username=request.username,
            display_name=request.display_name,
            avatar_url=request.avatar_url,
            auto_verify_email=request.auto_verify_email
        )
        
        return UserResponse.from_entity(user)
        
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Error creating user: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create user"
        )


@router.get("", response_model=UserListResponse)
@router.get("/", response_model=UserListResponse)
async def list_users(
    account_id: Optional[UUID] = None,
    workspace_id: Optional[UUID] = None,
    status: Optional[UserStatus] = None,
    search: Optional[str] = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_async_session),
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """
    List users with optional filters.
    
    Filter by account or workspace to see members.
    """
    try:
        service = UserService(session)
        
        # If not admin, limit to user's account/workspace
        if "admin" not in current_user.get("roles", []):
            user_account_id = current_user.get("account_id")
            if user_account_id:
                account_id = UUID(user_account_id)
        
        users = await service.list_users(
            account_id=account_id,
            workspace_id=workspace_id,
            status=status,
            search_term=search,
            limit=limit,
            offset=offset
        )
        
        # Get total count (simplified)
        total = len(users)
        
        return UserListResponse(
            users=[UserResponse.from_entity(u) for u in users],
            total=total,
            limit=limit,
            offset=offset
        )
        
    except Exception as e:
        logger.error(f"Error listing users: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to list users"
        )


@router.get("/me", response_model=UserResponse)
async def get_current_user_profile(
    session: AsyncSession = Depends(get_async_session),
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Get current user's profile.
    """
    try:
        service = UserService(session)
        
        user_id = current_user.get("sub")
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="User ID not found in token"
            )
        
        user = await service.get_user(user_id=UUID(user_id))
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        return UserResponse.from_entity(user)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting current user: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get user profile"
        )


@router.get("/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Get a specific user by ID.
    """
    try:
        service = UserService(session)
        
        # Check if user is getting their own profile or is admin
        current_user_id = current_user.get("sub")
        is_self = str(user_id) == current_user_id
        is_admin = "admin" in current_user.get("roles", [])
        
        if not is_self and not is_admin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied"
            )
        
        user = await service.get_user(user_id=user_id)
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        return UserResponse.from_entity(user)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting user: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get user"
        )


@router.put("/me", response_model=UserResponse)
async def update_current_user(
    request: UserUpdateRequest,
    session: AsyncSession = Depends(get_async_session),
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Update current user's profile.
    """
    try:
        service = UserService(session)
        
        user_id = current_user.get("sub")
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="User ID not found in token"
            )
        
        user = await service.update_user(
            user_id=UUID(user_id),
            first_name=request.first_name,
            last_name=request.last_name,
            display_name=request.display_name,
            avatar_url=request.avatar_url,
            username=request.username,
            preferences=request.preferences,
            notification_settings=request.notification_settings
        )
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        return UserResponse.from_entity(user)
        
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating user: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update user"
        )


@router.put("/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: UUID,
    request: UserUpdateRequest,
    session: AsyncSession = Depends(get_async_session),
    _: Dict[str, Any] = Depends(require_admin)
):
    """
    Update a user's profile.
    
    Requires admin privileges.
    """
    try:
        service = UserService(session)
        
        user = await service.update_user(
            user_id=user_id,
            first_name=request.first_name,
            last_name=request.last_name,
            display_name=request.display_name,
            avatar_url=request.avatar_url,
            username=request.username,
            preferences=request.preferences,
            notification_settings=request.notification_settings
        )
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        return UserResponse.from_entity(user)
        
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating user: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update user"
        )


@router.post("/me/change-password")
async def change_password(
    request: PasswordChangeRequest,
    session: AsyncSession = Depends(get_async_session),
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Change current user's password.
    """
    try:
        service = UserService(session)
        
        user_id = current_user.get("sub")
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="User ID not found in token"
            )
        
        success = await service.change_password(
            user_id=UUID(user_id),
            current_password=request.current_password,
            new_password=request.new_password
        )
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Current password is incorrect"
            )
        
        return {"success": True, "message": "Password changed successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error changing password: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to change password"
        )


@router.post("/{user_id}/reset-password")
async def reset_password(
    user_id: UUID,
    request: PasswordResetRequest,
    session: AsyncSession = Depends(get_async_session),
    _: Dict[str, Any] = Depends(require_admin)
):
    """
    Reset a user's password.
    
    Requires admin privileges.
    """
    try:
        service = UserService(session)
        
        success = await service.reset_password(
            user_id=user_id,
            new_password=request.new_password
        )
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        return {"success": True, "message": "Password reset successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error resetting password: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to reset password"
        )


@router.put("/{user_id}/status")
async def update_user_status(
    user_id: UUID,
    request: UserStatusUpdateRequest,
    session: AsyncSession = Depends(get_async_session),
    _: Dict[str, Any] = Depends(require_admin)
):
    """
    Update a user's status.
    
    Requires admin privileges.
    """
    try:
        service = UserService(session)
        
        user = await service.update_user_status(
            user_id=user_id,
            status=request.status,
            reason=request.reason
        )
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        return {"success": True, "message": f"User status updated to {request.status}"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating user status: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update user status"
        )


@router.delete("/{user_id}")
async def delete_user(
    user_id: UUID,
    permanent: bool = Query(default=False),
    session: AsyncSession = Depends(get_async_session),
    _: Dict[str, Any] = Depends(require_admin)
):
    """
    Delete a user.
    
    By default performs soft delete. Use permanent=true for hard delete.
    Requires admin privileges.
    """
    try:
        service = UserService(session)
        
        success = await service.delete_user(
            user_id=user_id,
            soft_delete=not permanent
        )
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        return {"success": True, "message": "User deleted successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting user: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete user"
        )


@router.get("/{user_id}/stats", response_model=UserStatsResponse)
async def get_user_stats(
    user_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Get statistics for a user.
    """
    try:
        service = UserService(session)
        
        # Check if user is getting their own stats or is admin
        current_user_id = current_user.get("sub")
        is_self = str(user_id) == current_user_id
        is_admin = "admin" in current_user.get("roles", [])
        
        if not is_self and not is_admin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied"
            )
        
        stats = await service.get_user_stats(user_id)
        
        if not stats:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        return UserStatsResponse(**stats)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting user stats: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get user statistics"
        )


# ============================================================================
# User Role Endpoints
# ============================================================================

@router.get("/{user_id}/roles", response_model=List[UserRoleResponse])
async def get_user_roles(
    user_id: UUID,
    scope: Optional[RoleScope] = None,
    account_id: Optional[UUID] = None,
    workspace_id: Optional[UUID] = None,
    session: AsyncSession = Depends(get_async_session),
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Get all roles assigned to a user.
    """
    try:
        service = UserService(session)
        
        # Check permissions
        current_user_id = current_user.get("sub")
        is_self = str(user_id) == current_user_id
        is_admin = "admin" in current_user.get("roles", [])
        
        if not is_self and not is_admin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied"
            )
        
        roles = await service.get_user_roles(
            user_id=user_id,
            scope=scope,
            account_id=account_id,
            workspace_id=workspace_id
        )
        
        return [UserRoleResponse.from_entity(r) for r in roles]
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting user roles: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get user roles"
        )


@router.post("/{user_id}/roles", response_model=UserRoleResponse)
async def assign_role_to_user(
    user_id: UUID,
    request: RoleAssignmentRequest,
    session: AsyncSession = Depends(get_async_session),
    current_user: Dict[str, Any] = Depends(require_admin)
):
    """
    Assign a role to a user.
    
    Requires admin privileges.
    """
    try:
        service = UserService(session)
        
        user_role = await service.assign_role_to_user(
            user_id=user_id,
            role_id=request.role_id,
            scope=request.scope,
            account_id=request.account_id,
            workspace_id=request.workspace_id,
            assigned_by=UUID(current_user.get("sub")),
            expires_at=request.expires_at
        )
        
        return UserRoleResponse.from_entity(user_role)
        
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Error assigning role: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to assign role"
        )


@router.delete("/{user_id}/roles/{role_id}")
async def revoke_role_from_user(
    user_id: UUID,
    role_id: UUID,
    account_id: Optional[UUID] = None,
    workspace_id: Optional[UUID] = None,
    session: AsyncSession = Depends(get_async_session),
    _: Dict[str, Any] = Depends(require_admin)
):
    """
    Revoke a role from a user.
    
    Requires admin privileges.
    """
    try:
        service = UserService(session)
        
        success = await service.revoke_role_from_user(
            user_id=user_id,
            role_id=role_id,
            account_id=account_id,
            workspace_id=workspace_id
        )
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Role assignment not found"
            )
        
        return {"success": True, "message": "Role revoked successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error revoking role: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to revoke role"
        )