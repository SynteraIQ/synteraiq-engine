"""
Auth Router

Uses Pydantic models for request validation to generate proper Swagger documentation.
All database operations through service layer.
"""

import logging
from typing import Any, Dict, Optional
from uuid import UUID
from urllib.parse import urlencode

from fastapi import APIRouter, Body, Depends, HTTPException, Request, Query, status
from fastapi.responses import RedirectResponse
from fastapi.security import HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.contracts.v1.core.auth import (
    DirectPasswordResetRequest,
    LoginRequest,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    RefreshTokenRequest,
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
from core_platform.db.async_session import get_async_session
from core_platform.config import settings

from core_platform.services.auth_service import AuthService
from core_platform.services.core.user_service import UserService
from core_platform.services.azure_sso_service import AzureSSOService
from core_platform.exceptions.business import (
    AuthenticationException,
    ValidationException
)
from api_gateway.contracts.v1.core.auth import (
    LoginRequest,
    RefreshTokenRequest,
    PasswordResetRequest,
    PasswordResetConfirmRequest,
    DirectPasswordResetRequest,
    AzureCallbackRequest,
    AzureCallbackResponse
)
from core_platform.services.auth_service import AuthService
from core_platform.services.core.user_service import UserService
from core_platform.services.token_service import decode_token

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["Authentication"])
security = HTTPBearer()

