"""
Account Router - Clean Architecture

No Pydantic models in router signatures.
Uses plain dictionaries for request/response.
Validation through dedicated validator layer.
"""

import logging
from typing import Optional, Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Response, Query, Body, Request
from fastapi.responses import JSONResponse

from api_gateway.dependencies.auth import get_current_user, CurrentUser
from api_gateway.dependencies.common import PaginationParams, get_request_id, get_client_ip, get_user_agent
from api_gateway.utils.security import validate_email, validate_text_input, sanitize_html
from api_gateway.utils.audit import audit_logger, AuditAction
from api_gateway.middleware.cache import add_cache_headers, CacheControl
from api_gateway.middleware.rate_limit import limiter
from api_gateway.validators.core import AccountValidator
from api_gateway.mappers.core.account import AccountMapper
from api_gateway.constants import MAX_NAME_LENGTH
from core_platform.services.core.account_service import AccountService
from core_platform.exceptions.business import (
    ResourceNotFoundException,
    DuplicateResourceException,
    ValidationException,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/accounts", tags=["accounts"])

# Create service instance (AccountService manages its own session)
service = AccountService()


# ============================================================================
# PUBLIC SIGNUP ENDPOINT (No Authentication Required)
# ============================================================================

@router.post(
    "/public/signup",
    status_code=status.HTTP_201_CREATED,
    summary="Public signup for on-premise",
    description="Create account with admin user - no authentication required"
)
@limiter.limit("5 per minute")  # Strict limit for account creation
async def public_signup(
    request: Request,
    request_body: Dict[str, Any] = Body(...),
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    user_agent: str = Depends(get_user_agent),
    response: Response = None,
) -> Dict[str, Any]:
    """
    Public signup endpoint for on-premise customers.
    
    Features:
    - No authentication required
    - Auto-provisions account immediately
    - Creates admin user with provided password
    - Returns structured response with next steps
    
    Process:
    1. Validates input data
    2. Creates account with ACTIVE status
    3. Creates admin user with owner privileges
    4. Creates default workspace
    5. Returns credentials and guidance
    """
    try:
        # Validate request using signup validator
        is_valid, validated_data, error_msg = AccountValidator.validate_signup(request_body)
        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": f"Validation error: {error_msg}",
                    "code": "VALIDATION_ERROR"
                }
            )
        
        # Sanitize and validate inputs
        validated_data['company_name'] = validate_text_input(
            validated_data['company_name'],
            'company_name',
            max_length=MAX_NAME_LENGTH
        )
        
        validated_data['admin_email'] = validate_email(validated_data['admin_email'])
        
        # Log signup attempt with request context
        logger.info(
            f"Public signup attempt for {validated_data['company_name']} ({validated_data['admin_email']})",
            extra={
                "request_id": request_id,
                "client_ip": client_ip,
                "company": validated_data['company_name']
            }
        )
        
        # Prepare account data
        account_data = {
            "name": validated_data["company_name"],
            "slug": validated_data.get("company_slug") or validated_data["company_name"].lower().replace(' ', '-'),
            "status": "ACTIVE",  # Auto-activate for on-premise
            "primary_email": validated_data["admin_email"],
            "subscription_tier": validated_data.get("subscription_tier", "trial"),
            "max_workspaces": 10,
            "max_users": 50,
        }
        
        # Create account with admin user
        account, workspace_id, admin_user_id, temp_password = await service.create_account_with_admin(
            account_data=account_data,
            admin_email=validated_data["admin_email"],
            admin_first_name=validated_data["admin_first_name"],
            admin_last_name=validated_data["admin_last_name"],
            admin_password=validated_data["admin_password"],
            default_workspace_name=validated_data.get("workspace_name", "Main Workspace")
        )
        
        # Log successful creation with audit trail
        logger.info(
            f"Account created successfully: {account.slug} "
            f"(ID: {account.id}, Admin: {validated_data['admin_email']})"
        )
        
        # Audit log account creation
        audit_logger.log(
            action=AuditAction.ACCOUNT_CREATE,
            user_id=admin_user_id,
            account_id=account.id,
            entity_type="account",
            entity_id=account.id,
            ip_address=client_ip,
            user_agent=user_agent,
            request_id=request_id,
            details={
                "company_name": validated_data["company_name"],
                "admin_email": validated_data["admin_email"],
                "account_slug": account.slug,
                "signup_method": "public_signup"
            }
        )
        
        # For now, create minimal response objects
        # In production, these would be fetched from repositories
        workspace_name = validated_data.get("workspace_name") or "Main Workspace"
        workspace = {
            'id': str(workspace_id),
            'name': workspace_name,
            'slug': workspace_name.lower().replace(' ', '-')
        }
        
        admin_user = {
            'id': str(admin_user_id),
            'email': validated_data["admin_email"],
            'first_name': validated_data["admin_first_name"],
            'last_name': validated_data["admin_last_name"],
            'status': 'active'
        }
        
        # Prepare RBAC setup summary (basic for now)
        rbac_setup = {
            "roles_created": ["account_admin", "workspace_admin"],
            "permissions_count": 32,
            "user_roles_assigned": [
                {"role": "account_admin", "scope": "account"},
                {"role": "workspace_admin", "scope": "workspace"}
            ]
        }
        
        # TODO: Generate actual JWT tokens
        access_token = None
        refresh_token = None
        
        # Prepare response using signup mapper
        response_data = AccountMapper.to_signup_response(
            account=account,
            admin_user=admin_user,
            workspace=workspace,
            rbac_setup=rbac_setup,
            access_token=access_token,
            refresh_token=refresh_token
        )
        
        return response_data
        
    except DuplicateResourceException as e:
        # Handle duplicate resources with specific error messages
        logger.warning(f"Duplicate resource during signup: {str(e)}")
        
        # Audit failed signup attempt
        audit_logger.log(
            action=AuditAction.ACCOUNT_CREATE,
            success=False,
            ip_address=client_ip,
            user_agent=user_agent,
            request_id=request_id,
            details={
                "error": "duplicate_resource",
                "company_name": request_body.get("company_name"),
                "admin_email": request_body.get("admin_email"),
                "error_message": str(e)
            }
        )
        
        error_detail = {
            "message": str(e),
            "code": "DUPLICATE_RESOURCE"
        }
        
        # Determine which field caused the conflict
        error_msg = str(e).lower()
        if "email" in error_msg:
            error_detail.update({
                "field": "admin_email",
                "code": "DUPLICATE_EMAIL",
                "message": "This email is already registered. Please login or use a different email."
            })
        elif "slug" in error_msg or "name" in error_msg:
            # Generate suggestions for alternative names
            from core_platform.utils.slugify import slugify
            base_slug = slugify(validated_data.get("company_name", ""))
            suggestions = [
                f"{base_slug}-1",
                f"{base_slug}-2024",
                f"{base_slug}-corp",
                f"{base_slug}-inc"
            ]
            error_detail.update({
                "field": "company_name",
                "code": "DUPLICATE_NAME",
                "message": f"Organization name '{validated_data.get('company_name', '')}' is already taken.",
                "suggestions": suggestions[:3]
            })
        
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=error_detail
        )
    
    except ValidationException as e:
        logger.warning(f"Validation error during signup: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "message": str(e),
                "code": "VALIDATION_ERROR"
            }
        )
    
    except Exception as e:
        logger.error(f"Unexpected error during public signup: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to create account. Please try again or contact support.",
                "code": "SIGNUP_FAILED"
            }
        )


