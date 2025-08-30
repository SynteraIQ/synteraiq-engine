"""
User Router - Clean Architecture Implementation

Clean architecture pattern:
- No Pydantic models in router signatures
- All business logic in service layer
- Uses Dict[str, Any] for request/response
- Validator handles input validation
- Mapper transforms service results
"""

import logging
from typing import Dict, Any, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status, Body, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import get_current_user, CurrentUser
from api_gateway.dependencies.common import get_request_id, get_client_ip, get_user_agent
from api_gateway.utils.audit import audit_logger, AuditAction
from api_gateway.middleware.cache import add_cache_headers, CacheControl
from api_gateway.middleware.rate_limit import limiter
from core_platform.db.async_session import get_async_session
from api_gateway.validators.core.user import UserValidator
from api_gateway.mappers.core.user import UserMapper
from core_platform.services.core.user_service import UserService
from core_platform.services.core.rbac_service import RbacService
from core_platform.exceptions.business import (
    ResourceNotFoundException,
    DuplicateResourceException,
    ValidationException
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/users", tags=["Users"])


# ============================================================================
# Get Current User Profile
# ============================================================================

@router.get("/me")
@limiter.limit("60 per minute")  # Profile access
async def get_current_user_profile(
    request: Request,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    response: Response = None,
) -> Dict[str, Any]:
    """Get current user's profile with complete information."""
    try:
        logger.info(f"Getting profile for user: {current_user.email}")
        
        # Create service with session
        user_service = UserService(session)
        
        # Get user details
        user_data = await user_service.get_user_with_details(current_user.id)
        
        if not user_data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "message": "User profile not found",
                    "code": "USER_NOT_FOUND"
                }
            )
        
        # Add cache headers for user profile
        if response:
            add_cache_headers(
                response,
                cache_control=CacheControl.private(120),  # Cache for 2 minutes
                etag=f"profile-{current_user.id}-{user_data.get('updated_at', 'unknown')}"
            )
        
        # Transform to response using mapper
        return UserMapper.to_profile_dict(user_data)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting user profile: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to get user profile",
                "code": "PROFILE_ERROR"
            }
        )


# ============================================================================
# List Users
# ============================================================================

@router.get("")
@limiter.limit("60 per minute")  # List operations
async def list_users(
    request: Request,
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    account_id: Optional[str] = Query(None, description="Filter by account"),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    response: Response = None,
) -> Dict[str, Any]:
    """List users with pagination and filters."""
    try:
        # Check permission
        rbac_service = RbacService(session, current_user.id)
        has_permission = await rbac_service.check_permission("user.read")
        
        if not has_permission:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": "Permission denied to list users",
                    "code": "PERMISSION_DENIED"
                }
            )
        
        # Validate filters
        is_valid, validated_filters, error_msg = UserValidator.validate_list_filters(
            page=page,
            page_size=page_size,
            is_active=is_active,
            account_id=account_id
        )
        
        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": error_msg,
                    "code": "VALIDATION_ERROR"
                }
            )
        
        # Use current user's account if not specified
        account_uuid = UUID(account_id) if account_id else current_user.account_id
        
        # Get users from service
        user_service = UserService(session)
        result = await user_service.list_users(
            account_id=account_uuid,
            is_active=validated_filters["is_active"],
            limit=validated_filters["page_size"],
            offset=(validated_filters["page"] - 1) * validated_filters["page_size"]
        )
        
        # Transform to response using mapper
        response = UserMapper.to_list_response_dict(
            users=result.get("users", []),
            total=result.get("total", 0)
        )
        
        # Add pagination metadata
        response["page"] = page
        response["page_size"] = page_size
        response["total_pages"] = (response["total"] + page_size - 1) // page_size if response["total"] > 0 else 1
        response["has_next"] = page < response["total_pages"]
        response["has_prev"] = page > 1
        
        # Add cache headers for user listing
        if response:
            add_cache_headers(
                response,
                cache_control=CacheControl.private(60),  # Cache for 1 minute
                etag=None  # Dynamic lists don't cache well with etags
            )
        
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error listing users: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to list users",
                "code": "LIST_ERROR"
            }
        )