# ============================================================================
# Auth Endpoints
# ============================================================================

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
    Get current user information

    Returns user profile, account memberships, and IQ modules catalog.
    """
    # Use mapper for transformation
    response_data = AuthMapper.to_user_info_response(
        current_user=current_user
    )
    handler = ServiceHandler(session, current_user)

    return handler.success_response(
        data=response_data,
        message="User information retrieved successfully"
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



@router.post(
    "/callback",
    summary="Azure SSO callback",
    description="Verify Azure SSO token and check user registration status. Returns authentication tokens for existing users or registration details for new users.",
    response_model=AzureCallbackResponse,
    responses={
        200: {"description": "Azure SSO verification successful - returns either authentication tokens (existing user) or registration details (new user)"},
        401: {"description": "Invalid Azure token or verification failed"},
        422: {"description": "Validation error"},
        429: {"description": "Too many authentication attempts"},
        503: {"description": "Azure SSO not configured or unavailable"}
    }
)
async def azure_sso_callback(
    request: Request,
    request_body: AzureCallbackRequest,
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    user_agent: str = Depends(get_user_agent),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Azure SSO callback endpoint.

    Validates Azure JWT token and checks if user exists in the system.
    - If user exists: Returns authentication tokens and user data
    - If user doesn't exist: Returns registration details for frontend to handle signup
    """
    try:
        logger.info(
            f"Azure SSO callback for: {request_body.user_info.email}",
            extra={"request_id": request_id, "ip": client_ip}
        )

        # Create Azure SSO service
        azure_sso_service = AzureSSOService(session)

        # Check if Azure SSO is configured
        if not azure_sso_service.azure_config.is_configured():
            logger.error("Azure SSO callback attempted but Azure SSO is not configured")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail={
                    "message": "Azure SSO is not configured",
                    "code": "AZURE_SSO_NOT_CONFIGURED"
                }
            )

        # Verify Azure token and check if user exists
        auth_result = await azure_sso_service.verify_azure_token_and_get_user(
            session=session,
            azure_token=request_body.azure_token,
            user_info=request_body.user_info.model_dump()
        )

        if not auth_result["success"]:
            logger.warning(f"Azure SSO verification failed for: {request_body.user_info.email}")

            # Audit failed verification attempt
            audit_logger.log_authentication(
                success=False,
                email=request_body.user_info.email,
                ip_address=client_ip,
                user_agent=user_agent,
                error=auth_result.get("error", "Azure SSO verification failed")
            )

            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={
                    "message": auth_result.get("error", "Azure SSO verification failed"),
                    "code": "AZURE_AUTH_FAILED"
                }
            )

        # Check if user exists or needs registration
        if auth_result.get("user_exists"):
            # Existing user - return full authentication response
            logger.info(f"Azure SSO authentication successful for existing user: {request_body.user_info.email}")

            # Audit successful login
            audit_logger.log(
                action=AuditAction.AUTH_LOGIN,
                user_id=auth_result["user"]["id"],
                account_id=auth_result["account"]["id"],
                ip_address=client_ip,
                user_agent=user_agent,
                request_id=request_id,
                details={
                    "email": request_body.user_info.email,
                    "account_slug": auth_result["account"].get("slug"),
                    "method": "azure_sso",
                    "azure_tenant_id": request_body.user_info.tenantId
                }
            )

            # Transform to response using mapper (no IQ modules complexity)
            login_response = AuthMapper.to_login_response(
                access_token=auth_result["access_token"],
                refresh_token=auth_result.get("refresh_token", ""),
                user_data=auth_result["user"],
                account_data=auth_result["account"],
                workspace_data=auth_result["workspace"],
                account_status=auth_result.get("account_status")
            )

            # Add the required user_exists field for Azure SSO response
            login_response["user_exists"] = True
            return login_response

        else:
            # New user - return registration needed response
            logger.info(f"Azure SSO verification successful, but user needs registration: {request_body.user_info.email}")

            # Audit verification (not login since user doesn't exist yet)
            audit_logger.log(
                action=AuditAction.AUTH_LOGIN,  # Using existing action
                user_id=None,
                account_id=None,
                ip_address=client_ip,
                user_agent=user_agent,
                request_id=request_id,
                details={
                    "email": request_body.user_info.email,
                    "method": "azure_sso_verification",
                    "azure_tenant_id": request_body.user_info.tenantId,
                    "registration_required": True
                }
            )

            # Automatically send OTP for registration
            try:
                from core_platform.services.otp_service import OTPService, OTPType

                otp_service = OTPService(session=session)
                user_details = auth_result.get("user_details", {})

                # Extract user name from Azure details or email
                user_name = (
                    user_details.get("displayName") or
                    user_details.get("name") or
                    f"{user_details.get('givenName', '')} {user_details.get('surname', '')}".strip() or
                    request_body.user_info.email.split('@')[0].title()
                )

                # Send OTP with Azure context
                otp_result = await otp_service.generate_and_send_otp(
                    email=request_body.user_info.email,
                    user_name=user_name,
                    otp_type=OTPType.AZURE_SSO_SIGNUP,
                    context={
                        "azure_verified": True,
                        "tenant_id": request_body.user_info.tenantId,
                        "azure_id": user_details.get("id"),
                        "user_details": user_details
                    }
                )

                if otp_result.get("success"):
                    logger.info(f"OTP sent automatically for Azure SSO registration: {request_body.user_info.email}")

                    # Return registration needed response with OTP sent confirmation
                    return {
                        "success": True,
                        "user_exists": False,
                        "message": f"OTP sent to {request_body.user_info.email}. Please verify to complete registration.",
                        "user_details": user_details,
                        "azure_verified": True,
                        "registration_required": True,
                        "otp_sent": True,
                        "expires_in_minutes": otp_result.get("expires_in_minutes", 10),
                        "next_steps": {
                            "step": "verify_otp",
                            "endpoint": "/api/v1/core/auth/signup-with-otp",
                            "description": "Enter the OTP code sent to your email to complete registration"
                        }
                    }
                else:
                    logger.error(f"Failed to send OTP for Azure SSO registration: {otp_result.get('message')}")

                    # Fallback to manual OTP request flow
                    return {
                        "success": True,
                        "user_exists": False,
                        "message": "Email verification required. Please request an OTP to complete registration.",
                        "user_details": user_details,
                        "azure_verified": True,
                        "registration_required": True,
                        "otp_sent": False,
                        "otp_error": otp_result.get("message"),
                        "next_steps": {
                            "step": "request_otp",
                            "endpoint": "/api/v1/core/otp/send",
                            "otp_type": "azure_sso_signup",
                            "description": "Send OTP to email for verification before completing signup"
                        }
                    }

            except Exception as e:
                logger.error(f"Error sending OTP for Azure SSO registration: {str(e)}")

                # Fallback to manual OTP request flow
                return {
                    "success": True,
                    "user_exists": False,
                    "message": "Email verification required. Please request an OTP to complete registration.",
                    "user_details": auth_result.get("user_details", {}),
                    "azure_verified": True,
                    "registration_required": True,
                    "otp_sent": False,
                    "otp_error": "Failed to send OTP automatically",
                    "next_steps": {
                        "step": "request_otp",
                        "endpoint": "/api/v1/core/otp/send",
                        "otp_type": "azure_sso_signup",
                        "description": "Send OTP to email for verification before completing signup"
                    }
                }

    except HTTPException:
        raise
    except AuthenticationException as e:
        error_code = getattr(e, 'code', 'AUTHENTICATION_FAILED')
        error_details = getattr(e, 'details', {})

        if error_code in ("AZURE_CONNECTION_TIMEOUT", "AZURE_NETWORK_ERROR", "AZURE_SERVICE_ERROR", "AZURE_SERVICE_UNAVAILABLE"):
            http_status = status.HTTP_503_SERVICE_UNAVAILABLE
            logger.warning(
                f"Azure SSO service unavailable: {error_code} - {str(e)}",
                extra={"error_code": error_code, "error_details": error_details, "request_id": request_id}
            )

            # Audit service unavailable
            audit_logger.log_authentication(
                success=False,
                email=request_body.user_info.email,
                ip_address=client_ip,
                user_agent=user_agent,
                error=f"{error_code}: {str(e)}"
            )

            raise HTTPException(
                status_code=http_status,
                detail={
                    "message": str(e),
                    "code": error_code,
                    "error_type": "service_unavailable",
                    "retry_after": 30,
                    "details": error_details
                }
            )
        else:
            http_status = status.HTTP_401_UNAUTHORIZED
            logger.warning(
                f"Azure SSO authentication error: {error_code} - {str(e)}",
                extra={"error_code": error_code, "error_details": error_details, "request_id": request_id}
            )

            audit_logger.log_authentication(
                success=False,
                email=request_body.user_info.email,
                ip_address=client_ip,
                user_agent=user_agent,
                error=f"{error_code}: {str(e)}"
            )

            raise HTTPException(
                status_code=http_status,
                detail={
                    "message": str(e),
                    "code": error_code,
                    "error_type": "authentication_failed",
                    "details": error_details
                }
            )
    except Exception as e:
        logger.error(
            f"Unexpected error during Azure SSO callback: {str(e)}",
            exc_info=True,
            extra={"request_id": request_id, "ip": client_ip}
        )

        # Audit unexpected error
        audit_logger.log_authentication(
            success=False,
            email=request_body.user_info.email if hasattr(request_body, 'user_info') else None,
            ip_address=client_ip,
            user_agent=user_agent,
            error=f"Unexpected error: {str(e)}"
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Azure SSO authentication failed due to an unexpected error. Please try again later.",
                "code": "AZURE_SSO_ERROR",
                "error_type": "internal_error",
                "retry_after": 60
            }
        )


