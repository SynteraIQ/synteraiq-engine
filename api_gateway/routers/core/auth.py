"""
MVP Authentication Router

Simple authentication endpoints for login and token management.
"""

import logging
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from api_gateway.contracts.v1.core.auth import LoginRequest, LoginResponse, TokenResponse
from core_platform.services.token_service import create_access_token, decode_token
from core_platform.db.async_session import get_async_session
from core_platform.entities.core.user import User
from core_platform.entities.core.account import Account
from core_platform.entities.core.memberships import AccountMembership

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["Authentication"])
security = HTTPBearer()


# ============================================================================
# Helper Functions
# ============================================================================

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    session: AsyncSession = Depends(get_async_session)
) -> User:
    """Get current user from JWT token."""
    token = credentials.credentials
    
    try:
        payload = decode_token(token)
        user_id = payload.get("sub")
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )
        
        # Get user from database
        stmt = select(User).where(User.id == user_id)
        result = await session.execute(stmt)
        user = result.scalar_one_or_none()
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found"
            )
        
        return user
        
    except Exception as e:
        logger.error(f"Token validation error: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token"
        )


# ============================================================================
# Auth Endpoints
# ============================================================================

@router.post("/login", response_model=LoginResponse)
async def login(
    request: LoginRequest,
    session: AsyncSession = Depends(get_async_session)
):
    """User login endpoint."""
    logger.info(f"Login attempt for: {request.email}")
    
    # Find user by email
    stmt = select(User).where(User.email == request.email.lower())
    result = await session.execute(stmt)
    user = result.scalar_one_or_none()
    
    if not user:
        logger.warning(f"Login failed - user not found: {request.email}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password"
        )
    
    # Check password
    if not user.check_password(request.password):
        logger.warning(f"Login failed - invalid password for: {request.email}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password"
        )
    
    # Check if user is active
    if user.status != "active":
        logger.warning(f"Login failed - inactive user: {request.email}")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is not active"
        )
    
    # Get user's account memberships
    stmt = select(AccountMembership).where(
        AccountMembership.user_id == user.id,
        AccountMembership.status == "active"
    ).options(selectinload(AccountMembership.account))
    
    result = await session.execute(stmt)
    memberships = result.scalars().all()
    
    if not memberships:
        logger.warning(f"Login failed - no active accounts for: {request.email}")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No active account memberships"
        )
    
    # Use first active account for now (MVP)
    account = memberships[0].account
    
    # Get workspace for the account
    from core_platform.entities.core.workspace import Workspace
    
    workspace_stmt = select(Workspace).where(
        Workspace.account_id == account.id,
        Workspace.is_default == True
    )
    workspace_result = await session.execute(workspace_stmt)
    workspace = workspace_result.scalar_one_or_none()
    
    # If no default workspace, get any workspace for the account
    if not workspace:
        workspace_stmt = select(Workspace).where(
            Workspace.account_id == account.id
        ).limit(1)
        workspace_result = await session.execute(workspace_stmt)
        workspace = workspace_result.scalar_one_or_none()
    
    if not workspace:
        logger.error(f"No workspace for account: {account.slug}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Account has no workspace configured"
        )
    
    # Create access token with workspace info
    token_data = {
        "sub": str(user.id),
        "email": user.email,
        "account_id": str(account.id),
        "account_slug": account.slug,
        "workspace_id": str(workspace.id),
        "workspace_slug": workspace.slug
    }
    
    access_token = create_access_token(token_data)
    
    # Update last login
    user.last_login_at = datetime.utcnow()
    await session.commit()
    
    logger.info(f"Login successful for: {request.email}")
    
    return LoginResponse(
        access_token=access_token,
        token_type="bearer",
        user_id=str(user.id),
        email=user.email,
        first_name=user.first_name,
        last_name=user.last_name,
        account_id=str(account.id),
        account_slug=account.slug,
        account_name=account.name,
        workspace_id=str(workspace.id),
        workspace_slug=workspace.slug,
        workspace_name=workspace.name
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
    """Refresh access token."""
    logger.info(f"Token refresh for user: {current_user.email}")
    
    # Get user's active account (MVP - use first)
    stmt = select(AccountMembership).where(
        AccountMembership.user_id == current_user.id,
        AccountMembership.status == "active"
    ).options(selectinload(AccountMembership.account))
    
    result = await session.execute(stmt)
    membership = result.scalars().first()
    
    if not membership:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No active account membership"
        )
    
    # Create new token
    token_data = {
        "sub": str(current_user.id),
        "email": current_user.email,
        "account_id": str(membership.account.id),
        "account_slug": membership.account.slug
    }
    
    access_token = create_access_token(token_data)
    
    return TokenResponse(
        access_token=access_token,
        token_type="bearer"
    )


