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
) -> dict:
    """
    Get current user from JWT token.
    
    Returns dict with user information from token payload.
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
        
        # Check if token is expired (decode_token handles this)
        return payload
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

async def require_admin(
    current_user: dict = Depends(get_current_user)
) -> dict:
    """
    Require admin role for the current user.
    
    TODO: Implement proper role checking
    """
    # For now, just return the user
    # In production, check if user has admin role
    return current_user