# ============================================================================
# Google OAuth Authentication Endpoints (Redirect-based flow)
# ============================================================================

@router.get(
    "/google/login",
    summary="Google OAuth login",
    description="Initiate Google OAuth authentication flow. Redirects user to Google for authentication.",
    responses={
        302: {"description": "Redirect to Google OAuth"},
        503: {"description": "Google OAuth not configured"}
    }
)
@limiter.limit("10 per minute")
async def google_oauth_login(
    request: Request,
    redirect_to: str = Query(..., description="Frontend URL to redirect to after authentication"),
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    user_agent: str = Depends(get_user_agent),
) -> RedirectResponse:
    """
    Initiate Google OAuth authentication flow.

    Redirects user to Google OAuth login page. After authentication,
    Google redirects to /auth/google/callback which then redirects
    to the frontend with tokens.
    """
    try:
        from core_platform.services.connect_iq.mcp.google_oauth_handler import (
            GoogleOAuthHandler,
            GoogleOAuthError
        )

        oauth_handler = GoogleOAuthHandler()

        if not oauth_handler.is_configured():
            logger.error("Google OAuth login attempted but Google OAuth is not configured")
            # Redirect to frontend with error
            error_url = f"{redirect_to}?error={urlencode({'message': 'Google OAuth is not configured'})}"
            return RedirectResponse(url=error_url, status_code=302)

        # Generate OAuth authorization URL
        result = oauth_handler.initiate_auth_flow(redirect_to)

        logger.info(
            f"Google OAuth login initiated (redirect_to: {redirect_to})",
            extra={"request_id": request_id, "ip": client_ip}
        )

        # Redirect to Google OAuth
        return RedirectResponse(url=result["authorization_url"], status_code=302)

    except GoogleOAuthError as e:
        logger.error(f"Google OAuth error: {e}", extra={"request_id": request_id})
        error_url = f"{redirect_to}?error={urlencode({'message': str(e)})}"
        return RedirectResponse(url=error_url, status_code=302)
    except Exception as e:
        logger.error(f"Unexpected error initiating Google OAuth: {e}", extra={"request_id": request_id}, exc_info=True)
        error_url = f"{redirect_to}?error={urlencode({'message': 'Failed to initiate Google login'})}"
        return RedirectResponse(url=error_url, status_code=302)


