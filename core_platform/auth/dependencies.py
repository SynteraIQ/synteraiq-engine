"""
Auth dependencies for FastAPI routers.

Provides authentication and authorization dependencies for API endpoints.
"""
from typing import Dict, Any, Optional
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import get_async_db as get_async_session
from core_platform.services.core.token_service import decode_token
import logging

logger = logging.getLogger(__name__)

# Security scheme
security = HTTPBearer()


async def get_current_user_account(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Dependency to get current authenticated user and account info.
    
    Args:
        credentials: Bearer token from Authorization header
        session: Database session
        
    Returns:
        Dictionary containing user and account information
        
    Raises:
        HTTPException 401: If token is invalid or expired
        HTTPException 403: If user lacks required permissions
    """
    try:
        # Decode the token
        token_data = decode_token(credentials.credentials)
        
        if not token_data:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired token",
                headers={"WWW-Authenticate": "Bearer"}
            )
        
        # For MVP, return mock data structure that matches existing API expectations
        # In production, this would query the database for actual user/account data
        # JWT tokens have user_id in the 'sub' (subject) field
        user_id = token_data.get("sub") or token_data.get("user_id", "test-user-id")
        
        user_data = {
            "user": {
                "id": user_id,
                "email": token_data.get("email", "test@example.com"),
                "username": token_data.get("username", "test"),
                "roles": token_data.get("roles", [])
            },
            "account": {
                "id": token_data.get("account_id", "test-account-id"),
                "name": token_data.get("account_name", "Example Corporation"),
                "slug": token_data.get("account_slug", "example-corp")
            },
            "workspace": {
                "id": token_data.get("workspace_id", "test-workspace-id"),
                "name": token_data.get("workspace_name", "Corporate HQ")
            },
            "permissions": token_data.get("permissions", []),
            "roles": token_data.get("roles", [])
        }
        
        logger.debug(f"Authenticated user: {user_data['user']['email']}")
        return user_data
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Authentication error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication failed",
            headers={"WWW-Authenticate": "Bearer"}
        )


def require_permission(permission: str):
    """
    Dependency factory for requiring specific permissions.
    
    Args:
        permission: Required permission name
        
    Returns:
        Dependency function that checks for the permission
    """
    async def permission_checker(
        user_data: Dict[str, Any] = Depends(get_current_user_account)
    ) -> Dict[str, Any]:
        user_permissions = user_data.get("permissions", [])
        
        if permission not in user_permissions:
            logger.warning(
                f"User {user_data['user']['email']} lacks required permission: {permission}"
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Required permission not granted: {permission}"
            )
        
        return user_data
    
    return permission_checker


def require_role(role: str):
    """
    Dependency factory for requiring specific roles.
    
    Args:
        role: Required role name
        
    Returns:
        Dependency function that checks for the role
    """
    async def role_checker(
        user_data: Dict[str, Any] = Depends(get_current_user_account)
    ) -> Dict[str, Any]:
        user_roles = user_data.get("roles", [])
        
        if role not in user_roles:
            logger.warning(
                f"User {user_data['user']['email']} lacks required role: {role}"
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Required role not granted: {role}"
            )
        
        return user_data
    
    return role_checker


async def get_optional_user_account(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(HTTPBearer(auto_error=False)),
    session: AsyncSession = Depends(get_async_session)
) -> Optional[Dict[str, Any]]:
    """
    Optional dependency to get current user if authenticated.
    
    Returns None if no valid token is provided, instead of raising an error.
    
    Args:
        credentials: Optional Bearer token
        session: Database session
        
    Returns:
        User data dictionary if authenticated, None otherwise
    """
    if not credentials:
        return None
    
    try:
        return await get_current_user_account(credentials, session)
    except HTTPException:
        return None