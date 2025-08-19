"""
Common dependencies for API Gateway.

Provides shared dependencies for authentication, database sessions,
and user context extraction.
"""

from typing import Optional, Dict, Any
from uuid import UUID
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel

from core_platform.db.async_session import get_async_session
from core_platform.services.core.token_service import decode_token
from core_platform.entities.core import User, UserRole, Role, Account


security = HTTPBearer()


class CurrentUser(BaseModel):
    """Current user context from JWT token."""
    id: UUID
    email: str
    username: Optional[str]
    first_name: str
    last_name: str
    account_id: Optional[UUID]
    workspace_id: Optional[UUID]
    role: Optional[str]  # Primary role
    roles: list[str] = []
    permissions: list[str] = []


async def get_db_session() -> AsyncSession:
    """
    Get database session.
    
    Returns:
        AsyncSession instance
    """
    async for session in get_async_session():
        yield session


async def get_current_user_with_db(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    session: AsyncSession = Depends(get_db_session)
) -> CurrentUser:
    """
    Get current user from JWT token.
    
    Args:
        credentials: Bearer token from Authorization header
        session: Database session
        
    Returns:
        Current user context
        
    Raises:
        HTTPException: If token is invalid or user not found
    """
    try:
        # Decode token
        payload = decode_token(credentials.credentials)
        if not payload:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication credentials",
                headers={"WWW-Authenticate": "Bearer"}
            )
        
        user_id = payload.get("sub")
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token format"
            )
        
        # Get user from database
        stmt = select(User).where(
            User.id == UUID(user_id),
            User.deleted_at.is_(None)
        )
        result = await session.execute(stmt)
        user = result.scalar_one_or_none()
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found"
            )
        
        # Get user's roles and account
        stmt = select(UserRole, Role, Account).join(
            Role, UserRole.role_id == Role.id
        ).outerjoin(
            Account, UserRole.account_id == Account.id
        ).where(
            UserRole.user_id == user.id
        )
        
        result = await session.execute(stmt)
        role_data = result.all()
        
        # Extract account and roles
        account = None
        roles = []
        permissions = []
        primary_role = None
        
        for user_role, role, acc in role_data:
            roles.append(role.name)
            
            # Set primary role (prefer account-scoped roles)
            if acc and not primary_role:
                primary_role = role.name
            elif not primary_role:
                primary_role = role.name
            
            # Set account from first account-scoped role
            if acc and not account:
                account = acc
        
        # Get workspace from token if available
        workspace_id = payload.get("workspace_id")
        
        return CurrentUser(
            id=user.id,
            email=user.email,
            username=user.username,
            first_name=user.first_name,
            last_name=user.last_name,
            account_id=account.id if account else None,
            workspace_id=UUID(workspace_id) if workspace_id else None,
            role=primary_role,
            roles=roles,
            permissions=permissions
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Authentication failed: {str(e)}"
        )


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> CurrentUser:
    """
    Get current user from JWT token without database lookup.
    This is a simplified version that only decodes the token.
    
    Args:
        credentials: Bearer token from Authorization header
        
    Returns:
        Current user context from token
        
    Raises:
        HTTPException: If token is invalid
    """
    try:
        # Decode token
        payload = decode_token(credentials.credentials)
        if not payload:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication credentials",
                headers={"WWW-Authenticate": "Bearer"}
            )
        
        user_id = payload.get("sub")
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token format"
            )
        
        # Get workspace from token if available
        workspace_id = payload.get("workspace_id")
        account_id = payload.get("account_id")
        
        # Build user from token data
        return CurrentUser(
            id=UUID(user_id),
            email=payload.get("email", ""),
            username=payload.get("username"),
            first_name=payload.get("first_name", ""),
            last_name=payload.get("last_name", ""),
            account_id=UUID(account_id) if account_id else None,
            workspace_id=UUID(workspace_id) if workspace_id else None,
            role=payload.get("role"),
            roles=payload.get("roles", []),
            permissions=payload.get("permissions", [])
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Authentication failed: {str(e)}"
        )


async def require_admin(
    current_user: CurrentUser = Depends(get_current_user)
) -> CurrentUser:
    """
    Require Admin role.
    
    Args:
        current_user: Current user context
        
    Returns:
        Current user if authorized
        
    Raises:
        HTTPException: If user is not an admin
    """
    if "Admin" not in current_user.roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin role required"
        )
    return current_user


async def require_admin_or_spg(
    current_user: CurrentUser = Depends(get_current_user)
) -> CurrentUser:
    """
    Require Admin or SPG role.
    
    Args:
        current_user: Current user context
        
    Returns:
        Current user if authorized
        
    Raises:
        HTTPException: If user is not Admin or SPG
    """
    if not any(role in ["Admin", "SPG"] for role in current_user.roles):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin or SPG role required"
        )
    return current_user


async def require_account_access(
    account_id: UUID,
    current_user: CurrentUser = Depends(get_current_user)
) -> CurrentUser:
    """
    Require access to specific account.
    
    Args:
        account_id: Account to check access for
        current_user: Current user context
        
    Returns:
        Current user if authorized
        
    Raises:
        HTTPException: If user doesn't have access to account
    """
    if current_user.account_id != account_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this account"
        )
    return current_user