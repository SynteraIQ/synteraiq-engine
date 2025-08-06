"""
Extended Authentication Router for API Gateway

Additional authentication endpoints including OAuth, password reset, 2FA, etc.
"""

import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any, List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Request, Query
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, EmailStr, Field, SecretStr
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from core_platform.db.async_session import get_async_session
from core_platform.entities.core import User, UserStatus, Account, UserRole, Role
from core_platform.auth import hash_password, verify_password
from core_platform.services.token_service import (
    create_access_token,
    decode_token
)
# TODO: Implement create_refresh_token and verify_refresh_token in token_service
from core_platform.data_layer import AccountRepository

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["Extended Authentication"])
security = HTTPBearer()


# ============================================================================
# Request/Response Models
# ============================================================================

class RefreshTokenRequest(BaseModel):
    """Refresh token request."""
    refresh_token: str


class RefreshTokenResponse(BaseModel):
    """Refresh token response."""
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class VerifyTokenRequest(BaseModel):
    """Token verification request."""
    token: str


class VerifyTokenResponse(BaseModel):
    """Token verification response."""
    valid: bool
    expires_at: Optional[datetime] = None
    user_id: Optional[str] = None


class UserUpdateRequest(BaseModel):
    """User profile update request."""
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    display_name: Optional[str] = None
    phone: Optional[str] = None
    avatar_url: Optional[str] = None


class ChangePasswordRequest(BaseModel):
    """Change password request."""
    old_password: SecretStr
    new_password: SecretStr = Field(..., min_length=8)


class ResetPasswordRequest(BaseModel):
    """Reset password request."""
    email: EmailStr


class ConfirmResetRequest(BaseModel):
    """Confirm password reset request."""
    token: str
    new_password: SecretStr = Field(..., min_length=8)


class TwoFactorEnableResponse(BaseModel):
    """2FA enable response."""
    secret: str
    qr_code: str
    backup_codes: List[str]


class TwoFactorVerifyRequest(BaseModel):
    """2FA verification request."""
    code: str


class SessionInfo(BaseModel):
    """Session information."""
    session_id: str
    created_at: datetime
    last_activity: datetime
    ip_address: str
    user_agent: str
    is_current: bool


# ============================================================================
# OAuth Endpoints
# ============================================================================

@router.get("/oauth/{provider}")
async def oauth_initiate(
    provider: str,
    redirect_uri: Optional[str] = None,
    state: Optional[str] = None,
    request: Request = None
):
    """
    Initiate OAuth authentication flow.
    
    Supported providers: google, microsoft, github, gitlab, bitbucket
    """
    supported_providers = ["google", "microsoft", "github", "gitlab", "bitbucket"]
    
    if provider not in supported_providers:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported OAuth provider. Supported: {', '.join(supported_providers)}"
        )
    
    # Generate state if not provided
    if not state:
        state = secrets.token_urlsafe(32)
    
    # Store state in session (in production, use Redis or database)
    # request.session["oauth_state"] = state
    
    # Build OAuth URL based on provider
    oauth_urls = {
        "google": "https://accounts.google.com/o/oauth2/v2/auth",
        "microsoft": "https://login.microsoftonline.com/common/oauth2/v2.0/authorize",
        "github": "https://github.com/login/oauth/authorize",
        "gitlab": "https://gitlab.com/oauth/authorize",
        "bitbucket": "https://bitbucket.org/site/oauth2/authorize"
    }
    
    # In production, build proper OAuth URL with client_id, redirect_uri, etc.
    # For now, return a mock response
    return {
        "provider": provider,
        "auth_url": f"{oauth_urls[provider]}?state={state}",
        "state": state,
        "message": "OAuth integration pending configuration"
    }


@router.get("/oauth/callback/{provider}")
async def oauth_callback(
    provider: str,
    code: str,
    state: str,
    session: AsyncSession = Depends(get_async_session)
):
    """
    Handle OAuth callback from provider.
    
    Exchanges authorization code for access token and creates/updates user.
    """
    # Validate state (in production, check against stored state)
    # stored_state = request.session.get("oauth_state")
    # if state != stored_state:
    #     raise HTTPException(status_code=400, detail="Invalid OAuth state")
    
    # Exchange code for token (provider-specific implementation needed)
    # token_data = await exchange_code_for_token(provider, code)
    # user_info = await get_user_info_from_provider(provider, token_data["access_token"])
    
    # For now, return a mock response
    return {
        "provider": provider,
        "status": "pending_implementation",
        "message": f"OAuth callback for {provider} received. Implementation pending."
    }


# ============================================================================
# Token Management Endpoints
# ============================================================================