# ============================================================================
# Get User by ID
# ============================================================================

@router.get("/{user_id}")
@limiter.limit("60 per minute")  # Read operations
async def get_user(
    request: Request,
    user_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    response: Response = None,
) -> Dict[str, Any]:
    """Get user by ID."""
    try:
        # Check permission
        rbac_service = RbacService(session, current_user.id)
        has_permission = await rbac_service.check_permission("user.read")
        
        # Allow users to view their own profile even without permission
        if not has_permission and user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": "Permission denied to view user",
                    "code": "PERMISSION_DENIED"
                }
            )
        
        # Get user from service
        user_service = UserService(session)
        user_data = await user_service.get_user_by_id(user_id)
        
        if not user_data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "message": f"User with ID {user_id} not found",
                    "code": "USER_NOT_FOUND"
                }
            )
        
        # Add cache headers for user data
        if response:
            add_cache_headers(
                response,
                cache_control=CacheControl.private(180),  # Cache for 3 minutes
                etag=f"user-{user_id}-{user_data.get('updated_at', 'unknown')}"
            )
        
        # Transform to response using mapper
        return UserMapper.to_response_dict(user_data)
        
    except HTTPException:
        raise
    except ResourceNotFoundException as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "message": str(e),
                "code": "USER_NOT_FOUND"
            }
        )
    except Exception as e:
        logger.error(f"Error getting user: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to get user",
                "code": "GET_ERROR"
            }
        )


# ============================================================================
# Create User
# ============================================================================

@router.post("", status_code=status.HTTP_201_CREATED)
@limiter.limit("20 per minute")  # User creation
async def create_user(
    request: Request,
    request_body: Dict[str, Any] = Body(...),
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    user_agent: str = Depends(get_user_agent),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """Create a new user."""
    try:
        # Check permission
        rbac_service = RbacService(session, current_user.id)
        has_permission = await rbac_service.check_permission("user.create")
        
        if not has_permission:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": "Permission denied to create users",
                    "code": "PERMISSION_DENIED"
                }
            )
        
        # Validate request
        is_valid, validated_data, error_msg = UserValidator.validate_create_user(request_body)
        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": f"Validation error: {error_msg}",
                    "code": "VALIDATION_ERROR"
                }
            )
        
        logger.info(f"Creating user: {validated_data['email']}")
        
        # Set account from current user if not provided
        validated_data["account_id"] = current_user.account_id
        
        # Create user through service
        user_service = UserService(session)
        user = await user_service.create_user(
            email=validated_data["email"],
            first_name=validated_data["first_name"],
            last_name=validated_data["last_name"],
            password=validated_data["password"],
            account_id=validated_data["account_id"],
            workspace_id=validated_data.get("workspace_id"),
            is_active=validated_data.get("is_active", True),
            created_by=current_user.id
        )
        
        logger.info(f"User created successfully: {user.email}")
        
        # Audit log user creation
        audit_logger.log(
            action=AuditAction.USER_CREATE,
            user_id=current_user.id,
            account_id=current_user.account_id,
            entity_type="user",
            entity_id=user.id,
            ip_address=client_ip,
            user_agent=user_agent,
            request_id=request_id,
            details={
                "new_user_email": validated_data["email"],
                "new_user_name": f"{validated_data['first_name']} {validated_data['last_name']}",
                "workspace_id": str(validated_data.get("workspace_id")) if validated_data.get("workspace_id") else None,
                "created_by": current_user.email
            }
        )
        
        # Transform to response using mapper
        return UserMapper.to_response_dict(user)
        
    except HTTPException:
        raise
    except DuplicateResourceException as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "message": str(e),
                "code": "DUPLICATE_USER",
                "field": "email"
            }
        )
    except ValidationException as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "message": str(e),
                "code": "VALIDATION_ERROR"
            }
        )
    except Exception as e:
        logger.error(f"Error creating user: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to create user",
                "code": "CREATE_ERROR"
            }
        )