@router.post(
    "/public/check-availability",
    summary="Check slug/email availability",
    description="Check if organization name or email is available for signup"
)
@limiter.limit("20 per minute")  # Allow frequent availability checks
async def check_availability(
    request: Request,
    organization_name: Optional[str] = Query(None, description="Organization name to check"),
    email: Optional[str] = Query(None, description="Email address to check"),
    response: Response = None,
) -> Dict[str, Any]:
    """
    Check availability before signup.
    Useful for real-time form validation.
    
    Returns availability status and suggestions for alternatives if not available.
    """
    try:
        result = {"success": True}
        
        if organization_name:
            # Generate slug from organization name
            from core_platform.utils.slugify import slugify
            slug = slugify(organization_name)
            
            # Check slug availability using AccountService
            available, suggestions = await service.check_slug_availability(slug)
            
            result["organization_name"] = {
                "value": organization_name,
                "available": available,
                "slug": slug,
                "suggestions": suggestions[:3] if not available else []
            }
        
        if email:
            email = email.lower().strip()
            
            # Check if email exists through service
            exists = await service.check_email_exists(email)
            
            result["email"] = {
                "value": email,
                "available": not exists
            }
        
        if not organization_name and not email:
            raise ValidationException("Provide either organization_name or email to check")
        
        # Add cache headers for availability checks
        if response:
            add_cache_headers(
                response,
                cache_control=CacheControl.public(60),  # Cache for 1 minute
                etag=None  # Don't cache unique checks
            )
        
        return result
        
    except ValidationException as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"message": str(e), "code": "INVALID_REQUEST"}
        )
    except Exception as e:
        logger.error(f"Error checking availability: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"message": "Failed to check availability", "code": "CHECK_FAILED"}
        )