@router.get(
    "/google/callback",
    summary="Google OAuth callback",
    description="Handle Google OAuth callback. Exchanges authorization code for tokens, creates/authenticates user, and redirects to frontend with tokens.",
    responses={
        302: {"description": "Redirect to frontend with tokens or error"},
        400: {"description": "Invalid authorization code or state"},
        503: {"description": "Google OAuth not configured"}
    }
)
@limiter.limit("10 per minute")
async def google_oauth_callback(
    request: Request,
    code: str = Query(..., description="Authorization code from Google"),
    state: str = Query(..., description="State parameter for validation"),
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    user_agent: str = Depends(get_user_agent),
    session: AsyncSession = Depends(get_async_session)
) -> RedirectResponse:
    """
    Handle Google OAuth callback.

    Exchanges authorization code for Google tokens, validates user,
    creates/authenticates user, and redirects to frontend with app tokens.
    """
    try:
        from core_platform.services.connect_iq.mcp.google_oauth_handler import (
            GoogleOAuthHandler,
            GoogleOAuthStateError,
            GoogleOAuthTokenError
        )
        from core_platform.services.google_sso_service import GoogleSSOService

        oauth_handler = GoogleOAuthHandler()

        if not oauth_handler.is_configured():
            logger.error("Google OAuth callback attempted but Google OAuth is not configured")
            error_url = f"{settings.FRONTEND_BASE_URL or 'http://localhost:3002'}/auth/login?error={urlencode({'message': 'Google OAuth is not configured'})}"
            return RedirectResponse(url=error_url, status_code=302)

        # Decode state to get redirect_to
        try:
            state_data = oauth_handler.decode_auth_state(state)
            redirect_to_raw = state_data.get("redirect_to", "/")

            # Ensure redirect_to is a full URL (not relative path)
            if redirect_to_raw.startswith("http://") or redirect_to_raw.startswith("https://"):
                redirect_to = redirect_to_raw
            else:
                # Relative path - prepend frontend base URL
                frontend_base = settings.FRONTEND_BASE_URL or "http://localhost:3002"
                redirect_to = f"{frontend_base}{redirect_to_raw}" if redirect_to_raw.startswith("/") else f"{frontend_base}/{redirect_to_raw}"
        except GoogleOAuthStateError as e:
            logger.error(f"Invalid Google OAuth state: {e}", extra={"request_id": request_id})
            error_url = f"{settings.FRONTEND_BASE_URL or 'http://localhost:3002'}/auth/login?error={urlencode({'message': 'Invalid OAuth state'})}"
            return RedirectResponse(url=error_url, status_code=302)

        # Exchange authorization code for tokens
        try:
            token_response = await oauth_handler.exchange_code_for_tokens(code)
            access_token = token_response["access_token"]
        except GoogleOAuthTokenError as e:
            logger.error(f"Google token exchange failed: {e}", extra={"request_id": request_id})
            error_url = f"{redirect_to}?error={urlencode({'message': 'Failed to exchange authorization code'})}"
            return RedirectResponse(url=error_url, status_code=302)

        # Get user info from Google
        try:
            google_user_info = await oauth_handler.get_user_info(access_token)
        except Exception as e:
            logger.error(f"Failed to get Google user info: {e}", extra={"request_id": request_id})
            error_url = f"{redirect_to}?error={urlencode({'message': 'Failed to get user information'})}"
            return RedirectResponse(url=error_url, status_code=302)

        # Verify token and create/authenticate user
        google_sso_service = GoogleSSOService(session)
        auth_result = await google_sso_service.verify_google_token_and_get_user(
            session=session,
            google_token=access_token,
            user_info=google_user_info
        )

        if not auth_result.get("success"):
            logger.warning(f"Google SSO verification failed: {auth_result.get('error')}")
            error_url = f"{redirect_to}?error={urlencode({'message': auth_result.get('error', 'Authentication failed')})}"
            return RedirectResponse(url=error_url, status_code=302)

        # Audit successful login
        # Convert to string first (handles asyncpg UUID, Python UUID, or string), then to UUID
        user_id = UUID(str(auth_result["user"]["id"]))
        account_id = UUID(str(auth_result["account"]["id"]))

        audit_logger.log(
            action=AuditAction.AUTH_LOGIN,
            user_id=user_id,
            account_id=account_id,
            ip_address=client_ip,
            user_agent=user_agent,
            request_id=request_id,
            details={
                "email": google_user_info.get("email"),
                "account_slug": auth_result["account"].get("slug"),
                "method": "google_oauth"
            }
        )

        # Build redirect URL with tokens
        app_access_token = auth_result["access_token"]
        app_refresh_token = auth_result.get("refresh_token", "")

        redirect_params = {
            "access_token": app_access_token,
            "refresh_token": app_refresh_token,
            "redirect_to": redirect_to  # Preserve original redirect
        }
        redirect_url = f"{redirect_to}?{urlencode(redirect_params)}"

        logger.info(
            f"Google OAuth authentication successful for: {google_user_info.get('email')}",
            extra={"request_id": request_id, "ip": client_ip}
        )

        return RedirectResponse(url=redirect_url, status_code=302)

    except GoogleOAuthStateError as e:
        logger.error(f"Google OAuth state error: {e}", extra={"request_id": request_id})
        error_url = f"{settings.FRONTEND_BASE_URL or 'http://localhost:3002'}/auth/login?error={urlencode({'message': 'Invalid OAuth state'})}"
        return RedirectResponse(url=error_url, status_code=302)
    except GoogleOAuthTokenError as e:
        logger.error(f"Google OAuth token error: {e}", extra={"request_id": request_id})
        error_url = f"{settings.FRONTEND_BASE_URL or 'http://localhost:3002'}/auth/login?error={urlencode({'message': 'OAuth token exchange failed'})}"
        return RedirectResponse(url=error_url, status_code=302)
    except Exception as e:
        logger.error(
            f"Unexpected error in Google OAuth callback: {e}",
            extra={"request_id": request_id},
            exc_info=True
        )
        error_url = f"{settings.FRONTEND_BASE_URL or 'http://localhost:3002'}/auth/login?error={urlencode({'message': 'Authentication failed'})}"
        return RedirectResponse(url=error_url, status_code=302)


