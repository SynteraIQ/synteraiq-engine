"""
Auth Router

Uses Pydantic models for request validation to generate proper Swagger documentation.
All database operations through service layer.
"""

import logging
from typing import Any, Dict, Optional
from fastapi import Query
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Request, status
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
            # TODO: AuditLog failed attempt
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



# ============================================================================
# Available IQ Modules Catalog
# ============================================================================
@router.get(
    "/iq-modules",
    summary="Get IQ Modules Catalog",
    description="Get comprehensive catalog of available IQ modules with metadata, permissions, and quick actions."
)
async def get_iq_modules_catalog(
    _: bool = Depends(PermissionChecker("account.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user),
    workspace_slug: Optional[str] = Query(None, description="Workspace slug to scope catalog")
) -> Dict[str, Any]:
    """
    Get the complete IQ modules catalog from centralized configuration.

    Returns:
    - Complete catalog of IQ modules with detailed metadata
    - Module categories (product/platform)
    - Required permissions for each module
    - Quick actions available for each module
    - Workspace requirements and setup status
    - Which workspaces have each module enabled

    Note: The full catalog is returned without filtering by user permissions.
    Frontend handles filtering based on required_permissions field.
    """
    from core_platform.configuration.iq_modules_catalog import get_iq_modules_catalog
    from core_platform.services.core.workspace_service import WorkspaceService
    from core_platform.repositories.core.workspace import WorkspaceRepository

    handler = ServiceHandler(session, current_user)

    # Get all workspaces for this account to check module deployment
    workspace_repo = WorkspaceRepository(session)
    all_workspaces, _, _ = await workspace_repo.find_by_account_with_pagination(
        current_user.account_id,
        page=1,
        page_size=100  # Get up to 100 workspaces
    )

    # Track module deployment across workspaces
    # Key by both possible identifiers (module id or slug found in settings)
    module_deployments: Dict[str, list] = {}
    workspace_exists = len(all_workspaces) > 0

    # Get current workspace details if user is in a workspace context or via slug
    current_workspace = None
    workspace_enabled_modules = []
    workspace_settings = {}

    workspace_service = WorkspaceService(session)
    if workspace_slug:
        try:
            current_workspace = await workspace_service.get_workspace_by_slug(current_user.account_id, workspace_slug)
        except Exception:
            current_workspace = None
        # Populate workspace settings and enabled modules when resolving by slug
        if current_workspace and hasattr(current_workspace, 'settings') and current_workspace.settings:
            enabled_entries = current_workspace.settings.get('iq_modules', []) or []
            if isinstance(enabled_entries, list):
                workspace_enabled_modules = [str(e) for e in enabled_entries]
            else:
                workspace_enabled_modules = []
            workspace_settings = dict(current_workspace.settings)
    elif current_user.workspace_id:
        current_workspace = await workspace_service.get_workspace(current_user.workspace_id)
        if current_workspace:
            if hasattr(current_workspace, 'settings') and current_workspace.settings:
                enabled_entries = current_workspace.settings.get('iq_modules', []) or []
                # Normalize enabled modules for current workspace (accept IDs or slugs)
                if isinstance(enabled_entries, list):
                    workspace_enabled_modules = [str(e) for e in enabled_entries]
                else:
                    workspace_enabled_modules = []
                workspace_settings = dict(current_workspace.settings)

    # Check all workspaces for module deployments
    for workspace in all_workspaces:
        if hasattr(workspace, 'settings') and workspace.settings:
            enabled_entries = workspace.settings.get('iq_modules', []) or []
            if not isinstance(enabled_entries, list):
                enabled_entries = []
            # Accept both module ids and slugs recorded in settings
            for key in [str(e) for e in enabled_entries]:
                if key not in module_deployments:
                    module_deployments[key] = []

                # Get setup status for this module in this workspace
                from core_platform.configuration.module_setup_tracking import get_module_setup_status
                setup_status = get_module_setup_status(workspace.settings, key)

                module_deployments[key].append({
                    "workspace_id": str(workspace.id),
                    "workspace_name": workspace.name,
                    "workspace_slug": workspace.slug,
                    "is_current": workspace.id == current_user.workspace_id,
                    "setup_complete": setup_status.get("is_complete", False),
                    "setup_progress": setup_status.get("progress_percentage", 0),
                    "next_step": setup_status.get("next_step")  # Include next step info
                })

    # Get user permissions from current_user
    user_permissions = getattr(current_user, 'permissions', [])

    # Debug level logging
    logger.debug(f"[IQ MODULES API] User: {current_user.email}")
    logger.debug(f"[IQ MODULES API] Account ID: {current_user.account_id}")
    logger.debug(f"[IQ MODULES API] Workspace ID: {current_user.workspace_id}")
    logger.debug(f"[IQ MODULES API] User permissions count: {len(user_permissions)}")
    logger.debug(f"[IQ MODULES API] User permissions: {user_permissions}")
    logger.debug(f"[IQ MODULES API] Has workspace.create: {'workspace.create' in user_permissions}")
    logger.debug(f"[IQ MODULES API] Has workspace.update: {'workspace.update' in user_permissions}")

    # Get the complete modules catalog with access control fields
    catalog = get_iq_modules_catalog(
        user_permissions=user_permissions,
        workspace_settings=workspace_settings
    )

    # Enhance catalog with deployment information
    for module in catalog["modules"]:
        module_id = module["id"]
        module_slug = module.get("slug")

        # Use catalog-provided category and domain as authoritative

        # Add workspace requirement for product modules
        if module["category"] == "product":
            module["requires_workspace"] = True
            module["workspace_prerequisite"] = {
                "required": True,
                "exists": workspace_exists,
                "message": "Workspace required for Product IQ modules" if not workspace_exists else None
            }
        else:
            module["requires_workspace"] = False
            module["workspace_prerequisite"] = None

        # Add deployment information
        # Merge deployments found under id or slug
        deployments_by_id = module_deployments.get(module_id, [])
        deployments_by_slug = module_deployments.get(module_slug, []) if module_slug else []
        merged_deployments = deployments_by_id + [d for d in deployments_by_slug if d not in deployments_by_id]
        module["deployments"] = merged_deployments
        module["deployment_count"] = len(merged_deployments)
        module["is_deployed"] = bool(merged_deployments)

        # For current workspace context, compute enabled_in_current_workspace correctly:
        # - Platform modules: never workspace-enabled (not workspace-scoped)
        # - Product modules: true only if present in workspace settings or deployments for current workspace
        if current_workspace:
            if module.get("category") == "product":
                module["enabled_in_current_workspace"] = (
                    (module_id in workspace_enabled_modules) or
                    (module_slug in workspace_enabled_modules if module_slug else False)
                )
            else:
                module["enabled_in_current_workspace"] = False

        # Compute access-related flags used by landing
        required_perms = module.get("required_permissions", []) or []
        has_any_required = any(p in user_permissions for p in required_perms)
        has_read = any((p.endswith(".read") and p in user_permissions) for p in required_perms)
        has_write = any(((p.endswith(".create") or p.endswith(".update") or p.endswith(".delete")) and p in user_permissions) for p in required_perms)

        # Simplified flags:
        # - Platform modules: enabled should not imply workspace enablement; set to False to avoid green dots in UI
        # - Product modules: enabled reflects active status in catalog, but UI should use enabled_in_current_workspace in workspace context
        if module.get("category") == "platform":
            module["enabled"] = False
        else:
            module["enabled"] = module.get("status") == "active"
        module["setup_required"] = False
        module["can_access"] = True
        module["can_setup"] = False
        module["can_activate"] = False
        module["required_permissions"] = required_perms

        # Domain now provided by configuration; keep as-is if present

    # If a specific workspace is requested, filter product modules to those enabled for that workspace
    if workspace_slug and current_workspace:
        filtered_modules = []
        for module in catalog["modules"]:
            try:
                if module.get("category") != "product":
                    filtered_modules.append(module)
                    continue
                # Product module: include only if enabled in current workspace
                enabled_in_current = module.get("enabled_in_current_workspace") is True
                if not enabled_in_current:
                    # Fallback check via deployments list or settings keys
                    deployments = module.get("deployments", []) or []
                    has_deployment_here = any(d.get("workspace_slug") == workspace_slug or str(d.get("workspace_id")) == str(current_workspace.id) for d in deployments)
                    module_id = str(module.get("id"))
                    module_slug_str = str(module.get("slug")) if module.get("slug") else None
                    in_settings = (module_id in workspace_enabled_modules) or (module_slug_str in workspace_enabled_modules if module_slug_str else False)
                    if has_deployment_here or in_settings:
                        filtered_modules.append(module)
                else:
                    filtered_modules.append(module)
            except Exception:
                # Be safe: if any error in filtering, exclude the product module
                pass
        catalog["modules"] = filtered_modules

    # Remove the Account module from platform tiles; Account is handled via Account Management section in UI
    catalog["modules"] = [m for m in catalog["modules"] if str(m.get("id")) != "account"]

    # Add comprehensive workspace context
    # Account status derivation for landing
    account_status = "active"
    try:
        # If system attached a status on account in token context, prefer that via current_user
        # Fallback to 'active'
        if hasattr(current_user, 'account_status') and current_user.account_status:
            account_status = current_user.account_status
    except Exception:
        pass

    catalog["workspace_context"] = {
        "account_has_workspaces": workspace_exists,
        "total_workspaces": len(all_workspaces),
        "current_workspace": {
            "id": str(current_user.workspace_id) if current_user.workspace_id else None,
            "name": current_workspace.name if current_workspace else None,
            "slug": current_workspace.slug if current_workspace else None,
            "enabled_modules": workspace_enabled_modules
        } if current_workspace else None,
        "account_slug": current_user.account_slug if hasattr(current_user, 'account_slug') else None,
        "account_status": account_status
    }

    # User context is already added by the catalog function

    return handler.success_response(
        data=catalog,
        message="IQ modules catalog retrieved successfully"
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
            
            # Get IQ modules with deployment information
            from core_platform.services.token_service import decode_token
            from core_platform.configuration.iq_modules_catalog import get_iq_modules_catalog
            
            token_payload = decode_token(auth_result["access_token"])
            user_permissions = token_payload.get("permissions", []) if token_payload else []
            
            # Get IQ modules catalog (simplified for Azure SSO)
            iq_modules = get_iq_modules_catalog(
                user_permissions=user_permissions,
                workspace_settings={}
            )
            
            # Add workspace context
            iq_modules["workspace_context"] = {
                "account_slug": auth_result["account"].get("slug"),
                "current_workspace": {
                    "id": str(auth_result["workspace"]["id"]) if auth_result.get("workspace") else None,
                    "name": auth_result["workspace"]["name"] if auth_result.get("workspace") else None,
                    "slug": auth_result["workspace"]["slug"] if auth_result.get("workspace") else None,
                }
            }
            
            # Transform to response using mapper
            login_response = AuthMapper.to_login_response(
                access_token=auth_result["access_token"],
                refresh_token=auth_result.get("refresh_token", ""),
                user_data=auth_result["user"],
                account_data=auth_result["account"],
                workspace_data=auth_result["workspace"],
                account_status=auth_result.get("account_status")
            )
            
            # Add IQ modules data to the response
            login_response["iq_modules"] = iq_modules
            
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
        logger.warning(f"Azure SSO authentication error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "message": str(e),
                "code": "AZURE_AUTH_FAILED"
            }
        )
    except Exception as e:
        logger.error(f"Unexpected error during Azure SSO callback: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Azure SSO authentication failed. Please try again.",
                "code": "AZURE_SSO_ERROR"
            }
        )


