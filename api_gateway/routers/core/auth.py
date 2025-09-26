"""
Auth Router - Clean Architecture

Uses Pydantic models for request validation to generate proper Swagger documentation.
All database operations through service layer.
"""

import logging
from typing import Dict, Any, Optional

from fastapi import APIRouter, Depends, HTTPException, status, Body, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import get_current_user, CurrentUser, get_user_default_workspace
from api_gateway.dependencies.common import get_request_id, get_client_ip, get_user_agent
from api_gateway.dependencies.service_handler import ServiceHandler
from core_platform.db.async_session import get_async_session
from api_gateway.validators.core import AuthValidator
from api_gateway.mappers.core.auth import AuthMapper
from api_gateway.utils.audit import audit_logger, AuditAction
from api_gateway.middleware.rate_limit import limiter
from core_platform.services.auth_service import AuthService
from core_platform.services.core.user_service import UserService
from core_platform.exceptions.business import (
    AuthenticationException,
    ValidationException
)
from api_gateway.contracts.v1.core.auth import (
    LoginRequest,
    RefreshTokenRequest,
    PasswordResetRequest,
    PasswordResetConfirmRequest,
    DirectPasswordResetRequest
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["Authentication"])
security = HTTPBearer()


# ============================================================================
# Helper Functions
# ============================================================================

