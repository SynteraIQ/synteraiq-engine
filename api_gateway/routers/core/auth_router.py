"""
Authentication Router for API Gateway

Handles user authentication, token generation, and OAuth integration.
"""

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Request, Query
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import get_async_session
from core_platform.entities.core import User, UserStatus, Account, UserRole, Role
from core_platform.auth import hash_password, verify_password
from core_platform.services.token_service import create_access_token, decode_token
from core_platform.data_layer import AccountRepository

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["Authentication"])
security = HTTPBearer()


# ============================================================================
# Request/Response Models
# ============================================================================

class LoginRequest(BaseModel):
    """Login request with email and password."""
    email: EmailStr
    password: str = Field(..., min_length=1)


class QuickLoginRequest(BaseModel):
    """Quick login request for test users."""
    email: EmailStr = Field(default="test@example.com")


class TokenResponse(BaseModel):
    """JWT token response."""
    success: bool = True
    access_token: str
    token_type: str = "bearer"
    expires_in: int = Field(description="Token expiration in seconds")
    user: Dict[str, Any]
    account: Optional[Dict[str, Any]] = None
    workspace: Optional[Dict[str, Any]] = None
    roles: list[str] = []
    permissions: list[str] = []


class UserInfoResponse(BaseModel):
    """Current user information response."""
    id: str
    email: str
    username: str
    first_name: str
    last_name: str
    display_name: str
    status: str
    email_verified: bool
    account: Optional[Dict[str, Any]] = None
    roles: list[str] = []
    permissions: list[str] = []


class OAuthInitResponse(BaseModel):
    """OAuth initialization response."""
    auth_url: str
    state: str


# ============================================================================
# Helper Functions
# ============================================================================

async def get_user_with_account_and_roles(
    email: str, 
    session: AsyncSession
) -> Optional[Dict[str, Any]]:
    """
    Get user with their account and role information.
    
    Returns complete user data including account and roles.
    """
    # Get user
    stmt = select(User).where(
        User.email == email,
        User.deleted_at.is_(None)
    )
    result = await session.execute(stmt)
    user = result.scalar_one_or_none()
    
    if not user:
        return None
    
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
    
    # Extract account (prefer account-level roles)
    account = None
    roles = []
    permissions = []
    
    for user_role, role, acc in role_data:
        roles.append(role.name)
        
        # Get permissions from role metadata (temporary until RolePermission table)
        # Note: Role entity doesn't have meta_data field yet, skip for now
        # if hasattr(role, 'meta_data') and role.meta_data and 'permissions' in role.meta_data:
        #     permissions.extend(role.meta_data['permissions'])
        
        # Set account from first account-scoped role
        if acc and not account:
            account = acc
    
    # Remove duplicate permissions
    permissions = list(set(permissions))
    
    return {
        "user": user,
        "account": account,
        "roles": roles,
        "permissions": permissions
    }


async def create_token_response(
    user: User,
    account: Optional[Account],
    roles: list[str],
    permissions: list[str]
) -> TokenResponse:
    """Create a standardized token response."""
    
    # Token payload
    token_data = {
        "sub": str(user.id),
        "email": user.email,
        "username": user.username,
        "roles": roles
    }
    
    if account:
        token_data["account_id"] = str(account.id)
        token_data["account_slug"] = account.slug
    
    # Create token with 30 minute expiration
    access_token = create_access_token(
        data=token_data,
        expires_delta=timedelta(minutes=30)
    )
    
    # Build response
    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in=1800,  # 30 minutes in seconds
        user={
            "id": str(user.id),
            "email": user.email,
            "username": user.username,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "display_name": user.display_name,
            "status": user.status,
            "email_verified": user.email_verified
        },
        account={
            "id": str(account.id),
            "name": account.name,
            "slug": account.slug,
            "display_name": account.display_name,
            "type": account.type.value,
            "status": account.status.value
        } if account else None,
        roles=roles,
        permissions=permissions
    )


# ============================================================================
# Authentication Endpoints
# ============================================================================

@router.post("/login", response_model=TokenResponse)
async def login(
    request: LoginRequest,
    session: AsyncSession = Depends(get_async_session)
):
    """
    Authenticate user with email and password.
    
    Returns JWT token and user information.
    """
    try:
        # Get user data
        user_data = await get_user_with_account_and_roles(request.email, session)
        
        if not user_data:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password"
            )
        
        user = user_data["user"]
        
        # Verify password
        if not verify_password(request.password, user.password_hash):
            # Update failed login attempts
            user.failed_login_attempts += 1
            if user.failed_login_attempts >= 5:
                user.locked_until = datetime.now(timezone.utc) + timedelta(minutes=30)
                user.status = UserStatus.SUSPENDED
            await session.commit()
            
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password"
            )
        
        # Check if account is locked
        if user.locked_until and user.locked_until > datetime.now(timezone.utc):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Account locked until {user.locked_until.isoformat()}"
            )
        
        # Check user status
        if user.status != UserStatus.ACTIVE:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Account is {user.status}"
            )
        
        # Reset failed attempts and update last login
        user.failed_login_attempts = 0
        user.locked_until = None
        user.last_login_at = datetime.now(timezone.utc)
        await session.commit()
        
        # Create token response
        return await create_token_response(
            user=user,
            account=user_data["account"],
            roles=user_data["roles"],
            permissions=user_data["permissions"]
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Login error: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Authentication failed"
        )


