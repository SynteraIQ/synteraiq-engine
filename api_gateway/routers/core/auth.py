"""
Auth Router

Uses Pydantic models for request validation to generate proper Swagger documentation.
All database operations through service layer.
"""

import asyncio
import logging
from typing import Any, Dict, Optional
from fastapi import Query
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Request, status
from fastapi.security import HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.contracts.v1.core.auth import (
    DirectPasswordResetRequest,
    GoogleAuthRequest,
    LoginRequest,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    RefreshTokenRequest,
    VerifyCredentialsRequest,
    VerifyCredentialsResponse,
)
from api_gateway.dependencies.auth import (
    CurrentUser,
    get_current_user,
    get_user_default_workspace,
)
from api_gateway.dependencies.common import (
    get_client_ip,
    get_request_id,
    get_user_agent,
)
from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.mappers.core.auth import AuthMapper
from api_gateway.middleware.rate_limit import limiter
from api_gateway.middleware.authorization import PermissionChecker
from api_gateway.utils.audit import AuditAction, audit_logger
from api_gateway.validators.core import AuthValidator
from core_platform.config import settings
from core_platform.db.async_session import get_async_session
from core_platform.services.auth_service import AuthService
from core_platform.services.google_auth_service import GoogleAuthError, GoogleAuthService
from core_platform.services.ldap_service import verify_credentials as ldap_verify_credentials
from core_platform.services.core.user_service import UserService
from core_platform.services.core.user_context_service import UserContextService
from core_platform.exceptions.business import (
    AuthenticationException,
    ValidationException
)
from core_platform.services.token_service import decode_token

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["Authentication"])
security = HTTPBearer()

# ============================================================================
# Auth Endpoints
# ============================================================================


@router.post(
    "/google",
    summary="Sign in or sign up with Google",
    description="Verify a Google Identity Services credential and issue a platform session for Family Safety.",
)
@limiter.limit("10 per minute")
async def google_auth(
    request: Request,
    request_body: GoogleAuthRequest,
    session: AsyncSession = Depends(get_async_session),
) -> Dict[str, Any]:
    try:
        return await GoogleAuthService(session).authenticate(
            credential=request_body.credential,
            intent=request_body.intent,
            household_name=request_body.household_name,
            invitation_token=request_body.invitation_token,
        )
    except GoogleAuthError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"message": str(exc), "code": exc.code},
        ) from exc
    except Exception as exc:
        logger.error("Google authentication failed unexpectedly", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"message": "Google sign-in could not be completed.", "code": "GOOGLE_AUTH_FAILED"},
        ) from exc

