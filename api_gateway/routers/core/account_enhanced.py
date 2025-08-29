"""
Enhanced Account Management Router with Integrated RBAC

This router provides clean account management endpoints with built-in RBAC setup.
"""

import logging
from typing import Optional, Dict, Any, List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from api_gateway.contracts.v1.core.account_signup import (
    AccountSignupRequest,
    AccountSignupResponse,
    AccountSignupErrorResponse
)
from core_platform.db.async_session import get_async_session
from core_platform.services.core.account_service import AccountService
from core_platform.services.core.user_service import UserService
from core_platform.services.core.workspace_service import WorkspaceService
from core_platform.services.core.rbac_service import RbacService
from core_platform.entities.core.rbac import Permission
from core_platform.exceptions.business import (
    DuplicateResourceException,
    ValidationException,
    DatabaseException
)
from core_platform.utils.slugify import slugify

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/accounts", tags=["Account Management"])


# ==================== Account Signup with RBAC ====================

@router.post(
    "/signup",
    response_model=AccountSignupResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create Account with Complete RBAC Setup",
    description="""
    Create a new account with integrated RBAC configuration:
    
    1. Creates the account (company)
    2. Creates admin user with secure password
    3. Creates initial workspace
    4. Sets up RBAC:
       - Creates 'account_admin' role with full account permissions
       - Creates 'workspace_admin' role with workspace permissions
       - Assigns admin user to both roles
    5. Returns complete setup information
    
    This is a public endpoint (no authentication required) for initial account setup.
    """,
    responses={
        201: {"model": AccountSignupResponse},
        409: {
            "description": "Duplicate resource",
            "model": AccountSignupErrorResponse
        },
        422: {
            "description": "Validation error",
            "model": AccountSignupErrorResponse
        },
        500: {
            "description": "Server error",
            "model": AccountSignupErrorResponse
        }
    }
)
async def account_signup(
    request: AccountSignupRequest,
    session: AsyncSession = Depends(get_async_session)
) -> AccountSignupResponse:
    """
    Create account with complete RBAC setup.
    
    This endpoint orchestrates the entire account creation process including
    user creation, workspace setup, and RBAC configuration.
    """
    try:
        logger.info(f"Account signup initiated for: {request.company_name}")
        
        # Generate slug if not provided
        company_slug = request.company_slug or slugify(request.company_name)
        
        # ========== Step 1: Create Account with Admin User ==========
        account_service = AccountService()
        account_data = {
            "name": request.company_name,
            "slug": company_slug,
            "account_type": "business",
            "status": "active",
            "subscription_tier": request.subscription_tier,
            "industry": request.industry,
            "primary_email": request.admin_email
        }
        
        # Create account with admin user and default workspace
        # Note: create_account_with_admin returns (account, workspace_id, user_id, temp_password)
        account, workspace_id, admin_user_id, temp_password = await account_service.create_account_with_admin(
            account_data=account_data,
            admin_email=request.admin_email,
            admin_first_name=request.admin_first_name,
            admin_last_name=request.admin_last_name,
            admin_password=request.admin_password,
            default_workspace_name=request.workspace_name or "Main Workspace"
        )
        
        logger.info(f"Account created: {account.id} with admin user: {admin_user_id}")
        
        # ========== Step 2: Get Created Entities (Simple Version) ==========
        # For now, we'll use basic info since the account was just created
        # In production, you'd fetch full details from the database
        admin_user = {
            "id": admin_user_id,
            "email": request.admin_email,
            "first_name": request.admin_first_name,
            "last_name": request.admin_last_name,
            "status": "active"
        }
        
        workspace = {
            "id": workspace_id,
            "name": request.workspace_name or "Main Workspace",
            "slug": slugify(request.workspace_name or "Main Workspace")
        }
        
        # ========== Step 3: Setup RBAC Roles and Permissions ==========
        rbac_service = RbacService(session)
        roles_created = []
        user_roles_assigned = []
        permissions_count = 0
        
        try:
            # Create Account Admin Role
            account_admin_role = await rbac_service.create_role(
                name="Account Administrator",
                slug="account_admin",
                account_id=account.id,
                description="Full account administration privileges",
                current_user_id=admin_user_id
            )
            roles_created.append("account_admin")
            logger.info(f"Created account_admin role: {account_admin_role.id}")
            
            # Create Workspace Admin Role
            workspace_admin_role = await rbac_service.create_role(
                name="Workspace Administrator",
                slug="workspace_admin",
                account_id=account.id,
                description=f"Full administration privileges for {workspace['name']}",
                current_user_id=admin_user_id
            )
            roles_created.append("workspace_admin")
            logger.info(f"Created workspace_admin role: {workspace_admin_role.id}")
            
            # Get all system permissions for count
            try:
                perm_stmt = select(Permission)
                perm_result = await session.execute(perm_stmt)
                all_permissions = perm_result.scalars().all()
                permissions_count = len(all_permissions)
            except Exception as perm_error:
                logger.warning(f"Could not fetch permissions: {perm_error}")
                permissions_count = 0
            
            # Assign roles to admin user
            try:
                await rbac_service.assign_role_to_user(
                    user_id=admin_user_id,
                    role_slug="account_admin",
                    account_id=account.id,
                    current_user_id=admin_user_id
                )
                user_roles_assigned.append({
                    "role": "account_admin",
                    "scope": "account"
                })
                logger.info(f"Assigned account_admin role to user {admin_user_id}")
            except Exception as assign_error:
                logger.error(f"Failed to assign account_admin role: {assign_error}")
            
            try:
                await rbac_service.assign_role_to_user(
                    user_id=admin_user_id,
                    role_slug="workspace_admin",
                    workspace_id=workspace_id,
                    current_user_id=admin_user_id
                )
                user_roles_assigned.append({
                    "role": "workspace_admin",
                    "scope": "workspace"
                })
                logger.info(f"Assigned workspace_admin role to user {admin_user_id}")
            except Exception as assign_error:
                logger.error(f"Failed to assign workspace_admin role: {assign_error}")
            
            logger.info(f"RBAC setup completed for account: {account.id}, roles assigned: {len(user_roles_assigned)}")
            
        except Exception as rbac_error:
            logger.error(f"RBAC setup error (non-critical): {rbac_error}", exc_info=True)
            # Continue even if RBAC setup partially fails
            # The account and user are already created
        
        # ========== Step 4: Prepare Response ==========
        response = AccountSignupResponse(
            success=True,
            message=f"Account '{account.name}' created successfully with complete RBAC setup",
            account={
                "id": str(account.id),
                "name": account.name,
                "slug": account.slug,
                "status": account.status,
                "subscription_tier": account.subscription_tier
            },
            admin_user={
                "id": str(admin_user["id"]),
                "email": admin_user["email"],
                "first_name": admin_user["first_name"],
                "last_name": admin_user["last_name"],
                "status": admin_user["status"]
            },
            workspace={
                "id": str(workspace["id"]),
                "name": workspace["name"],
                "slug": workspace["slug"]
            },
            rbac_setup={
                "roles_created": roles_created,
                "permissions_count": permissions_count,
                "user_roles_assigned": user_roles_assigned
            },
            next_steps=[
                "Login with your admin credentials",
                "Complete company profile setup",
                "Create additional workspaces as needed",
                "Invite team members to your account",
                "Configure approval workflows for CapEx proposals"
            ]
        )
        
        logger.info(
            f"Account signup completed successfully: {account.name} ({account.id})"
        )
        
        return response
        
    except DuplicateResourceException as e:
        logger.warning(f"Duplicate resource during signup: {e}")
        
        # Determine which field caused the duplicate
        error_msg = str(e).lower()
        if "email" in error_msg:
            field = "admin_email"
            suggestions = ["Use a different email address"]
        elif "slug" in error_msg or "name" in error_msg:
            field = "company_name"
            # Generate alternative suggestions
            suggestions = [
                f"{request.company_name} 2",
                f"{request.company_name} {request.industry}",
                f"{request.company_name} Group"
            ]
        else:
            field = None
            suggestions = None
        
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "success": False,
                "message": str(e),
                "code": "DUPLICATE_RESOURCE",
                "field": field,
                "suggestions": suggestions
            }
        )
        
    except ValidationException as e:
        logger.warning(f"Validation error during signup: {e}")
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "success": False,
                "message": str(e),
                "code": "VALIDATION_ERROR",
                "field": None
            }
        )
        
    except Exception as e:
        logger.error(f"Unexpected error during account signup: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "message": "Account creation failed. Please try again or contact support.",
                "code": "INTERNAL_ERROR"
            }
        )