# ============================================================================
# Microsoft OAuth Authentication Endpoints (Redirect-based flow)
# ============================================================================

@router.get(
    "/microsoft/login",
    summary="Microsoft OAuth login",
    description="Initiate Microsoft OAuth authentication flow. Redirects user to Microsoft for authentication.",
    responses={
        302: {"description": "Redirect to Microsoft OAuth"},
        503: {"description": "Microsoft OAuth not configured"}
    }
)
@limiter.limit("10 per minute")
async def microsoft_oauth_login(
    request: Request,
    redirect_to: str = Query(..., description="Frontend URL to redirect to after authentication"),
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    user_agent: str = Depends(get_user_agent),
) -> RedirectResponse:
    """
    Initiate Microsoft OAuth authentication flow.

    Redirects user to Microsoft OAuth login page. After authentication,
    Microsoft redirects to /auth/microsoft/callback which then redirects
    to the frontend with tokens.
    """
    try:
        from core_platform.services.connect_iq.mcp.oauth_handler import (
            MicrosoftOAuthHandler,
            OAuthStateError
        )

        oauth_handler = MicrosoftOAuthHandler()

        if not oauth_handler.is_configured():
            logger.error("Microsoft OAuth login attempted but Microsoft OAuth is not configured")
            error_url = f"{redirect_to}?error={urlencode({'message': 'Microsoft OAuth is not configured'})}"
            return RedirectResponse(url=error_url, status_code=302)

        # Generate OAuth authorization URL with auth state
        state = oauth_handler.generate_auth_state(redirect_to)

        # Build authorization URL
        scopes = ["openid", "profile", "email", "User.Read", "offline_access"]
        params = {
            "client_id": oauth_handler.client_id,
            "response_type": "code",
            "redirect_uri": oauth_handler.redirect_uri,
            "scope": " ".join(scopes),
            "state": state,
            "prompt": "select_account",
            "response_mode": "query",
        }
        authorization_url = f"{oauth_handler.authorize_endpoint}?{urlencode(params)}"

        logger.info(
            f"Microsoft OAuth login initiated (redirect_to: {redirect_to})",
            extra={"request_id": request_id, "ip": client_ip}
        )

        # Redirect to Microsoft OAuth
        return RedirectResponse(url=authorization_url, status_code=302)

    except OAuthStateError as e:
        logger.error(f"Microsoft OAuth state error: {e}", extra={"request_id": request_id})
        error_url = f"{redirect_to}?error={urlencode({'message': str(e)})}"
        return RedirectResponse(url=error_url, status_code=302)
    except Exception as e:
        logger.error(f"Unexpected error initiating Microsoft OAuth: {e}", extra={"request_id": request_id}, exc_info=True)
        error_url = f"{redirect_to}?error={urlencode({'message': 'Failed to initiate Microsoft login'})}"
        return RedirectResponse(url=error_url, status_code=302)