@router.get("/me")
async def get_current_user_info(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
    """Get current user information."""
    # Get account memberships
    stmt = select(AccountMembership).where(
        AccountMembership.user_id == current_user.id,
        AccountMembership.status == "active"
    ).options(selectinload(AccountMembership.account))
    
    result = await session.execute(stmt)
    memberships = result.scalars().all()
    
    accounts = [
        {
            "id": str(m.account.id),
            "name": m.account.name,
            "slug": m.account.slug
        }
        for m in memberships
    ]
    
    return {
        "id": str(current_user.id),
        "email": current_user.email,
        "first_name": current_user.first_name,
        "last_name": current_user.last_name,
        "status": current_user.status,
        "accounts": accounts
    }


@router.post("/logout")
async def logout(current_user: User = Depends(get_current_user)):
    """Logout endpoint (for client-side token removal)."""
    logger.info(f"Logout for user: {current_user.email}")
    return {"message": "Logged out successfully"}


# ============================================================================
# Test/Development Endpoints
# ============================================================================

@router.get("/test-token", response_model=LoginResponse)
async def get_test_token(
    session: AsyncSession = Depends(get_async_session)
):
    """
    🚀 Quick test token for development (GET method for easy browser access).
    
    Returns a valid JWT token for test@example.com / Test@123.
    Useful for quick testing in Postman, curl, or browser.
    
    **Note:** This endpoint should be disabled in production.
    """
    logger.info("🔑 Quick test token endpoint called")
    
    # Use the test account credentials
    test_email = "test@example.com"
    test_password = "Test@123"
    
    # Find test user
    stmt = select(User).where(User.email == test_email)
    result = await session.execute(stmt)
    user = result.scalar_one_or_none()
    
    if not user:
        logger.error(f"Test user not found: {test_email}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Test user not configured. Run 'task db:reset' to create test data."
        )
    
    # Verify password (should always work for test user)
    if not user.check_password(test_password):
        logger.error(f"Test user password mismatch for: {test_email}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Test user password incorrect. Run 'task db:reset' to reset test data."
        )
    
    # Get test user's account and workspace memberships
    stmt = select(AccountMembership).where(
        AccountMembership.user_id == user.id,
        AccountMembership.status == "active"
    ).options(selectinload(AccountMembership.account))
    
    result = await session.execute(stmt)
    membership = result.scalars().first()
    
    if not membership:
        logger.error(f"No account membership for test user: {test_email}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Test user has no account. Run 'task db:reset' to fix test data."
        )
    
    account = membership.account
    
    # Get user's workspace membership (using default workspace for the account)
    from core_platform.entities.core.workspace import Workspace
    from core_platform.entities.core.memberships import WorkspaceMembership
    
    # Get default workspace for the account
    workspace_stmt = select(Workspace).where(
        Workspace.account_id == account.id,
        Workspace.is_default == True
    )
    workspace_result = await session.execute(workspace_stmt)
    workspace = workspace_result.scalar_one_or_none()
    
    # If no default workspace, get any workspace for the account
    if not workspace:
        workspace_stmt = select(Workspace).where(
            Workspace.account_id == account.id
        ).limit(1)
        workspace_result = await session.execute(workspace_stmt)
        workspace = workspace_result.scalar_one_or_none()
    
    if not workspace:
        logger.error(f"No workspace for account: {account.slug}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Account has no workspace. Run 'task db:reset' to fix test data."
        )
    
    # Create access token with workspace info
    token_data = {
        "sub": str(user.id),
        "email": user.email,
        "account_id": str(account.id),
        "account_slug": account.slug,
        "workspace_id": str(workspace.id),
        "workspace_slug": workspace.slug
    }
    
    access_token = create_access_token(token_data)
    
    # Update last login
    user.last_login_at = datetime.utcnow()
    await session.commit()
    
    logger.info(f"✅ Test token generated for: {test_email}")
    
    return LoginResponse(
        access_token=access_token,
        token_type="bearer",
        user_id=str(user.id),
        email=user.email,
        first_name=user.first_name,
        last_name=user.last_name,
        account_id=str(account.id),
        account_slug=account.slug,
        account_name=account.name,
        workspace_id=str(workspace.id),
        workspace_slug=workspace.slug,
        workspace_name=workspace.name
    )


@router.post("/test-token", response_model=LoginResponse)
async def post_test_token(
    session: AsyncSession = Depends(get_async_session)
):
    """
    🚀 Quick test token for development (POST method for Postman compatibility).
    
    Returns a valid JWT token for test@example.com / Test@123.
    Same as GET /test-token but with POST method.
    
    **Note:** This endpoint should be disabled in production.
    """
    return await get_test_token(session)


@router.post("/quick-login", response_model=LoginResponse)
async def quick_login(
    session: AsyncSession = Depends(get_async_session)
):
    """
    🚀 Quick login endpoint for UI compatibility.
    
    Returns a valid JWT token for test@example.com / Test@123.
    This endpoint is used by the UI for quick development login.
    
    **Note:** This endpoint should be disabled in production.
    """
    logger.info("🔑 Quick login endpoint called from UI")
    return await get_test_token(session)


@router.get("/quick-login", response_model=LoginResponse)
async def quick_login_get(
    session: AsyncSession = Depends(get_async_session)
):
    """
    🚀 Quick login endpoint (GET version for browser testing).
    
    Returns a valid JWT token for test@example.com / Test@123.
    
    **Note:** This endpoint should be disabled in production.
    """
    return await get_test_token(session)