@router.get(
    "/public/signup-config",
    summary="Get signup configuration",
    description="Get configuration options for signup form"
)
@limiter.limit("100 per minute")  # High limit for config endpoint
async def get_signup_config(
    request: Request,
    response: Response = None,
) -> Dict[str, Any]:
    """
    Get signup configuration for frontend.
    Includes available options, defaults, and validation rules.
    
    This helps build dynamic forms that adapt to backend configuration.
    """
    config_response = {
        "success": True,
        "config": {
            "defaults": {
                "type": "BUSINESS",
                "country": "IND",
                "currency": "INR",
                "timezone": "Asia/Kolkata",
                "language": "en-IN",
                "max_workspaces": 10,
                "max_users": 50
            },
            "validation": {
                "name": {
                    "min_length": 2,
                    "max_length": 255,
                    "required": True
                },
                "admin_email": {
                    "required": True,
                    "type": "email"
                },
                "admin_password": {
                    "min_length": 8,
                    "max_length": 128,
                    "required": True,
                    "requirements": [
                        "At least 8 characters",
                        "Mix of letters and numbers recommended",
                        "Special characters allowed"
                    ]
                },
                "admin_first_name": {
                    "min_length": 1,
                    "max_length": 100,
                    "required": True
                },
                "admin_last_name": {
                    "min_length": 1,
                    "max_length": 100,
                    "required": True
                }
            },
            "features": {
                "auto_generate_password": False,
                "auto_activate_account": True,
                "email_verification_required": False,
                "captcha_required": False
            }
        }
    }
    
    # Add cache headers for config endpoint
    if response:
        add_cache_headers(
            response,
            cache_control=CacheControl.public(300),  # Cache for 5 minutes
            etag="config-v1"  # Version-based caching
        )
    
    return config_response


# ============================================================================
# AUTHENTICATED ACCOUNT OPERATIONS
# ============================================================================

@router.post("/", status_code=status.HTTP_201_CREATED)
@limiter.limit("10 per minute")  # Admin account creation
async def create_account(
    request: Request,
    request_body: Dict[str, Any] = Body(...),
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    user_agent: str = Depends(get_user_agent),
    current_user: CurrentUser = Depends(get_current_user),
) -> Dict[str, Any]:
    """
    Create new account with admin user and default workspace.
    Requires authentication (platform admin).
    """
    try:
        # Check if user is platform admin
        if "platform_admin" not in current_user.roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Platform admin role required"
            )
        
        # Validate request
        is_valid, validated_data, error_msg = AccountValidator.validate_create(request_body)
        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Validation error: {error_msg}"
            )
        
        # Prepare account data
        account_data = {
            "name": validated_data["account_name"],
            "slug": validated_data["account_slug"]
        }
        
        # Create account
        account, workspace_id, admin_user_id, temp_password = await service.create_account_with_admin(
            account_data=account_data,
            admin_email=validated_data["admin_email"],
            admin_first_name=validated_data["admin_first_name"],
            admin_last_name=validated_data["admin_last_name"],
            admin_password=validated_data.get("admin_password"),
        )
        
        # Audit log admin account creation
        audit_logger.log(
            action=AuditAction.ACCOUNT_CREATE,
            user_id=current_user.id,
            account_id=current_user.account_id,
            entity_type="account",
            entity_id=account.id,
            ip_address=client_ip,
            user_agent=user_agent,
            request_id=request_id,
            details={
                "account_name": validated_data["account_name"],
                "admin_email": validated_data["admin_email"],
                "created_by": "platform_admin"
            }
        )
        
        return {
            "account": AccountMapper.to_response_dict(account),
            "workspace_id": str(workspace_id),
            "admin_user_id": str(admin_user_id),
            "temporary_password": temp_password,
        }
        
    except DuplicateResourceException as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    except ValidationException as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to create account: {str(e)}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.get("/{account_id}")
