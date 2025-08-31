"""
Authentication dependencies for API Gateway
"""

from typing import Any, List, Optional
from uuid import UUID
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from core_platform.services.token_service import decode_token
from core_platform.db.async_session import get_async_session
from core_platform.entities.core.user import User
from core_platform.entities.core.account import Account
from core_platform.entities.core.memberships import AccountMembership


class CurrentUser(BaseModel):
    """Current user context from JWT token."""
    id: UUID
    email: str
    username: Optional[str]
    first_name: str
    last_name: str
    account_id: UUID  # Required - every user must belong to an account
    workspace_id: UUID  # Required - every user must have a workspace
    role: Optional[str]  # Primary role
    roles: List[str] = []
    permissions: List[str] = []

security = HTTPBearer()

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> CurrentUser:
    """
    Get current user from JWT token.
    
    Returns CurrentUser object with user information from token payload.
    """
    try:
        token = credentials.credentials
        payload = decode_token(token)
        
        if not payload:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication credentials",
                headers={"WWW-Authenticate": "Bearer"},
            )
        
        # Validate required fields
        if not payload.get("account_id"):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User must belong to an account",
                headers={"WWW-Authenticate": "Bearer"},
            )
        
        if not payload.get("workspace_id"):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User must belong to a workspace",
                headers={"WWW-Authenticate": "Bearer"},
            )
        
        # Convert payload dict to CurrentUser object
        return CurrentUser(
            id=UUID(payload.get("sub") or payload.get("user_id")),
            email=payload.get("email", ""),
            username=payload.get("username"),
            first_name=payload.get("first_name", ""),
            last_name=payload.get("last_name", ""),
            account_id=UUID(payload["account_id"]),
            workspace_id=UUID(payload["workspace_id"]),
            role=payload.get("role"),
            roles=payload.get("roles", []),
            permissions=payload.get("permissions", [])
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

async def get_db_session():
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
    Get current user from JWT token with database validation.
    
    Validates that the user and account exist in the database.
    
    Args:
        credentials: Bearer token from Authorization header
        session: Database session
        
    Returns:
        Current user context
        
    Raises:
        HTTPException: If token is invalid or user/account not found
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
        
        user_id = payload.get("sub") or payload.get("user_id")
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token format"
            )
        
        # Get user from database
        stmt = select(User).where(
            User.id == UUID(user_id)
        )
        result = await session.execute(stmt)
        user = result.scalar_one_or_none()
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found"
            )
        
        # Get user's primary account through membership
        account_id = None
        membership_stmt = select(AccountMembership).where(
            AccountMembership.user_id == user.id,
            AccountMembership.status == 'active'  # Note: lowercase 'active'
        ).limit(1)
        membership_result = await session.execute(membership_stmt)
        membership = membership_result.scalar_one_or_none()
        
        if membership:
            account_id = membership.account_id
            # Verify account exists
            stmt = select(Account).where(Account.id == account_id)
            result = await session.execute(stmt)
            account = result.scalar_one_or_none()
            
            if not account:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Account not found"
                )
        
        # Get workspace from token if available
        workspace_id = payload.get("workspace_id")
        
        return CurrentUser(
            id=user.id,
            email=user.email,
            username=getattr(user, 'username', user.email),  # Use email if username not available
            first_name=user.first_name,
            last_name=user.last_name,
            account_id=account_id,
            workspace_id=UUID(workspace_id) if workspace_id else None,
            role=payload.get("role", "User"),
            roles=payload.get("roles", ["User"]),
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
    Require admin role for the current user.
    
    TODO: Implement proper role checking
    """
    # For now, just return the user
    # In production, check if user has admin role
    return current_user