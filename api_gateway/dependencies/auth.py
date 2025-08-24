"""
Authentication dependencies for API Gateway
"""

from typing import Optional
from uuid import UUID
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel

from core_platform.services.token_service import decode_token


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
        
        # Convert payload dict to CurrentUser object
        return CurrentUser(
            id=UUID(payload.get("sub") or payload.get("user_id")),
            email=payload.get("email", ""),
            username=payload.get("username"),
            first_name=payload.get("first_name", ""),
            last_name=payload.get("last_name", ""),
            account_id=UUID(payload["account_id"]) if payload.get("account_id") else None,
            workspace_id=UUID(payload["workspace_id"]) if payload.get("workspace_id") else None,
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