@router.post(
    "/login",
    summary="User login",
    description="Authenticate user and get JWT token",
    responses={
        200: {"description": "Login successful"},
        401: {"description": "Invalid credentials"},
        422: {"description": "Validation error"},
        429: {"description": "Too many login attempts"}
    }
)
@limiter.limit("5 per minute")  # Strict rate limit for login
async def login(
    request: Request,
    request_body: LoginRequest,
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    user_agent: str = Depends(get_user_agent),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    User login endpoint.

    Authenticates user and returns JWT token with account/workspace info.
    """
    try:
        # Convert Pydantic model to dict for validator
        request_dict = request_body.model_dump()

        # Validate request
        is_valid, validated_data, error_msg = AuthValidator.validate_login(request_dict)
        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": f"Validation error: {error_msg}",
                    "code": "VALIDATION_ERROR"
                }
            )

        logger.info(
            f"Login attempt for: {validated_data['email']}",
            extra={"request_id": request_id, "ip": client_ip}
        )

        # Create service with session
        auth_service = AuthService(session)

        # Authenticate through service (pass session for @transactional)
        auth_result = await auth_service.authenticate(
            session=session,
            email=validated_data["email"],
            password=validated_data["password"],
            account_slug=None  # Multi-tenant login not supported in simplified login
        )

        if not auth_result["success"]:
            logger.warning(f"Login failed for: {validated_data['email']}")

            # Audit failed login attempt
            await audit_logger.log_authentication_async(
                success=False,
                email=validated_data['email'],
                ip_address=client_ip,
                user_agent=user_agent,
                error=auth_result.get("message", "Invalid credentials")
            )

            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={
                    "message": auth_result.get("message", "Invalid email or password"),
                    "code": "AUTH_FAILED"
                }
            )

        logger.info(f"Login successful for: {validated_data['email']}")

        # Audit successful login
        await audit_logger.log_authentication_async(
            success=True,
            email=validated_data['email'],
            ip_address=client_ip,
            user_agent=user_agent,
            user_id=auth_result["user"]["id"],
            account_id=auth_result["account"]["id"],
            request_id=request_id
        )

        # Extract user permissions from the auth result
        token_payload = decode_token(auth_result["access_token"])

        # Transform to response using mapper with IQ modules
        return AuthMapper.to_login_response(
            access_token=auth_result["access_token"],
            refresh_token=auth_result.get("refresh_token", ""),
            user_data=auth_result["user"],
            account_data=auth_result["account"],
            workspace_data=auth_result["workspace"],
            account_status=auth_result.get("account_status"),
        )

    except HTTPException:
        raise
    except AuthenticationException as e:
        logger.warning(f"Authentication error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "message": str(e),
                "code": "AUTH_FAILED"
            }
        )
    except Exception as e:
        logger.error(f"Unexpected error during login: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Login failed. Please try again.",
                "code": "LOGIN_ERROR"
            }
        )


@router.post(
    "/verify-credentials",
    summary="Verify credentials only (no token)",
    description="Check identifier/password against LDAP. No JWT issued. Behind feature flag LDAP_VERIFY_CREDENTIALS_ENABLED.",
    response_model=VerifyCredentialsResponse,
    responses={
        200: {"description": "Verification result (valid true/false)"},
        404: {"description": "Endpoint disabled"},
        422: {"description": "Validation error"},
        429: {"description": "Too many requests"}
    }
)
@limiter.limit("10 per minute")
async def verify_credentials(
    request: Request,
    request_body: VerifyCredentialsRequest,
) -> VerifyCredentialsResponse:
    """
    Verify identifier/password via LDAP only. Returns valid flag and optional email.
    Does not issue tokens. Enabled only when LDAP_VERIFY_CREDENTIALS_ENABLED=true.
    """
    if not settings.LDAP_VERIFY_CREDENTIALS_ENABLED:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"message": "Not found", "code": "NOT_FOUND"}
        )
    identifier = (request_body.identifier or "").strip()
    password = request_body.password or ""
    if not identifier or not password:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"message": "identifier and password are required", "code": "VALIDATION_ERROR"}
        )
    try:
        attrs = await asyncio.to_thread(
            ldap_verify_credentials, identifier, password
        )
    except Exception as e:
        logger.debug("verify_credentials LDAP check failed: %s", type(e).__name__)
        return VerifyCredentialsResponse(valid=False, email=None)
    if attrs and isinstance(attrs, dict):
        email = (attrs.get("email") or "").strip() or None
        return VerifyCredentialsResponse(valid=True, email=email)
    return VerifyCredentialsResponse(valid=False, email=None)


@router.post("/refresh")
async def refresh_token(
    request_body: RefreshTokenRequest,
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Refresh access token using a refresh token.

    Does not require authentication - only a valid refresh token.
    """
    try:
        # Convert Pydantic model to dict for validator
        request_dict = request_body.model_dump()

        # Validate request
        is_valid, validated_data, error_msg = AuthValidator.validate_refresh_token(request_dict)
        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": f"Validation error: {error_msg}",
                    "code": "VALIDATION_ERROR"
                }
            )

        refresh_token_value = validated_data.get("refresh_token")
        if not refresh_token_value:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": "Refresh token is required",
                    "code": "MISSING_REFRESH_TOKEN"
                }
            )

        logger.info("Processing refresh token request")

        # Create service with session
        auth_service = AuthService(session)

        # Refresh token through service - let service validate and extract user info
        refresh_result = await auth_service.refresh_token_with_validation(
            refresh_token=refresh_token_value
        )

        if not refresh_result["success"]:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={
                    "message": refresh_result.get("message", "Invalid refresh token"),
                    "code": "REFRESH_FAILED"
                }
            )

        # Transform to response using mapper
        return AuthMapper.to_refresh_response(
            access_token=refresh_result["access_token"],
            expires_in=refresh_result.get("expires_in", 3600)
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error refreshing token: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to refresh token",
                "code": "REFRESH_ERROR"
            }
        )


