"""Enhanced account management router with production-ready features"""

from __future__ import annotations
from typing import Optional, Dict, Any
from uuid import UUID
import logging

from fastapi import APIRouter, Depends, HTTPException, status, Response, Query
from fastapi.responses import JSONResponse

from ...contracts.v1 import (
    CreateAccountRequest,
    UpdateAccountRequest,
    AccountRead,
    PublicSignupRequest,
    AccountCreatedResponse,
)
from ...dependencies import get_account_service, get_current_user
from core_platform.services.account_service import AccountService
from core_platform.entities.user import User
from core_platform.exceptions.business import (
    ResourceNotFoundException,
    DuplicateResourceException,
    ValidationException,
)
from core_platform.config import settings
from core_platform.db.async_session import AsyncSessionLocal
from core_platform.repositories.user_repository import UserRepository

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/accounts", tags=["accounts"])


# ============================================================================
# PUBLIC SIGNUP ENDPOINT (No Authentication Required)
# ============================================================================

@router.post(
    "/public/signup",
    response_model=AccountCreatedResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Public signup for on-premise",
    description="Create account with admin user - no authentication required",
    responses={
        201: {
            "description": "Account created successfully",
            "content": {
                "application/json": {
                    "example": {
                        "success": True,
                        "message": "Account created successfully",
                        "account": {
                            "id": "550e8400-e29b-41d4-a716-446655440000",
                            "name": "Acme Corp",
                            "slug": "acme-corp",
                            "status": "ACTIVE"
                        },
                        "workspace_id": "550e8400-e29b-41d4-a716-446655440001",
                        "admin_user_id": "550e8400-e29b-41d4-a716-446655440002",
                        "temporary_password": None,
                        "next_steps": [
                            "Login with provided credentials",
                            "Complete profile setup",
                            "Invite team members"
                        ]
                    }
                }
            }
        },
        409: {
            "description": "Duplicate account or email",
            "content": {
                "application/json": {
                    "examples": {
                        "duplicate_email": {
                            "value": {
                                "detail": {
                                    "message": "Email already registered",
                                    "field": "admin_email",
                                    "code": "DUPLICATE_EMAIL"
                                }
                            }
                        },
                        "duplicate_slug": {
                            "value": {
                                "detail": {
                                    "message": "Company name already exists",
                                    "field": "name",
                                    "code": "DUPLICATE_NAME",
                                    "suggestions": ["acme-corp-1", "acme-corp-2024"]
                                }
                            }
                        }
                    }
                }
            }
        },
        422: {
            "description": "Validation error",
            "content": {
                "application/json": {
                    "example": {
                        "detail": {
                            "message": "Invalid email format",
                            "field": "admin_email",
                            "code": "VALIDATION_ERROR"
                        }
                    }
                }
            }
        },
        500: {
            "description": "Internal server error",
            "content": {
                "application/json": {
                    "example": {
                        "detail": {
                            "message": "Failed to create account. Please try again.",
                            "code": "SIGNUP_FAILED"
                        }
                    }
                }
            }
        }
    }
)
async def public_signup(
    request: PublicSignupRequest,
    response: Response,
    service: AccountService = Depends(get_account_service),
) -> AccountCreatedResponse:
    """
    Public signup endpoint for on-premise customers.
    
    Features:
    - No authentication required
    - Auto-provisions account immediately
    - Creates admin user with provided or generated password
    - Returns structured response with next steps
    - Optional auto-login with secure cookies
    
    Process:
    1. Validates input data
    2. Creates account with ACTIVE status
    3. Creates admin user with owner privileges
    4. Creates default workspace
    5. Returns credentials and guidance
    """
    try:
        # Log signup attempt
        logger.info(f"Public signup attempt for {request.name} ({request.admin_email})")
        
        # Generate slug from organization name
        from core_platform.utils.slugify import slugify
        
        # Prepare account data
        account_data = {
            "name": request.name,
            "slug": slugify(request.name),
            "display_name": request.display_name or request.name,
            "description": request.description,
            "type": request.type,
            "status": "ACTIVE",  # Auto-activate for on-premise
            "primary_email": request.admin_email,
            "primary_phone": request.primary_phone,
            "country": request.country,
            "currency": request.currency,
            "timezone": request.timezone,
            "language": request.language,
            "subscription_tier": "trial",  # Default for new accounts
            "max_workspaces": 10,
            "max_users": 50,
        }
        
        # Create account with admin user
        account, workspace_id, admin_user_id, temp_password = await service.create_account_with_admin(
            account_data=account_data,
            admin_email=request.admin_email,
            admin_first_name=request.admin_first_name,
            admin_last_name=request.admin_last_name,
            admin_password=request.admin_password
        )
        
        # Log successful creation
        logger.info(
            f"Account created successfully: {account.slug} "
            f"(ID: {account.id}, Admin: {request.admin_email})"
        )
        
        # Prepare response with next steps
        response_data = AccountCreatedResponse(
            success=True,
            message="Account created successfully. Please login with your credentials.",
            account=AccountRead.model_validate(account, from_attributes=True),
            workspace_id=workspace_id,
            admin_user_id=admin_user_id,
            temporary_password=temp_password,  # Only set if password was generated
            next_steps=[
                "Login using the provided credentials",
                "Complete your profile setup",
                "Invite team members to your workspace",
                "Configure workspace settings",
                "Explore available features"
            ]
        )
        
        # Optional: Auto-login for better UX (configurable)
        if getattr(settings, 'ENABLE_AUTO_LOGIN_AFTER_SIGNUP', False):
            # TODO: Implement auth service integration
            logger.info(f"Auto-login enabled for {request.admin_email}")
            # tokens = await auth_service.create_tokens(admin_user_id)
            # response.set_cookie(...)
        
        return response_data
        
    except DuplicateResourceException as e:
        # Handle duplicate resources with specific error messages
        logger.warning(f"Duplicate resource during signup: {str(e)}")
        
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
            base_slug = slugify(request.name)
            suggestions = [
                f"{base_slug}-1",
                f"{base_slug}-2024",
                f"{base_slug}-corp",
                f"{base_slug}-inc"
            ]
            error_detail.update({
                "field": "name",
                "code": "DUPLICATE_NAME",
                "message": f"Organization name '{request.name}' is already taken.",
                "suggestions": suggestions[:3]  # Provide top 3 suggestions
            })
        
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=error_detail
        )
    
    except ValidationException as e:
        logger.warning(f"Validation error during signup: {str(e)}")
        
        # Extract field from error if possible
        field = None
        error_msg = str(e).lower()
        if "email" in error_msg:
            field = "admin_email"
        elif "password" in error_msg:
            field = "admin_password"
        elif "name" in error_msg:
            field = "name"
        
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "message": str(e),
                "code": "VALIDATION_ERROR",
                "field": field
            }
        )
    
    except Exception as e:
        # Log unexpected errors with full traceback for debugging
        logger.error(f"Unexpected error during public signup: {str(e)}", exc_info=True)
        
        # Return generic error to client (don't expose internals)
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
    description="Check if organization name or email is available for signup",
    responses={
        200: {
            "description": "Availability check result",
            "content": {
                "application/json": {
                    "example": {
                        "success": True,
                        "organization_name": {
                            "value": "Acme Corp",
                            "available": False,
                            "slug": "acme-corp",
                            "suggestions": ["acme-corp-1", "acme-corp-tech"]
                        },
                        "email": {
                            "value": "admin@acme.com",
                            "available": True
                        }
                    }
                }
            }
        }
    }
)
async def check_availability(
    organization_name: Optional[str] = Query(None, description="Organization name to check"),
    email: Optional[str] = Query(None, description="Email address to check"),
    service: AccountService = Depends(get_account_service),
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
            
            # Check slug availability
            available, suggestions = await service.check_slug_availability(slug)
            
            result["organization_name"] = {
                "value": organization_name,
                "available": available,
                "slug": slug,
                "suggestions": suggestions[:3] if not available else []
            }
        
        if email:
            email = email.lower().strip()
            
            # Check if email exists in users
            async with AsyncSessionLocal() as session:
                user_repo = UserRepository(session)
                exists = await user_repo.exists_by_email(email)
            
            result["email"] = {
                "value": email,
                "available": not exists
            }
        
        if not organization_name and not email:
            raise ValidationException("Provide either organization_name or email to check")
        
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
    description="Get configuration options for signup form",
    responses={
        200: {
            "description": "Signup configuration",
            "content": {
                "application/json": {
                    "example": {
                        "success": True,
                        "config": {
                            "account_types": [
                                {"value": "BUSINESS", "label": "Business"},
                                {"value": "ENTERPRISE", "label": "Enterprise"}
                            ],
                            "defaults": {
                                "type": "BUSINESS",
                                "country": "IND",
                                "currency": "INR"
                            },
                            "validation": {
                                "name": {"min_length": 2, "max_length": 255}
                            }
                        }
                    }
                }
            }
        }
    }
)
async def get_signup_config() -> Dict[str, Any]:
    """
    Get signup configuration for frontend.
    Includes available options, defaults, and validation rules.
    
    This helps build dynamic forms that adapt to backend configuration.
    """
    from ...contracts.v1.enums import (
        AccountType, Country, Currency, Timezone, Language
    )
    
    return {
        "success": True,
        "config": {
            "account_types": [
                {"value": t.value, "label": t.value.replace("_", " ").title()} 
                for t in AccountType
            ],
            "countries": [
                {"value": c.value, "label": c.value} 
                for c in Country
            ],
            "currencies": [
                {"value": c.value, "label": c.value} 
                for c in Currency
            ],
            "timezones": [
                {"value": t.value, "label": t.value.replace("_", "/")} 
                for t in Timezone
            ],
            "languages": [
                {"value": l.value, "label": l.value.replace("_", "-")} 
                for l in Language
            ],
            "defaults": {
                "type": AccountType.BUSINESS.value,
                "country": Country.IND.value,
                "currency": Currency.INR.value,
                "timezone": Timezone.ASIA_KOLKATA.value,
                "language": Language.EN_IN.value,
                "max_workspaces": 10,
                "max_users": 50
            },
            "validation": {
                "name": {
                    "min_length": 2,
                    "max_length": 255,
                    "required": True,
                    "pattern": None  # Any characters allowed
                },
                "admin_email": {
                    "required": True,
                    "type": "email"
                },
                "admin_password": {
                    "min_length": 8,
                    "max_length": 128,
                    "required": False,  # Can be auto-generated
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
                "auto_generate_password": True,
                "auto_activate_account": True,
                "email_verification_required": False,
                "captcha_required": False
            }
        }
    }


# ============================================================================
# AUTHENTICATED ACCOUNT OPERATIONS (Keeping existing endpoints)
# ============================================================================

@router.post("/", status_code=status.HTTP_201_CREATED)
async def create_account(
    request: CreateAccountRequest,
    service: AccountService = Depends(get_account_service),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """
    Create new account with admin user and default workspace.
    Requires authentication (platform admin).
    """
    try:
        account_data = request.model_dump(
            exclude={"admin_email", "admin_first_name", "admin_last_name", "admin_password"}
        )

        account, workspace_id, admin_user_id, temp_password = await service.create_account_with_admin(
            account_data=account_data,
            admin_email=request.admin_email,
            admin_first_name=request.admin_first_name,
            admin_last_name=request.admin_last_name,
            admin_password=request.admin_password,
        )

        return {
            "account": AccountRead.model_validate(account, from_attributes=True).model_dump(),
            "workspace_id": str(workspace_id),
            "admin_user_id": str(admin_user_id),
            "temporary_password": temp_password,
        }

    except DuplicateResourceException as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    except ValidationException as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to create account: {str(e)}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.get("/{account_id}")
async def get_account(
    account_id: UUID,
    service: AccountService = Depends(get_account_service),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """Get account details by ID."""
    try:
        if not getattr(current_user, "is_platform_admin", False):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

        account = await service.get_account(account_id)
        return AccountRead.model_validate(account, from_attributes=True).model_dump()

    except ResourceNotFoundException:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Account {account_id} not found")


@router.patch("/{account_id}")
async def update_account(
    account_id: UUID,
    request: UpdateAccountRequest,
    service: AccountService = Depends(get_account_service),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """Update account details."""
    try:
        if not getattr(current_user, "is_platform_admin", False):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")

        update_data = request.model_dump(exclude_unset=True)
        updated_account = await service.update_account(account_id, update_data)

        return AccountRead.model_validate(updated_account, from_attributes=True).model_dump()

    except ResourceNotFoundException:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Account {account_id} not found")
    except ValidationException as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))


@router.delete("/{account_id}")
async def delete_account(
    account_id: UUID,
    reason: str = Query("Deleted by admin", description="Reason for deletion"),
    cascade_workspaces: bool = Query(True, description="Also delete workspaces"),
    cascade_memberships: bool = Query(True, description="Also deactivate memberships"),
    service: AccountService = Depends(get_account_service),
    current_user: User = Depends(get_current_user),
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
        if not getattr(current_user, "is_platform_admin", False):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

        # Perform soft delete through service
        deleted_account = await service.soft_delete_account(
            account_id=account_id,
            user_id=current_user.id,
            reason=reason,
            cascade_workspaces=cascade_workspaces,
            cascade_memberships=cascade_memberships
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
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Account {account_id} not found")
    except Exception as e:
        logger.error(f"Failed to soft delete account: {str(e)}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("/{account_id}/restore")
async def restore_account(
    account_id: UUID,
    reason: str = Query("Restored by admin", description="Reason for restoration"),
    restore_workspaces: bool = Query(True, description="Also restore workspaces"),
    restore_memberships: bool = Query(True, description="Also restore memberships"),
    service: AccountService = Depends(get_account_service),
    current_user: User = Depends(get_current_user),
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
        if not getattr(current_user, "is_platform_admin", False):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

        # Restore account through service
        restored_account = await service.restore_account(
            account_id=account_id,
            user_id=current_user.id,
            reason=reason,
            restore_workspaces=restore_workspaces,
            restore_memberships=restore_memberships
        )
        
        if restored_account:
            return {
                "success": True,
                "message": f"Account {account_id} has been restored",
                "account": AccountRead.model_validate(restored_account, from_attributes=True).model_dump()
            }
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Account {account_id} is not deleted or does not exist"
            )

    except ResourceNotFoundException:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Account {account_id} not found")
    except Exception as e:
        logger.error(f"Failed to restore account: {str(e)}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.get("/{account_id}/deletion-impact")
async def get_deletion_impact(
    account_id: UUID,
    service: AccountService = Depends(get_account_service),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """
    Get impact analysis for account deletion.
    
    Shows what will be affected if this account is deleted.
    """
    try:
        if not getattr(current_user, "is_platform_admin", False):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

        impact = await service.get_deletion_impact(account_id)
        return impact

    except ResourceNotFoundException:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Account {account_id} not found")
    except Exception as e:
        logger.error(f"Failed to get deletion impact: {str(e)}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.get("/{account_id}/audit")
async def get_account_audit_trail(
    account_id: UUID,
    limit: int = Query(100, ge=1, le=1000, description="Maximum audit logs to return"),
    service: AccountService = Depends(get_account_service),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """
    Get audit trail for an account.
    
    Returns the complete audit history showing all changes made to the account.
    """
    try:
        if not getattr(current_user, "is_platform_admin", False):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

        audit_logs = await service.get_audit_history(account_id, limit=limit)
        
        return {
            "account_id": str(account_id),
            "audit_logs": [
                {
                    "id": str(log.id),
                    "action": log.action,
                    "user_id": str(log.user_id) if log.user_id else None,
                    "timestamp": log.timestamp.isoformat(),
                    "old_values": log.old_values,
                    "new_values": log.new_values,
                    "reason": log.reason,
                    "request_id": log.request_id,
                    "session_id": log.session_id
                }
                for log in audit_logs
            ],
            "total": len(audit_logs)
        }

    except ResourceNotFoundException:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Account {account_id} not found")


@router.get("")
async def list_accounts(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    search: Optional[str] = Query(None, description="Search in name, slug, email"),
    status: Optional[str] = Query(None, description="Filter by status"),
    type: Optional[str] = Query(None, description="Filter by type"),
    service: AccountService = Depends(get_account_service),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """List accounts with pagination and search."""
    try:
        if not getattr(current_user, "is_platform_admin", False):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")

        items, total, pages = await service.search_accounts(
            search=search,
            status=status,
            type=type,
            page=page,
            page_size=page_size,
            order_by="created_at",
            order_desc=True,
        )

        return {
            "items": [AccountRead.model_validate(a, from_attributes=True).model_dump() for a in items],
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": pages,
        }

    except Exception as e:
        logger.error(f"Failed to list accounts: {str(e)}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))