@limiter.limit("60 per minute")  # Read operations
async def get_account(
    request: Request,
    account_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    response: Response = None,
) -> Dict[str, Any]:
    """Get account details by ID."""
    try:
        # Check access - users can only see their own account unless platform admin
        if current_user.account_id != account_id and "platform_admin" not in current_user.roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied"
            )
        
        account = await service.get_account(account_id)
        
        # Add cache headers for account data
        if response:
            add_cache_headers(
                response,
                cache_control=CacheControl.private(120),  # Cache for 2 minutes
                etag=f"account-{account_id}-{account.updated_at}"
            )
        
        return AccountMapper.to_response_dict(account)
        
    except ResourceNotFoundException:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Account {account_id} not found"
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get account: {str(e)}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.patch("/{account_id}")
@limiter.limit("30 per minute")  # Update operations
async def update_account(
    request: Request,
    account_id: UUID,
    request_body: Dict[str, Any] = Body(...),
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    user_agent: str = Depends(get_user_agent),
    current_user: CurrentUser = Depends(get_current_user),
) -> Dict[str, Any]:
    """Update account details."""
    try:
        # Check access - only account owners or platform admins can update
        if current_user.account_id != account_id and "platform_admin" not in current_user.roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied"
            )
        
        # Validate request
        is_valid, validated_data, error_msg = AccountValidator.validate_update(request_body)
        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Validation error: {error_msg}"
            )
        
        # Update account
        updated_account = await service.update_account(account_id, validated_data)
        
        # Audit log account update
        audit_logger.log(
            action=AuditAction.ACCOUNT_UPDATE,
            user_id=current_user.id,
            account_id=current_user.account_id,
            entity_type="account",
            entity_id=account_id,
            ip_address=client_ip,
            user_agent=user_agent,
            request_id=request_id,
            details={
                "updated_fields": list(validated_data.keys()),
                "updated_by_role": "platform_admin" if "platform_admin" in current_user.roles else "account_admin"
            }
        )
        
        return AccountMapper.to_response_dict(updated_account)
        
    except ResourceNotFoundException:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Account {account_id} not found"
        )
    except ValidationException as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to update account: {str(e)}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.delete("/{account_id}")