@router.get("/me")
async def get_current_user_info(
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get current user information.

    Returns user profile, account memberships, accessible_department_ids (for budget access),
    and IQ modules catalog.
    """
    user_ctx = UserContextService(session)
    accessible_dept_ids = await user_ctx.get_user_accessible_departments(current_user.id)
    # None = admin (sees all); [] or [ids] = non-admin
    accessible_department_ids = [str(did) for did in accessible_dept_ids] if accessible_dept_ids is not None else []

    response_data = AuthMapper.to_user_info_response(
        current_user=current_user,
        accessible_department_ids=accessible_department_ids,
    )
    handler = ServiceHandler(session, current_user)

    return handler.success_response(
        data=response_data,
        message="User information retrieved successfully"
    )


@router.get("/me/accessible-departments")
async def get_current_user_accessible_departments(
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get department IDs the current user can access (from department membership).

    Empty list = admin sees all departments. Non-empty = restrict budget/data to these departments.
    """
    user_ctx = UserContextService(session)
    accessible_dept_ids = await user_ctx.get_user_accessible_departments(current_user.id)
    # None = admin (sees all); [] or [ids] = non-admin
    department_ids = [str(did) for did in accessible_dept_ids] if accessible_dept_ids is not None else []
    handler = ServiceHandler(session, current_user)
    return handler.success_response(
        data={"department_ids": department_ids},
        message="Accessible departments retrieved successfully"
    )


@router.post("/logout")
async def logout(
    request_body: Optional[Dict[str, Any]] = Body(default={}),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Logout endpoint.

    Invalidates tokens and logs the logout event.
    """
    try:
        logger.info(f"Logout for user: {current_user.email}")

        # Validate request if refresh token provided
        validated_data = {}
        if request_body:
            is_valid, validated_data, error_msg = AuthValidator.validate_logout(request_body)
            if not is_valid:
                logger.warning(f"Logout validation error: {error_msg}")

        # Create service with session
        auth_service = AuthService(session)

        # Logout through service
        logout_result = await auth_service.logout(
            user_id=current_user.id,
            refresh_token=validated_data.get("refresh_token")
        )

        # Transform to response using mapper
        return AuthMapper.to_logout_response(
            logged_out=logout_result.get("success", True)
        )

    except Exception as e:
        logger.error(f"Error during logout: {str(e)}", exc_info=True)
        # Logout should always succeed from user perspective
        return AuthMapper.to_logout_response(logged_out=True)


@router.post(
    "/password-reset/request",
    summary="Request password reset",
    description="Send password reset email to user",
    responses={
        200: {"description": "Reset email sent (if email exists)"},
        422: {"description": "Validation error"},
        429: {"description": "Too many requests"}
    }
)
@limiter.limit("3 per 15 minutes")  # Rate limit password reset requests
async def request_password_reset(
    request: Request,
    request_body: PasswordResetRequest,
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Request password reset for a user email.

    This endpoint:
    1. Always returns success (to prevent email enumeration)
    2. Sends reset email if user exists
    3. Generates secure reset token
    4. Rate limited to prevent abuse
    """
    try:
        # Get email from validated request
        email = request_body.email
        logger.info(
            f"Password reset requested",
            extra={"email": email, "request_id": request_id, "ip": client_ip}
        )

        # Create UserService and process request
        user_service = UserService(session)
        result = await user_service.request_password_reset(email)

        # Log the request for security monitoring
        audit_logger.log(
            action=AuditAction.AUTH_PASSWORD_RESET_REQUEST,
            user_id=None,  # No user ID for security
            account_id=None,
            ip_address=client_ip,
            request_id=request_id,
            details={"email": email}
        )

        return {
            "success": True,
            "message": result["message"],
            "request_id": request_id
        }

    except Exception as e:
        logger.error(f"Error processing password reset request: {str(e)}", exc_info=True)
        # Return success even on error to prevent information disclosure
        return {
            "success": True,
            "message": "If the email exists, a password reset link has been sent",
            "request_id": request_id
        }


@router.post(
    "/password-reset/confirm",
    summary="Confirm password reset",
    description="Reset password using token from email",
    responses={
        200: {"description": "Password reset successfully"},
        400: {"description": "Invalid or expired token"},
        422: {"description": "Validation error"}
    }
)
async def confirm_password_reset(
    request_body: PasswordResetConfirmRequest,
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Confirm password reset with token and new password.

    This endpoint:
    1. Validates the reset token
    2. Checks token expiration
    3. Updates user password
    4. Clears reset token
    """
    try:
        # Get data from validated request
        token = request_body.token
        new_password = request_body.new_password

        logger.info(
            f"Password reset confirmation attempt",
            extra={"token_prefix": token[:8], "request_id": request_id, "ip": client_ip}
        )

        # Create UserService and process confirmation
        user_service = UserService(session)
        result = await user_service.confirm_password_reset(token, new_password)

        if result["success"]:
            # Log successful password reset
            audit_logger.log(
                action=AuditAction.AUTH_PASSWORD_RESET_SUCCESS,
                user_id=result.get("user_id"),
                account_id=None,
                ip_address=client_ip,
                request_id=request_id,
                details={"token_used": True}
            )

            return {
                "success": True,
                "message": result["message"],
                "login_required": True
            }
        else:
            raise ValidationException("Password reset failed")

    except ValidationException as e:
        logger.warning(f"Password reset validation error: {str(e)}")

        # Log failed attempt
        audit_logger.log(
            action=AuditAction.AUTH_PASSWORD_RESET_FAILURE,
            user_id=None,
            account_id=None,
            ip_address=client_ip,
            request_id=request_id,
            details={"error": str(e)}
        )

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "message": str(e),
                "code": "RESET_TOKEN_INVALID"
            }
        )
    except Exception as e:
        logger.error(f"Error confirming password reset: {str(e)}", exc_info=True)

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to reset password. Please try again.",
                "code": "RESET_ERROR"
            }
        )


@router.post(
    "/password-reset/direct",
    summary="Direct password reset",
    description="Reset password directly with email and new password (for development/testing)",
    responses={
        200: {"description": "Password reset successfully"},
        400: {"description": "Invalid credentials or user not found"},
        422: {"description": "Validation error"},
        429: {"description": "Too many requests"}
    }
)
@limiter.limit("5 per 15 minutes")  # Rate limit direct password reset
async def direct_password_reset(
    request: Request,
    request_body: DirectPasswordResetRequest,
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Direct password reset endpoint for development/testing.

    This endpoint:
    1. Takes email and new password directly
    2. Updates password immediately without email verification
    3. Should only be used in development environments
    4. Rate limited to prevent abuse
    """
    try:
        # Get data from validated request
        email = request_body.email
        new_password = request_body.new_password

        logger.info(
            f"Direct password reset attempt",
            extra={"email": email, "request_id": request_id, "ip": client_ip}
        )

        # Create UserService and process reset
        user_service = UserService(session)
        result = await user_service.direct_password_reset(email, new_password)

        if result["success"]:
            # TODO: AuditLog successful password reset
            return {
                "success": True,
                "message": result["message"],
                "login_required": True
            }
        else:
            # Provide meaningful error message
            error_message = result["message"]
            if "User not found" in error_message or "not found" in error_message.lower():
                error_message = (
                    f"User with email '{email}' not found. "
                    "Please check the email address or contact your administrator to create an account."
                )

            # TODO: AuditLog failed attempt
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": error_message,
                    "code": "RESET_FAILED",
                    "email": email
                }
            )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in direct password reset: {str(e)}", exc_info=True)

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to reset password. Please try again.",
                "code": "RESET_ERROR"
            }
        )