async def get_iq_modules_with_deployments(
    session: AsyncSession,
    account_id: str,
    workspace_id: Optional[str],
    user_permissions: list
) -> Dict[str, Any]:
    """
    Helper function to fetch IQ modules catalog with deployment information.
    Used by login and /me endpoints.
    """
    from core_platform.configuration.iq_modules_catalog import get_iq_modules_catalog
    from core_platform.configuration.module_setup_tracking import get_module_setup_status
    from core_platform.repositories.core.workspace import WorkspaceRepository

    # Fetch all workspaces for the account to track module deployments
    workspace_repo = WorkspaceRepository(session)
    all_workspaces, _, _ = await workspace_repo.find_by_account_with_pagination(
        account_id,
        page=1,
        page_size=100  # Get up to 100 workspaces
    )

    # Get current workspace settings if user is in a workspace context
    workspace_settings = {}
    current_workspace_name = None
    current_workspace_slug = None

    if workspace_id:
        for workspace in all_workspaces:
            if str(workspace.id) == str(workspace_id):
                current_workspace_name = workspace.name
                current_workspace_slug = workspace.slug
                if hasattr(workspace, 'settings') and workspace.settings:
                    workspace_settings = dict(workspace.settings)
                break

    # Get IQ modules catalog with access control
    catalog = get_iq_modules_catalog(
        user_permissions=user_permissions,
        workspace_settings=workspace_settings
    )

    # Build module deployments across all workspaces
    module_deployments = {}  # module_id -> list of workspace info

    for workspace in all_workspaces:
        if hasattr(workspace, 'settings') and workspace.settings:
            enabled_modules = workspace.settings.get('iq_modules', [])
            for module_id in enabled_modules:
                if module_id not in module_deployments:
                    module_deployments[module_id] = []

                # Get setup status for this module in this workspace
                setup_status = get_module_setup_status(workspace.settings, module_id)

                module_deployments[module_id].append({
                    "workspace_id": str(workspace.id),
                    "workspace_name": workspace.name,
                    "workspace_slug": workspace.slug,
                    "is_current": str(workspace.id) == str(workspace_id) if workspace_id else False,
                    "setup_complete": setup_status.get("is_complete", False),
                    "setup_progress": setup_status.get("progress_percentage", 0),
                    "next_step": setup_status.get("next_step")  # Include next step info
                })

    # Enhance catalog modules with deployment information
    for module in catalog["modules"]:
        module_id = module["id"]

        # Add workspace requirement for product modules
        if module["category"] == "product":
            module["requires_workspace"] = True
        else:
            module["requires_workspace"] = False

        # Add deployment information
        module["deployments"] = module_deployments.get(module_id, [])
        module["deployment_count"] = len(module["deployments"])
        module["is_deployed"] = module_id in module_deployments

        # Mark module as enabled if it's deployed in ANY workspace
        # This fixes the issue where Account Admin without current workspace sees modules as not enabled
        if module["is_deployed"]:
            module["enabled"] = True

    # Add workspace context
    catalog["workspace_context"] = {
        "account_has_workspaces": len(all_workspaces) > 0,
        "total_workspaces": len(all_workspaces),
        "current_workspace": {
            "id": str(workspace_id) if workspace_id else None,
            "name": current_workspace_name,
            "slug": current_workspace_slug,
            "enabled_modules": workspace_settings.get('iq_modules', [])
        } if workspace_id else None,
        "account_slug": None  # Will be set by caller if available
    }

    return catalog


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
            audit_logger.log_authentication(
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
        audit_logger.log(
            action=AuditAction.AUTH_LOGIN,
            user_id=auth_result["user"]["id"],
            account_id=auth_result["account"]["id"],
            ip_address=client_ip,
            user_agent=user_agent,
            request_id=request_id,
            details={
                "email": validated_data['email'],
                "account_slug": auth_result["account"].get("slug")
            }
        )

        # Get IQ modules with deployment information
        # Extract user permissions from the auth result
        from core_platform.services.token_service import decode_token
        token_payload = decode_token(auth_result["access_token"])
        user_permissions = token_payload.get("permissions", []) if token_payload else []

        iq_modules = await get_iq_modules_with_deployments(
            session=session,
            account_id=str(auth_result["account"]["id"]),
            workspace_id=str(auth_result["workspace"]["id"]) if auth_result.get("workspace") else None,
            user_permissions=user_permissions
        )

        # Set account slug in workspace context
        if iq_modules.get("workspace_context"):
            iq_modules["workspace_context"]["account_slug"] = auth_result["account"].get("slug")

        # Transform to response using mapper with IQ modules
        return AuthMapper.to_login_response(
            access_token=auth_result["access_token"],
            refresh_token=auth_result.get("refresh_token", ""),
            user_data=auth_result["user"],
            account_data=auth_result["account"],
            workspace_data=auth_result["workspace"],
            account_status=auth_result.get("account_status"),
            iq_modules_data=iq_modules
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
    Get current user information with IQ modules.

    Returns user profile, account memberships, and IQ modules catalog.
    """
    handler = ServiceHandler(session, current_user)

    # Get user info through service
    user_info = await handler.execute_service(
        service_class=AuthService,
        method_name="get_user_info",
        user_id=current_user.id
    )

    # Extract data from user_info for mapper
    default_workspace_id = user_info.get("default_workspace_id")
    roles = user_info.get("roles")  # Don't default to [], let mapper handle it
    account_info = user_info.get("account")

    # Use mapper for transformation
    response_data = AuthMapper.to_user_info_response(
        current_user=current_user,
        user_info=user_info,
        default_workspace_id=default_workspace_id,
        roles=roles,
        account_info=account_info
    )

    # Get IQ modules with deployment information
    user_permissions = getattr(current_user, 'permissions', [])
    iq_modules = await get_iq_modules_with_deployments(
        session=session,
        account_id=str(current_user.account_id),
        workspace_id=str(current_user.workspace_id) if current_user.workspace_id else None,
        user_permissions=user_permissions
    )

    # Set account slug in workspace context
    if iq_modules.get("workspace_context"):
        iq_modules["workspace_context"]["account_slug"] = current_user.account_slug if hasattr(current_user, 'account_slug') else None

    # Include IQ modules in response
    response_data["iq_modules"] = iq_modules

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
            # Log successful password reset
            audit_logger.log(
                action=AuditAction.AUTH_LOGIN,  # Use existing auth action
                user_id=result.get("user_id"),
                account_id=None,
                ip_address=client_ip,
                request_id=request_id,
                details={"method": "direct_password_reset", "email": email, "success": True}
            )

            return {
                "success": True,
                "message": result["message"],
                "login_required": True
            }
        else:
            # Log failed attempt
            audit_logger.log(
                action=AuditAction.AUTH_FAILED,  # Use existing auth failed action
                user_id=None,
                account_id=None,
                ip_address=client_ip,
                request_id=request_id,
                details={"method": "direct_password_reset", "email": email, "error": result["message"]}
            )

            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": result["message"],
                    "code": "RESET_FAILED"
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