@router.post("/quick-login", response_model=TokenResponse)
async def quick_login(
    request: QuickLoginRequest = QuickLoginRequest(),
    session: AsyncSession = Depends(get_async_session)
):
    """
    Quick login for test user (development only).
    
    Uses test@example.com with password Test@123
    """
    # This should be disabled in production
    import os
    if os.getenv("ENVIRONMENT", "development") == "production":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Quick login is disabled in production"
        )
    
    # Use hardcoded test credentials
    login_request = LoginRequest(
        email=request.email,
        password="Test@123"  # Default test password
    )
    
    return await login(login_request, session)


@router.get("/test-token", response_model=TokenResponse)
async def get_test_token(
    email: str = Query(default="test@example.com"),
    session: AsyncSession = Depends(get_async_session)
):
    """
    Get a test JWT token for development/testing (GET method for easy browser access).
    
    Uses test@example.com account.
    """
    # This should be disabled in production
    import os
    if os.getenv("ENVIRONMENT", "development") == "production":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Test token is disabled in production"
        )
    
    # For testing, always return a mock token with proper account setup
    # This simplifies testing without complex user/account/role setup
    # Get real test user from database
    stmt = select(User).where(User.email == "test@example.com")
    result = await session.execute(stmt)
    test_user = result.scalar_one_or_none()
    
    if test_user:
        # Get the actual Example Corporation account
        account_stmt = select(Account).where(Account.slug == "example-corp")
        account_result = await session.execute(account_stmt)
        example_account = account_result.scalar_one_or_none()
        
        if not example_account:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Example Corporation account not found. Run init_gateway_db.py"
            )
        
        # Use real user ID and real account ID
        mock_token_data = {
            "sub": str(test_user.id),
            "email": test_user.email,
            "username": test_user.username or "testuser",
            "account_id": str(example_account.id),  # Use ACTUAL account ID from database
            "account_slug": example_account.slug,
            "roles": ["account_owner", "admin"]  # Add admin role for testing
        }
        
        access_token = create_access_token(
            data=mock_token_data,
            expires_delta=timedelta(minutes=30)
        )
        
        return TokenResponse(
            access_token=access_token,
            token_type="bearer",
            expires_in=1800,
            user={
                "id": mock_token_data["sub"],
                "email": test_user.email,
                "username": test_user.username or "testuser",
                "first_name": test_user.first_name,
                "last_name": test_user.last_name,
                "display_name": test_user.display_name or f"{test_user.first_name} {test_user.last_name}",
                "status": str(test_user.status),
                "email_verified": test_user.email_verified
            },
            account={
                "id": str(example_account.id),  # Use ACTUAL account ID from database
                "name": example_account.name,
                "slug": example_account.slug,
                "display_name": example_account.display_name,
                "type": example_account.type.value,
                "status": example_account.status.value
            },
            roles=["account_owner", "admin"],
            permissions=["*"]
        )
    else:
        # Return error if test user doesn't exist
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Test user not found. Please run: python scripts/seed_data/quick_test_user.py"
        )
    
    # If user exists but no account, create or find test account
    if user_data["user"] and not user_data["account"]:
        from core_platform.entities.core import AccountType, AccountStatus
        from core_platform.data_layer.core_repository import AccountRepository
        from uuid import uuid4
        
        # Check if test account already exists
        account_repo = AccountRepository(session)
        test_account = await account_repo.get_by_slug("test-account")
        
        if not test_account:
            # Create test account for the user
            test_account = Account(
                id=uuid4(),
                name="Test Account",
                slug="test-account",
                display_name="Test Account",
                type=AccountType.BUSINESS,
                status=AccountStatus.ACTIVE,
                settings={"timezone": "UTC", "language": "en"}
            )
            session.add(test_account)
            await session.commit()
            await session.refresh(test_account)
        
        # Create a role to associate user with account
        stmt = select(Role).where(
            Role.user_id == user_data["user"].id,
            Role.account_id == test_account.id
        )
        result = await session.execute(stmt)
        role = result.scalar_one_or_none()
        
        if not role:
            # Create account owner role for the user
            role = Role(
                id=uuid4(),
                name="Account Owner",
                account_id=test_account.id,
                user_id=user_data["user"].id,
                permissions=["*"]
            )
            session.add(role)
            await session.commit()
        
        # Update user_data with account
        user_data["account"] = test_account
        user_data["roles"] = [role]
        
        # Add account_id and account_slug to token data
        token_data = {
            "sub": str(user_data["user"].id),
            "email": user_data["user"].email,
            "username": user_data["user"].username,
            "account_id": str(test_account.id),
            "account_slug": test_account.slug,
            "roles": ["account_owner"]
        }
        
        access_token = create_access_token(
            data=token_data,
            expires_delta=timedelta(minutes=30)
        )
        
        return TokenResponse(
            access_token=access_token,
            token_type="bearer",
            expires_in=1800,
            user={
                "id": str(user_data["user"].id),
                "email": user_data["user"].email,
                "username": user_data["user"].username,
                "first_name": user_data["user"].first_name,
                "last_name": user_data["user"].last_name,
                "display_name": user_data["user"].display_name,
                "status": user_data["user"].status.value,
                "email_verified": user_data["user"].email_verified
            },
            account={
                "id": str(test_account.id),
                "name": test_account.name,
                "slug": test_account.slug,
                "display_name": test_account.display_name,
                "type": test_account.type.value,
                "status": test_account.status.value
            },
            roles=["account_owner"],
            permissions=["*"]
        )
    
    # Return real test user token with account
    return await create_token_response(
        user=user_data["user"],
        account=user_data["account"],
        roles=user_data["roles"],
        permissions=user_data["permissions"]
    )