# ============================================================================
# Update Current User
# ============================================================================

@router.put("/me")
@limiter.limit("30 per minute")  # Profile updates
async def update_current_user(
    request: Request,
    request_body: Dict[str, Any] = Body(...),
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    user_agent: str = Depends(get_user_agent),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """Update current user's profile."""
    try:
        # Validate request
        is_valid, validated_data, error_msg = UserValidator.validate_update_user(request_body)
        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": f"Validation error: {error_msg}",
                    "code": "VALIDATION_ERROR"
                }
            )
        
        logger.info(f"Updating profile for user: {current_user.email}")
        
        # Update user through service
        user_service = UserService(session)
        updated_user = await user_service.update_user(
            user_id=current_user.id,
            update_data=validated_data,
            updated_by=current_user.id
        )
        
        logger.info(f"User profile updated successfully: {current_user.email}")
        
        # Audit log profile update
        audit_logger.log(
            action=AuditAction.USER_UPDATE,
            user_id=current_user.id,
            account_id=current_user.account_id,
            entity_type="user",
            entity_id=current_user.id,
            ip_address=client_ip,
            user_agent=user_agent,
            request_id=request_id,
            details={
                "updated_fields": list(validated_data.keys()),
                "user_email": current_user.email,
                "update_type": "self_update"
            }
        )
        
        # Transform to response using mapper
        return UserMapper.to_response_dict(updated_user)
        
    except HTTPException:
        raise
    except ResourceNotFoundException as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "message": str(e),
                "code": "USER_NOT_FOUND"
            }
        )
    except ValidationException as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "message": str(e),
                "code": "VALIDATION_ERROR"
            }
        )
    except Exception as e:
        logger.error(f"Error updating user: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to update user",
                "code": "UPDATE_ERROR"
            }
        )


# ============================================================================
# Change Password
# ============================================================================

@router.post("/me/change-password", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit("10 per minute")  # Strict limit for password changes
async def change_password(
    request: Request,
    request_body: Dict[str, Any] = Body(...),
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    user_agent: str = Depends(get_user_agent),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> None:
    """Change current user's password."""
    try:
        # Validate request
        is_valid, validated_data, error_msg = UserValidator.validate_password_change(request_body)
        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": f"Validation error: {error_msg}",
                    "code": "VALIDATION_ERROR"
                }
            )
        
        logger.info(f"Changing password for user: {current_user.email}")
        
        # Change password through service
        user_service = UserService(session)
        success = await user_service.change_password(
            user_id=current_user.id,
            current_password=validated_data["current_password"],
            new_password=validated_data["new_password"]
        )
        
        if not success:
            # Audit log failed password change
            audit_logger.log(
                action=AuditAction.PASSWORD_CHANGE,
                user_id=current_user.id,
                account_id=current_user.account_id,
                entity_type="user",
                entity_id=current_user.id,
                success=False,
                ip_address=client_ip,
                user_agent=user_agent,
                request_id=request_id,
                details={
                    "user_email": current_user.email,
                    "security_event": "password_change_failed",
                    "error": "invalid_current_password"
                }
            )
            
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={
                    "message": "Current password is incorrect",
                    "code": "INVALID_PASSWORD"
                }
            )
        
        logger.info(f"Password changed successfully for user: {current_user.email}")
        
        # Audit log password change (security event)
        audit_logger.log(
            action=AuditAction.PASSWORD_CHANGE,
            user_id=current_user.id,
            account_id=current_user.account_id,
            entity_type="user",
            entity_id=current_user.id,
            ip_address=client_ip,
            user_agent=user_agent,
            request_id=request_id,
            details={
                "user_email": current_user.email,
                "security_event": "password_change_success"
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error changing password: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to change password",
                "code": "PASSWORD_CHANGE_ERROR"
            }
        )