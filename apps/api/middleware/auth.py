"""
Authentication Middleware

This module provides authentication utilities for FastAPI endpoints.
"""

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session
from typing import Optional
from pydantic import BaseModel
import uuid

from apps.api.db.database import get_db
from apps.api.utils.jwt import decode_jwt_token
from apps.api.services.user_service import UserService


class User(BaseModel):
    """User model for authentication"""
    id: str
    email: str
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    account_id: str
    organization_id: Optional[str] = None
    roles: list = []


async def get_current_user(
    request: Request,
    db: Session = Depends(get_db)
) -> User:
    """
    Get current user from JWT token in request headers
    
    Args:
        request: FastAPI request object
        db: Database session
        
    Returns:
        User object with authentication information
        
    Raises:
        HTTPException: If authentication fails
    """
    try:
        # Get token from Authorization header
        auth_header = request.headers.get("Authorization")
        if not auth_header or not auth_header.startswith("Bearer "):
            raise HTTPException(
                status_code=401,
                detail="Missing or invalid Authorization header"
            )
        
        token = auth_header.replace("Bearer ", "")
        
        # Decode JWT token
        payload = decode_jwt_token(token)
        if not payload:
            raise HTTPException(
                status_code=401,
                detail="Invalid token"
            )
        
        # Get user details from database
        user_service = UserService(db)
        user = user_service.get_user_by_id(payload["user_id"])
        
        if not user:
            # Handle mock token - create a mock user from token payload
            print(f"🔧 Creating mock user from token payload: {payload['user_id']}")
            return User(
                id=payload["user_id"],
                email=payload.get("email", "test@example.com"),
                first_name="Test",
                last_name="User",
                account_id=payload["account_id"],
                organization_id=payload.get("organization_id"),
                roles=payload.get("roles", [])
            )
        
        # Create User object
        return User(
            id=str(user.id),
            email=user.email,
            first_name=user.first_name,
            last_name=user.last_name,
            account_id=payload["account_id"],
            organization_id=payload.get("organization_id"),
            roles=payload.get("roles", [])
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=401,
            detail=f"Authentication failed: {str(e)}"
        ) 