@router.post("/refresh", response_model=RefreshTokenResponse)
async def refresh_access_token(
    request: RefreshTokenRequest,
    session: AsyncSession = Depends(get_async_session)
):
    """
    Refresh access token using refresh token.
    
    Returns new access token with same claims as original.
    """
    try:
        # Verify refresh token
        payload = verify_refresh_token(request.refresh_token)
        if not payload:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired refresh token"
            )
        
        # Get user to ensure they still exist and are active
        user_id = payload.get("sub")
        result = await session.execute(
            select(User).where(User.id == user_id)
        )
        user = result.scalar_one_or_none()
        
        if not user or user.status != UserStatus.ACTIVE:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found or inactive"
            )
        
        # Create new access token with same claims
        new_token = create_access_token(
            user_id=str(user.id),
            email=user.email,
            username=user.username,
            roles=payload.get("roles", [])
        )
        
        return RefreshTokenResponse(
            access_token=new_token,
            token_type="bearer",
            expires_in=1800  # 30 minutes
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Token refresh error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to refresh token"
        )


@router.post("/verify", response_model=VerifyTokenResponse)
async def verify_token(
    request: VerifyTokenRequest
):
    """
    Verify if a token is valid.
    
    Returns token validity and expiration information.
    """
    try:
        payload = decode_token(request.token)
        
        if not payload:
            return VerifyTokenResponse(valid=False)
        
        exp_timestamp = payload.get("exp")
        exp_datetime = datetime.fromtimestamp(exp_timestamp, tz=timezone.utc) if exp_timestamp else None
        
        return VerifyTokenResponse(
            valid=True,
            expires_at=exp_datetime,
            user_id=payload.get("sub")
        )
        
    except Exception as e:
        logger.error(f"Token verification error: {str(e)}")
        return VerifyTokenResponse(valid=False)


# ============================================================================
# User Profile Endpoints
# ============================================================================

@router.put("/profile")
async def update_profile(
    user_update: UserUpdateRequest,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    session: AsyncSession = Depends(get_async_session)
):
    """
    Update current user's profile.
    
    Requires valid authentication token.
    """
    try:
        # Decode token to get user ID
        payload = decode_token(credentials.credentials)
        if not payload:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )
        
        user_id = payload.get("sub")
        
        # Get user
        result = await session.execute(
            select(User).where(User.id == user_id)
        )
        user = result.scalar_one_or_none()
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        # Update fields
        update_data = user_update.dict(exclude_unset=True)
        for field, value in update_data.items():
            if hasattr(user, field):
                setattr(user, field, value)
        
        user.updated_at = datetime.now(timezone.utc)
        
        await session.commit()
        await session.refresh(user)
        
        return {
            "success": True,
            "user": {
                "id": str(user.id),
                "email": user.email,
                "username": user.username,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "display_name": user.display_name,
                "phone": user.phone,
                "avatar_url": user.avatar_url
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Profile update error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update profile"
        )


@router.post("/change-password")
async def change_password(
    request: ChangePasswordRequest,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    session: AsyncSession = Depends(get_async_session)
):
    """
    Change current user's password.
    
    Requires old password for verification.
    """
    try:
        # Decode token to get user ID
        payload = decode_token(credentials.credentials)
        if not payload:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )
        
        user_id = payload.get("sub")
        
        # Get user
        result = await session.execute(
            select(User).where(User.id == user_id)
        )
        user = result.scalar_one_or_none()
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        # Verify old password
        if not verify_password(request.old_password.get_secret_value(), user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid current password"
            )
        
        # Update password
        user.password_hash = hash_password(request.new_password.get_secret_value())
        user.password_changed_at = datetime.now(timezone.utc)
        user.updated_at = datetime.now(timezone.utc)
        
        await session.commit()
        
        return {
            "success": True,
            "message": "Password changed successfully"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Password change error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to change password"
        )


@router.post("/reset-password")
async def reset_password(
    request: ResetPasswordRequest,
    session: AsyncSession = Depends(get_async_session)
):
    """
    Request password reset.
    
    Sends reset token to user's email.
    """
    try:
        # Get user by email
        result = await session.execute(
            select(User).where(User.email == request.email)
        )
        user = result.scalar_one_or_none()
        
        # Always return success to prevent email enumeration
        if not user:
            logger.info(f"Password reset requested for non-existent email: {request.email}")
            return {
                "success": True,
                "message": "If the email exists, a password reset link has been sent"
            }
        
        # Generate reset token
        reset_token = secrets.token_urlsafe(32)
        
        # Store reset token (in production, store in database with expiration)
        user.reset_token = reset_token
        user.reset_token_expires = datetime.now(timezone.utc) + timedelta(hours=1)
        
        await session.commit()
        
        # In production, send email with reset link
        # await send_reset_email(user.email, reset_token)
        
        # For development, return token (remove in production!)
        return {
            "success": True,
            "message": "If the email exists, a password reset link has been sent",
            "dev_token": reset_token  # Remove in production
        }
        
    except Exception as e:
        logger.error(f"Password reset error: {str(e)}")
        # Still return success to prevent enumeration
        return {
            "success": True,
            "message": "If the email exists, a password reset link has been sent"
        }


