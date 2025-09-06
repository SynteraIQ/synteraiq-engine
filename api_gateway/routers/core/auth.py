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
from core_platform.exceptions.business import (
    AuthenticationException
)
from api_gateway.contracts.v1.core.auth import (
    LoginRequest,
    RefreshTokenRequest
)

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
            account_slug=validated_data.get("account_slug")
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
        
        # Transform to response using mapper
        return AuthMapper.to_login_response(
            access_token=auth_result["access_token"],
            refresh_token=auth_result.get("refresh_token", ""),
            user_data=auth_result["user"],
            account_data=auth_result["account"],
            workspace_data=auth_result["workspace"]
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
    Get current user information.
    
    Returns user profile and account memberships.
    """
    handler = ServiceHandler(session, current_user)
    
    # Get user info through service
    user_info = await handler.execute_service(
        service_class=AuthService,
        method_name="get_user_info",
        user_id=current_user.id
    )
    
    # Get user's default workspace
    default_workspace_id = await get_user_default_workspace(current_user, session)
    
    # Use mapper for transformation
    response_data = AuthMapper.to_user_info_response(
        current_user=current_user,
        user_info=user_info,
        default_workspace_id=default_workspace_id
    )
    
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