@router.post("/test-token", response_model=TokenResponse)
async def post_test_token(
    email: str = "test@example.com",
    session: AsyncSession = Depends(get_async_session)
):
    """
    Generate a test JWT token for development/testing (POST method for compatibility).
    
    This endpoint is disabled in production environment.
    Same as GET /test-token but accepts POST requests.
    """
    # Call the GET version to avoid code duplication
    return await get_test_token(email, session)


@router.post("/logout")
async def logout(
    credentials: HTTPAuthorizationCredentials = Depends(security)
):
    """
    Logout user (invalidate token).
    
    Note: Since we use stateless JWTs, this endpoint is mostly for frontend compatibility.
    Token blacklisting can be implemented if needed.
    """
    # TODO: Implement token blacklisting if needed
    return {"success": True, "message": "Logged out successfully"}


@router.get("/me", response_model=UserInfoResponse)
async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    session: AsyncSession = Depends(get_async_session)
):
    """
    Get current user information from JWT token.
    """
    try:
        # Decode token
        token = credentials.credentials
        payload = decode_token(token)
        
        user_id = payload.get("sub")
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )
        
        # Get user with account and roles
        stmt = select(User).where(User.id == UUID(user_id))
        result = await session.execute(stmt)
        user = result.scalar_one_or_none()
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        # Get account if present in token
        account_dict = None
        if payload.get("account_id"):
            account_repo = AccountRepository(session)
            account = await account_repo.get_by_id(UUID(payload["account_id"]))
            if account:
                account_dict = {
                    "id": str(account.id),
                    "name": account.name,
                    "slug": account.slug,
                    "display_name": account.display_name,
                    "type": account.type.value if hasattr(account.type, 'value') else account.type,
                    "status": account.status.value if hasattr(account.status, 'value') else account.status
                }
        
        # Return clean user information
        return UserInfoResponse(
            id=str(user.id),
            email=user.email,
            username=user.username,
            first_name=user.first_name,
            last_name=user.last_name,
            display_name=user.display_name,
            status=user.status,
            email_verified=user.email_verified,
            account=account_dict,
            roles=payload.get("roles", []),
            permissions=[]  # TODO: Load from database
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting current user: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get user information"
        )


@router.post("/refresh")
async def refresh_token(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    session: AsyncSession = Depends(get_async_session)
):
    """
    Refresh an access token.
    
    Takes a valid token and returns a new one with extended expiration.
    """
    try:
        # Decode current token
        token = credentials.credentials
        payload = decode_token(token)
        
        # Create new token with same data
        new_token = create_access_token(
            data={
                "sub": payload.get("sub"),
                "email": payload.get("email"),
                "username": payload.get("username"),
                "account_id": payload.get("account_id"),
                "account_slug": payload.get("account_slug"),
                "roles": payload.get("roles", [])
            },
            expires_delta=timedelta(minutes=30)
        )
        
        return {
            "success": True,
            "access_token": new_token,
            "token_type": "bearer",
            "expires_in": 1800
        }
        
    except Exception as e:
        logger.error(f"Token refresh error: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token"
        )


# ============================================================================
# OAuth Endpoints (Placeholder)
# ============================================================================

@router.get("/oauth/google", response_model=OAuthInitResponse)
async def google_oauth_initiate(
    redirect_uri: Optional[str] = None
):
    """
    Initiate Google OAuth flow.
    
    TODO: Implement OAuth integration
    """
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="OAuth integration not yet implemented"
    )


@router.get("/oauth/microsoft", response_model=OAuthInitResponse)
async def microsoft_oauth_initiate(
    redirect_uri: Optional[str] = None
):
    """
    Initiate Microsoft OAuth flow.
    
    TODO: Implement OAuth integration
    """
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="OAuth integration not yet implemented"
    )


@router.get("/oauth/callback/{provider}")
async def oauth_callback(
    provider: str,
    code: str,
    state: str,
    session: AsyncSession = Depends(get_async_session)
):
    """
    Handle OAuth callback.
    
    TODO: Implement OAuth callback handling
    """
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="OAuth callback not yet implemented"
    )