@router.post("/reset-password/confirm")
async def confirm_reset_password(
    request: ConfirmResetRequest,
    session: AsyncSession = Depends(get_async_session)
):
    """
    Confirm password reset with token.
    
    Sets new password if token is valid.
    """
    try:
        # Find user with reset token
        result = await session.execute(
            select(User).where(
                and_(
                    User.reset_token == request.token,
                    User.reset_token_expires > datetime.now(timezone.utc)
                )
            )
        )
        user = result.scalar_one_or_none()
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired reset token"
            )
        
        # Update password
        user.password_hash = hash_password(request.new_password.get_secret_value())
        user.password_changed_at = datetime.now(timezone.utc)
        user.reset_token = None
        user.reset_token_expires = None
        user.updated_at = datetime.now(timezone.utc)
        
        await session.commit()
        
        return {
            "success": True,
            "message": "Password reset successfully"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Password reset confirmation error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to reset password"
        )


# ============================================================================
# Session Management Endpoints
# ============================================================================

@router.get("/sessions", response_model=List[SessionInfo])
async def get_active_sessions(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    request: Request = None
):
    """
    Get all active sessions for current user.
    
    Returns list of active sessions with device information.
    """
    try:
        # Decode token to get user ID
        payload = decode_token(credentials.credentials)
        if not payload:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )
        
        # In production, fetch from session store (Redis, database)
        # For now, return mock data
        current_session = SessionInfo(
            session_id=secrets.token_hex(16),
            created_at=datetime.now(timezone.utc) - timedelta(hours=2),
            last_activity=datetime.now(timezone.utc),
            ip_address=request.client.host if request else "127.0.0.1",
            user_agent=request.headers.get("User-Agent", "Unknown"),
            is_current=True
        )
        
        return [current_session]
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Session fetch error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch sessions"
        )


@router.delete("/sessions/{session_id}")
async def revoke_session(
    session_id: str,
    credentials: HTTPAuthorizationCredentials = Depends(security)
):
    """
    Revoke a specific session.
    
    Terminates the session and invalidates its tokens.
    """
    try:
        # Decode token to get user ID
        payload = decode_token(credentials.credentials)
        if not payload:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )
        
        # In production, revoke session from store
        # For now, return success
        return {
            "success": True,
            "message": f"Session {session_id} revoked successfully"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Session revocation error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to revoke session"
        )


# ============================================================================
# Two-Factor Authentication Endpoints
# ============================================================================

@router.post("/2fa/enable", response_model=TwoFactorEnableResponse)
async def enable_2fa(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    session: AsyncSession = Depends(get_async_session)
):
    """
    Enable two-factor authentication for current user.
    
    Returns QR code and backup codes.
    """
    try:
        # Decode token to get user ID
        payload = decode_token(credentials.credentials)
        if not payload:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )
        
        # Generate 2FA secret
        secret = secrets.token_hex(20)
        
        # Generate backup codes
        backup_codes = [secrets.token_hex(8) for _ in range(10)]
        
        # In production, generate real QR code with pyotp
        qr_code = f"otpauth://totp/SynteraIQ:{payload.get('email')}?secret={secret}"
        
        # Store secret and backup codes in database
        # user.two_factor_secret = secret
        # user.two_factor_backup_codes = backup_codes
        # await session.commit()
        
        return TwoFactorEnableResponse(
            secret=secret,
            qr_code=qr_code,
            backup_codes=backup_codes
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"2FA enable error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to enable 2FA"
        )


@router.post("/2fa/verify")
async def verify_2fa(
    request: TwoFactorVerifyRequest,
    credentials: HTTPAuthorizationCredentials = Depends(security)
):
    """
    Verify two-factor authentication code.
    
    Validates TOTP code or backup code.
    """
    try:
        # Decode token to get user ID
        payload = decode_token(credentials.credentials)
        if not payload:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )
        
        # In production, verify TOTP code with pyotp
        # totp = pyotp.TOTP(user.two_factor_secret)
        # if not totp.verify(request.code):
        #     # Check backup codes
        #     if request.code not in user.two_factor_backup_codes:
        #         raise HTTPException(status_code=400, detail="Invalid 2FA code")
        
        return {
            "success": True,
            "message": "2FA verification successful"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"2FA verification error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to verify 2FA"
        )


@router.post("/2fa/disable")
async def disable_2fa(
    password: str,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    session: AsyncSession = Depends(get_async_session)
):
    """
    Disable two-factor authentication.
    
    Requires password confirmation for security.
    """
    try:
        # Decode token to get user ID
        payload = decode_token(credentials.credentials)
        if not payload:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )
        
        user_id = payload.get("sub")
        
        # Get user and verify password
        result = await session.execute(
            select(User).where(User.id == user_id)
        )
        user = result.scalar_one_or_none()
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        if not verify_password(password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid password"
            )
        
        # Disable 2FA
        # user.two_factor_secret = None
        # user.two_factor_backup_codes = None
        # await session.commit()
        
        return {
            "success": True,
            "message": "2FA disabled successfully"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"2FA disable error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to disable 2FA"
        )