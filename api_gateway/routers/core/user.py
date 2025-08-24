"""
User Router for API Gateway - Simplified
"""

import logging
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from api_gateway.dependencies.auth import get_current_user
from core_platform.db.async_session import get_async_session
from core_platform.entities.core.user import User
from core_platform.services.core.user_service import UserService
from core_platform.exceptions import (
    ResourceNotFoundException,
    DuplicateResourceException,
    ValidationException
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/users", tags=["Users"])

# ============================================================================
# Request/Response Models
# ============================================================================

class UserCreate(BaseModel):
    email: EmailStr
    first_name: str
    last_name: str
    password: str
    is_active: bool = True

class UserUpdate(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    is_active: Optional[bool] = None

class UserResponse(BaseModel):
    id: UUID
    email: str
    first_name: str
    last_name: str
    account_id: UUID
    is_active: bool
    is_email_verified: bool
    created_at: str
    updated_at: str

class PasswordChange(BaseModel):
    current_password: str
    new_password: str

# ============================================================================
# Endpoints
# ============================================================================

@router.get("/me", response_model=UserResponse)
async def get_current_user_profile(
    session: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user)
):
    """Get current user's profile."""
    try:
        user_id = UUID(current_user["user_id"])
        
        # Query user directly
        stmt = select(User).where(User.id == user_id)
        result = await session.execute(stmt)
        user = result.scalar_one_or_none()
        
        if not user:
            raise HTTPException(
                status_code=404,
                detail="User not found"
            )
        
        return UserResponse(
            id=user.id,
            email=user.email,
            first_name=user.first_name,
            last_name=user.last_name,
            account_id=user.account_id,
            is_active=user.is_active,
            is_email_verified=user.is_email_verified,
            created_at=user.created_at.isoformat(),
            updated_at=user.updated_at.isoformat()
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting current user: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/", response_model=List[UserResponse])
async def list_users(
    session: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user)
):
    """List all users for the current account."""
    try:
        account_id = UUID(current_user["account_id"])
        
        # Query users directly
        stmt = select(User).where(
            User.account_id == account_id,
            User.deleted_at.is_(None)
        )
        result = await session.execute(stmt)
        users = result.scalars().all()
        
        return [
            UserResponse(
                id=user.id,
                email=user.email,
                first_name=user.first_name,
                last_name=user.last_name,
                account_id=user.account_id,
                is_active=user.is_active,
                is_email_verified=user.is_email_verified,
                created_at=user.created_at.isoformat(),
                updated_at=user.updated_at.isoformat()
            )
            for user in users
        ]
    except Exception as e:
        logger.error(f"Error listing users: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user)
):
    """Get a specific user by ID."""
    try:
        # Query user directly
        stmt = select(User).where(
            User.id == user_id,
            User.deleted_at.is_(None)
        )
        result = await session.execute(stmt)
        user = result.scalar_one_or_none()
        
        if not user:
            raise HTTPException(
                status_code=404,
                detail=f"User {user_id} not found"
            )
        
        # Check if user has access (same account)
        if str(user.account_id) != current_user["account_id"]:
            raise HTTPException(
                status_code=403,
                detail="Access denied to this user"
            )
        
        return UserResponse(
            id=user.id,
            email=user.email,
            first_name=user.first_name,
            last_name=user.last_name,
            account_id=user.account_id,
            is_active=user.is_active,
            is_email_verified=user.is_email_verified,
            created_at=user.created_at.isoformat(),
            updated_at=user.updated_at.isoformat()
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting user: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/", response_model=UserResponse, status_code=201)
async def create_user(
    user_data: UserCreate,
    session: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user)
):
    """Create a new user in the current account."""
    try:
        service = UserService(session)
        
        # Use the service's create_user method
        user = await service.create_user(
            email=user_data.email,
            password=user_data.password,
            first_name=user_data.first_name,
            last_name=user_data.last_name,
            account_id=UUID(current_user["account_id"]),
            created_by=UUID(current_user["user_id"]),
            is_active=user_data.is_active
        )
        
        return UserResponse(
            id=user.id,
            email=user.email,
            first_name=user.first_name,
            last_name=user.last_name,
            account_id=user.account_id,
            is_active=user.is_active,
            is_email_verified=user.is_email_verified,
            created_at=user.created_at.isoformat(),
            updated_at=user.updated_at.isoformat()
        )
    except DuplicateResourceException as e:
        raise HTTPException(status_code=409, detail=str(e))
    except ValidationException as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        logger.error(f"Error creating user: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.put("/me", response_model=UserResponse)
async def update_current_user(
    user_data: UserUpdate,
    session: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user)
):
    """Update current user's profile."""
    try:
        service = UserService(session)
        
        updated_user = await service.update_user(
            user_id=UUID(current_user["user_id"]),
            first_name=user_data.first_name,
            last_name=user_data.last_name,
            is_active=user_data.is_active,
            updated_by=UUID(current_user["user_id"])
        )
        
        return UserResponse(
            id=updated_user.id,
            email=updated_user.email,
            first_name=updated_user.first_name,
            last_name=updated_user.last_name,
            account_id=updated_user.account_id,
            is_active=updated_user.is_active,
            is_email_verified=updated_user.is_email_verified,
            created_at=updated_user.created_at.isoformat(),
            updated_at=updated_user.updated_at.isoformat()
        )
    except ResourceNotFoundException as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"Error updating user: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/me/change-password", status_code=204)
async def change_password(
    password_data: PasswordChange,
    session: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user)
):
    """Change current user's password."""
    try:
        service = UserService(session)
        
        # Use the service's change_password method
        success = await service.change_password(
            user_id=UUID(current_user["user_id"]),
            current_password=password_data.current_password,
            new_password=password_data.new_password
        )
        
        if not success:
            raise HTTPException(
                status_code=401,
                detail="Current password is incorrect"
            )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error changing password: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.delete("/{user_id}", status_code=204)
async def delete_user(
    user_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user)
):
    """Soft delete a user (admin only)."""
    try:
        # Query user directly
        stmt = select(User).where(User.id == user_id)
        result = await session.execute(stmt)
        user = result.scalar_one_or_none()
        
        if not user:
            raise HTTPException(
                status_code=404,
                detail=f"User {user_id} not found"
            )
        
        if str(user.account_id) != current_user["account_id"]:
            raise HTTPException(
                status_code=403,
                detail="Access denied to this user"
            )
        
        # Prevent self-deletion
        if str(user_id) == current_user["user_id"]:
            raise HTTPException(
                status_code=400,
                detail="Cannot delete your own account"
            )
        
        # Soft delete
        from datetime import datetime
        user.deleted_at = datetime.utcnow()
        user.deleted_by = UUID(current_user["user_id"])
        user.is_active = False
        
        await session.commit()
        
    except HTTPException:
        raise
    except Exception as e:
        await session.rollback()
        logger.error(f"Error deleting user: {e}")
        raise HTTPException(status_code=500, detail=str(e))