@router.get(
    "/microsoft/callback",
    summary="Microsoft OAuth callback",
    description="Handle Microsoft OAuth callback. Exchanges authorization code for tokens, creates/authenticates user, and redirects to frontend with tokens.",
    responses={
        302: {"description": "Redirect to frontend with tokens or error"},
        400: {"description": "Invalid authorization code or state"},
        503: {"description": "Microsoft OAuth not configured"}
    }
)
@limiter.limit("10 per minute")
async def microsoft_oauth_callback(
    request: Request,
    code: str = Query(..., description="Authorization code from Microsoft"),
    state: str = Query(..., description="State parameter for validation"),
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    user_agent: str = Depends(get_user_agent),
    session: AsyncSession = Depends(get_async_session)
) -> RedirectResponse:
    """
    Handle Microsoft OAuth callback.

    Exchanges authorization code for Microsoft tokens, validates user,
    creates/authenticates user, and redirects to frontend with app tokens.
    """
    try:
        from core_platform.services.connect_iq.mcp.oauth_handler import (
            MicrosoftOAuthHandler,
            OAuthStateError,
            OAuthTokenError
        )
        from core_platform.services.azure_sso_service import AzureSSOService
        import httpx

        oauth_handler = MicrosoftOAuthHandler()

        if not oauth_handler.is_configured():
            logger.error("Microsoft OAuth callback attempted but Microsoft OAuth is not configured")
            error_url = f"{settings.FRONTEND_BASE_URL or 'http://localhost:3002'}/auth/login?error={urlencode({'message': 'Microsoft OAuth is not configured'})}"
            return RedirectResponse(url=error_url, status_code=302)

        # Decode state to get redirect_to
        try:
            state_data = oauth_handler.decode_auth_state(state)
            redirect_to_raw = state_data.get("redirect_to", "/")

            # Ensure redirect_to is a full URL (not relative path)
            if redirect_to_raw.startswith("http://") or redirect_to_raw.startswith("https://"):
                redirect_to = redirect_to_raw
            else:
                # Relative path - prepend frontend base URL
                frontend_base = settings.FRONTEND_BASE_URL or "http://localhost:3002"
                redirect_to = f"{frontend_base}{redirect_to_raw}" if redirect_to_raw.startswith("/") else f"{frontend_base}/{redirect_to_raw}"
        except OAuthStateError as e:
            logger.error(f"Invalid Microsoft OAuth state: {e}", extra={"request_id": request_id})
            error_url = f"{settings.FRONTEND_BASE_URL or 'http://localhost:3002'}/auth/login?error={urlencode({'message': 'Invalid OAuth state'})}"
            return RedirectResponse(url=error_url, status_code=302)

        # Exchange authorization code for tokens
        try:
            token_data = {
                "client_id": oauth_handler.client_id,
                "client_secret": oauth_handler.client_secret,
                "code": code,
                "redirect_uri": oauth_handler.redirect_uri,
                "grant_type": "authorization_code",
            }

            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    oauth_handler.token_endpoint,
                    data=token_data,
                    headers={"Content-Type": "application/x-www-form-urlencoded"}
                )

                if response.status_code != 200:
                    error_data = response.json() if response.text else {}
                    error_msg = error_data.get("error_description", response.text)
                    raise OAuthTokenError(f"Token exchange failed: {error_msg}")

                token_response = response.json()
                microsoft_access_token = token_response["access_token"]
                microsoft_id_token = token_response.get("id_token")
        except OAuthTokenError as e:
            logger.error(f"Microsoft token exchange failed: {e}", extra={"request_id": request_id})
            error_url = f"{redirect_to}?error={urlencode({'message': 'Failed to exchange authorization code'})}"
            return RedirectResponse(url=error_url, status_code=302)

        # Get user info from Microsoft Graph
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                graph_response = await client.get(
                    "https://graph.microsoft.com/v1.0/me",
                    headers={"Authorization": f"Bearer {microsoft_access_token}"}
                )
                if graph_response.status_code != 200:
                    raise Exception(f"Failed to get user info: {graph_response.status_code}")
                microsoft_user_info = graph_response.json()
        except Exception as e:
            logger.error(f"Failed to get Microsoft user info: {e}", extra={"request_id": request_id})
            error_url = f"{redirect_to}?error={urlencode({'message': 'Failed to get user information'})}"
            return RedirectResponse(url=error_url, status_code=302)

        # Verify token and create/authenticate user using AzureSSOService
        azure_sso_service = AzureSSOService(session)

        # Prepare user_info dict for AzureSSOService
        # Extract tenant ID from ID token if available
        tenant_id = None
        if microsoft_id_token:
            try:
                from jose import jwt
                from jose.utils import base64url_decode
                import json
                # Decode without verification to extract claims (similar to AzureSSOService)
                token_parts = microsoft_id_token.split('.')
                if len(token_parts) == 3:
                    payload = token_parts[1]
                    payload += '=' * (4 - len(payload) % 4)
                    decoded_payload = base64url_decode(payload.encode())
                    unverified_claims = json.loads(decoded_payload.decode())
                    tenant_id = unverified_claims.get("tid") or unverified_claims.get("tenant_id")
            except Exception:
                pass

        user_info_dict = {
            "email": microsoft_user_info.get("mail") or microsoft_user_info.get("userPrincipalName"),
            "name": microsoft_user_info.get("displayName"),
            "id": microsoft_user_info.get("id"),
            "tenantId": tenant_id  # Extract from ID token if available
        }

        # Use ID token if available for validation, otherwise use access token
        token_to_validate = microsoft_id_token if microsoft_id_token else microsoft_access_token

        # Validate token and get/create user
        auth_result = await azure_sso_service.verify_azure_token_and_get_user(
            session=session,
            azure_token=token_to_validate,
            user_info=user_info_dict
        )

        if not auth_result.get("success") or not auth_result.get("user_exists"):
            logger.warning(f"Microsoft OAuth verification failed: {auth_result.get('error')}")
            error_url = f"{redirect_to}?error={urlencode({'message': auth_result.get('error', 'Authentication failed')})}"
            return RedirectResponse(url=error_url, status_code=302)

        # Audit successful login
        # Convert to string first (handles asyncpg UUID, Python UUID, or string), then to UUID
        user_id = UUID(str(auth_result["user"]["id"]))
        account_id = UUID(str(auth_result["account"]["id"]))

        audit_logger.log(
            action=AuditAction.AUTH_LOGIN,
            user_id=user_id,
            account_id=account_id,
            ip_address=client_ip,
            user_agent=user_agent,
            request_id=request_id,
            details={
                "email": user_info_dict.get("email"),
                "account_slug": auth_result["account"].get("slug"),
                "method": "microsoft_oauth"
            }
        )

        # Build redirect URL with tokens
        app_access_token = auth_result["access_token"]
        app_refresh_token = auth_result.get("refresh_token", "")

        redirect_params = {
            "access_token": app_access_token,
            "refresh_token": app_refresh_token,
            "redirect_to": redirect_to
        }
        redirect_url = f"{redirect_to}?{urlencode(redirect_params)}"

        logger.info(
            f"Microsoft OAuth authentication successful for: {user_info_dict.get('email')}",
            extra={"request_id": request_id, "ip": client_ip}
        )

        return RedirectResponse(url=redirect_url, status_code=302)

    except OAuthStateError as e:
        logger.error(f"Microsoft OAuth state error: {e}", extra={"request_id": request_id})
        error_url = f"{settings.FRONTEND_BASE_URL or 'http://localhost:3002'}/auth/login?error={urlencode({'message': 'Invalid OAuth state'})}"
        return RedirectResponse(url=error_url, status_code=302)
    except OAuthTokenError as e:
        logger.error(f"Microsoft OAuth token error: {e}", extra={"request_id": request_id})
        error_url = f"{settings.FRONTEND_BASE_URL or 'http://localhost:3002'}/auth/login?error={urlencode({'message': 'OAuth token exchange failed'})}"
        return RedirectResponse(url=error_url, status_code=302)
    except Exception as e:
        logger.error(
            f"Unexpected error in Microsoft OAuth callback: {e}",
            extra={"request_id": request_id},
            exc_info=True
        )
        error_url = f"{settings.FRONTEND_BASE_URL or 'http://localhost:3002'}/auth/login?error={urlencode({'message': 'Authentication failed'})}"
        return RedirectResponse(url=error_url, status_code=302)