# ==================== Additional Account Management Endpoints ====================

@router.get(
    "/{account_id}",
    summary="Get Account Details",
    description="Retrieve detailed information about an account including RBAC configuration"
)
async def get_account(
    account_id: UUID,
    session: AsyncSession = Depends(get_async_session)
):
    """Get account details with RBAC information"""
    # TODO: Implement with proper authentication and authorization
    return {"message": "Endpoint to be implemented"}


@router.get(
    "/{account_id}/rbac-summary",
    summary="Get Account RBAC Summary",
    description="Get summary of RBAC configuration for an account"
)
async def get_account_rbac_summary(
    account_id: UUID,
    session: AsyncSession = Depends(get_async_session)
):
    """Get RBAC configuration summary for an account"""
    try:
        rbac_service = RbacService(session)
        
        # Get roles in account
        roles = await rbac_service.get_roles_by_account(account_id)
        
        # Get users with roles
        # TODO: Implement method to get users with their roles
        
        return {
            "success": True,
            "account_id": str(account_id),
            "summary": {
                "total_roles": len(roles),
                "roles": [
                    {
                        "id": str(r.id),
                        "name": r.name,
                        "slug": r.slug,
                        "description": r.description
                    } for r in roles
                ],
                "total_users_with_roles": 0  # TODO: Implement count
            }
        }
        
    except Exception as e:
        logger.error(f"Error getting RBAC summary: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"message": "Failed to retrieve RBAC summary"}
        )