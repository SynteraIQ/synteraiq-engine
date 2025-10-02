"""
Authentication dependencies for FastAPI routers.
This module avoids circular imports between RBAC and routers.
"""

from uuid import UUID
from fastapi import Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from core_platform.services.token_service import decode_token
from typing import Any, Dict

security = HTTPBearer()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> Dict[str, Any]:
    """Extract current user from JWT token"""
    from fastapi import HTTPException, status
    
    try:
        token = credentials.credentials
        payload = decode_token(token)
        if not payload:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication credentials"
            )
        return payload
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authenticated"
        )


async def get_user_id(current_user: Dict[str, Any]= Depends(get_current_user)) -> UUID:
    """Extract user_id from current user"""
    return UUID(current_user["sub"])


async def get_account_id(current_user: Dict[str, Any]= Depends(get_current_user)) -> UUID:
    """Extract account_id from current user"""
    return UUID(current_user["account_id"])


async def get_current_user_account(current_user: Dict[str, Any]= Depends(get_current_user)) -> Dict[str, Any]:
    """Get current user with account information (alias for backward compatibility)"""
    return current_user