@limiter.limit("10 per minute")  # Strict limit for deletion
async def delete_account(
    request: Request,
    account_id: UUID,
    reason: str = Query("Deleted by admin", description="Reason for deletion"),
    cascade_workspaces: bool = Query(True, description="Also delete workspaces"),
    cascade_memberships: bool = Query(True, description="Also deactivate memberships"),
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    user_agent: str = Depends(get_user_agent),
    current_user: CurrentUser = Depends(get_current_user),
) -> Dict[str, Any]:
    """
    Soft delete account with optional cascade.
    
    This performs a proper soft delete that:
    - Sets deleted_at timestamp
    - Records who deleted it
    - Optionally cascades to workspaces
    - Creates full audit trail
    """
    try:
        # Only platform admins can delete accounts
        if "platform_admin" not in current_user.roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Platform admin role required"
            )
        
        # Perform soft delete through service
        deleted_account = await service.soft_delete_account(
            account_id=account_id,
            user_id=current_user.id,
            reason=reason,
            cascade_workspaces=cascade_workspaces,
            cascade_memberships=cascade_memberships
        )
        
        # Audit log account deletion (critical operation)
        audit_logger.log(
            action=AuditAction.ACCOUNT_DELETE,
            user_id=current_user.id,
            account_id=current_user.account_id,
            entity_type="account",
            entity_id=account_id,
            ip_address=client_ip,
            user_agent=user_agent,
            request_id=request_id,
            details={
                "reason": reason,
                "cascade_workspaces": cascade_workspaces,
                "cascade_memberships": cascade_memberships,
                "deleted_by": current_user.email
            }
        )
        
        if deleted_account:
            return {
                "success": True,
                "message": f"Account {account_id} has been soft deleted",
                "deleted_at": deleted_account.deleted_at.isoformat() if deleted_account.deleted_at else None,
                "deleted_by": str(deleted_account.deleted_by) if deleted_account.deleted_by else None,
                "reason": deleted_account.delete_reason
            }
        else:
            raise ResourceNotFoundException(f"Account {account_id} not found")
            
    except ResourceNotFoundException:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Account {account_id} not found"
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to soft delete account: {str(e)}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("/{account_id}/restore")
@limiter.limit("10 per minute")  # Strict limit for restoration
async def restore_account(
    request: Request,
    account_id: UUID,
    reason: str = Query("Restored by admin", description="Reason for restoration"),
    restore_workspaces: bool = Query(True, description="Also restore workspaces"),
    restore_memberships: bool = Query(True, description="Also restore memberships"),
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    user_agent: str = Depends(get_user_agent),
    current_user: CurrentUser = Depends(get_current_user),
) -> Dict[str, Any]:
    """
    Restore a soft-deleted account.
    
    This restores a soft-deleted account by:
    - Clearing deleted_at timestamp
    - Optionally restoring workspaces
    - Reactivating memberships
    - Creating audit trail
    """
    try:
        # Only platform admins can restore accounts
        if "platform_admin" not in current_user.roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Platform admin role required"
            )
        
        # Restore account through service
        restored_account = await service.restore_account(
            account_id=account_id,
            user_id=current_user.id,
            reason=reason,
            restore_workspaces=restore_workspaces,
            restore_memberships=restore_memberships
        )
        
        # Audit log account restoration (critical operation)
        audit_logger.log(
            action=AuditAction.ACCOUNT_UPDATE,
            user_id=current_user.id,
            account_id=current_user.account_id,
            entity_type="account",
            entity_id=account_id,
            ip_address=client_ip,
            user_agent=user_agent,
            request_id=request_id,
            details={
                "operation": "restore",
                "reason": reason,
                "restore_workspaces": restore_workspaces,
                "restore_memberships": restore_memberships,
                "restored_by": current_user.email
            }
        )
        
        if restored_account:
            return {
                "success": True,
                "message": f"Account {account_id} has been restored",
                "account": AccountMapper.to_response_dict(restored_account)
            }
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Account {account_id} is not deleted or does not exist"
            )
            
    except ResourceNotFoundException:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Account {account_id} not found"
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to restore account: {str(e)}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.get("")
@limiter.limit("60 per minute")  # List operations
async def list_accounts(
    request: Request,
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    search: Optional[str] = Query(None, description="Search in name, slug, email"),
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by status"),
    account_type: Optional[str] = Query(None, alias="type", description="Filter by type"),
    current_user: CurrentUser = Depends(get_current_user),
    response: Response = None,
) -> Dict[str, Any]:
    """List accounts with pagination and search."""
    try:
        # Only platform admins can list all accounts
        if "platform_admin" not in current_user.roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Platform admin role required"
            )
        
        items, total, pages = await service.search_accounts(
            search=search,
            status=status_filter,
            type=account_type,
            page=page,
            page_size=page_size,
            order_by="created_at",
            order_desc=True,
        )
        
        # Add cache headers for list operations
        if response:
            add_cache_headers(
                response,
                cache_control=CacheControl.private(60),  # Cache for 1 minute
                etag=None  # Dynamic lists don't cache well
            )
        
        return {
            "items": [AccountMapper.to_response_dict(account) for account in items],
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": pages,
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to list accounts: {str(e)}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))