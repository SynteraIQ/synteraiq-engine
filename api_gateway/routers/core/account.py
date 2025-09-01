"""
Account Router - Core CRUD Operations

Simplified account management with essential operations:
- Public signup for initial account creation
- Basic CRUD operations (get, update, list)
- Account deletion (admin only)
"""

from typing import Dict, Any, Optional
from uuid import UUID
from fastapi import APIRouter, Query, Body, Request, Depends

from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.dependencies.auth import CurrentUser, get_current_user
from core_platform.db.async_session import get_async_session
from api_gateway.mappers.core.account import AccountMapper
from api_gateway.middleware.authorization import PermissionChecker

from core_platform.services.core.account_service import AccountService

router = APIRouter(prefix="/accounts", tags=["accounts"])


# ============================================================================
# PUBLIC SIGNUP ENDPOINT (No Authentication Required)
# ============================================================================
@router.post(
    "/public/signup",
    summary="Public signup for on-premise",
    description="Create account with admin user - no authentication required"
)
async def public_signup(
    request: Request,
    request_data: Dict[str, Any] = Body(...),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """Create account with admin user - no authentication required."""
    
    # Validate required fields first
    if not request_data.get('company_name'):
        return {"success": False, "error": "Company name is required"}
    if not request_data.get('admin_email'):
        return {"success": False, "error": "Admin email is required"}
    if not request_data.get('admin_first_name'):
        return {"success": False, "error": "Admin first name is required"}
    if not request_data.get('admin_last_name'):
        return {"success": False, "error": "Admin last name is required"}
    
    try:
        service = AccountService(session)
        
        # Test the actual account creation method call
        account_data = {
            "name": request_data['company_name'],
            "display_name": request_data.get('display_name', request_data['company_name']),
            "description": request_data.get('description'),
            "type": request_data.get('account_type', 'business'),
            "subscription_tier": request_data.get('subscription_tier', 'trial'),
            "slug": request_data.get('company_slug')
        }
        
        # Call the actual service method
        account, workspace_id, user_id, temp_password = await service.create_account_with_admin(
            account_data=account_data,
            admin_email=request_data['admin_email'],
            admin_first_name=request_data['admin_first_name'],
            admin_last_name=request_data['admin_last_name'],
            admin_password=request_data.get('admin_password'),
            default_workspace_name=request_data.get('workspace_name', 'Default')
        )
        
        # Success response
        return {
            "success": True,
            "message": "Account created successfully!",
            "data": {
                "account": {
                    "id": str(account.id),
                    "name": account.name,
                    "slug": account.slug,
                    "status": account.status
                },
                "workspace_id": str(workspace_id),
                "admin_user_id": str(user_id),
                "temp_password": temp_password if temp_password else None
            }
        }
        
    except Exception as e:
        return {
            "success": False,
            "error": f"Account creation failed: {str(e)}"
        }


# ============================================================================
# Get Current Account
# ============================================================================
@router.get("/current")
async def get_current_account(
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get current account information."""
    
    handler = ServiceHandler(session, current_user)
    service = AccountService(session)
    
    try:
        account = await service.get_account(current_user.account_id)
        
        account_data = {
            "id": str(account.id),
            "name": account.name,
            "display_name": account.display_name,
            "slug": account.slug,
            "description": account.description,
            "type": account.type,
            "status": account.status,
            "subscription_tier": account.subscription_tier,
            "created_at": account.created_at.isoformat() if account.created_at else None,
            "updated_at": account.updated_at.isoformat() if account.updated_at else None
        }
        
        return handler.success_response(
            data=account_data,
            message="Account retrieved successfully"
        )
        
    except Exception as e:
        handler.error_response(
            f"Failed to retrieve account: {str(e)}",
            "ACCOUNT_ERROR",
            404 if "not found" in str(e).lower() else 500
        )


# ============================================================================
# Update Current Account
# ============================================================================
@router.patch("/current")
async def update_current_account(
    request_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("account.update")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Update current account information."""
    
    handler = ServiceHandler(session, current_user)
    service = AccountService(session)
    
    # Filter allowed update fields
    allowed_fields = ['name', 'display_name', 'description', 'settings', 'ui_labels']
    update_data = {k: v for k, v in request_data.items() if k in allowed_fields}
    
    if not update_data:
        handler.validation_error("No valid fields to update", ["No updateable fields provided"])
    
    try:
        updated_account = await service.update_account(
            account_id=current_user.account_id,
            update_data=update_data
        )
        
        account_data = {
            "id": str(updated_account.id),
            "name": updated_account.name,
            "display_name": updated_account.display_name,
            "slug": updated_account.slug,
            "description": updated_account.description,
            "type": updated_account.type,
            "status": updated_account.status,
            "subscription_tier": updated_account.subscription_tier,
            "updated_at": updated_account.updated_at.isoformat() if updated_account.updated_at else None
        }
        
        return handler.success_response(
            data=account_data,
            message="Account updated successfully"
        )
        
    except Exception as e:
        handler.error_response(
            f"Failed to update account: {str(e)}",
            "UPDATE_ERROR",
            500
        )


# ============================================================================
# List Accounts (Super Admin Only)
# ============================================================================
@router.get("")
async def list_accounts(
    search: Optional[str] = Query(None, description="Search by name or slug"),
    status: Optional[str] = Query(None, description="Filter by status"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    _: bool = Depends(PermissionChecker("account.admin")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """List all accounts (super admin only)."""
    
    handler = ServiceHandler(session, current_user)
    
    # TODO: Implement list_accounts method in AccountService
    # For now, return placeholder response
    return handler.success_response(
        data={
            "items": [],
            "total": 0,
            "page": page,
            "page_size": page_size
        },
        message="Account listing not yet implemented"
    )


# ============================================================================
# Get Account Details (Super Admin Only)
# ============================================================================
@router.get("/{account_id}")
async def get_account(
    account_id: UUID,
    _: bool = Depends(PermissionChecker("account.admin")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get account details (super admin only)."""
    
    handler = ServiceHandler(session, current_user)
    service = AccountService(session)
    
    try:
        account = await service.get_account(account_id)
        
        account_data = {
            "id": str(account.id),
            "name": account.name,
            "display_name": account.display_name,
            "slug": account.slug,
            "description": account.description,
            "type": account.type,
            "status": account.status,
            "subscription_tier": account.subscription_tier,
            "max_workspaces": account.max_workspaces,
            "max_users": account.max_users,
            "created_at": account.created_at.isoformat() if account.created_at else None,
            "updated_at": account.updated_at.isoformat() if account.updated_at else None
        }
        
        return handler.success_response(
            data=account_data,
            message="Account details retrieved successfully"
        )
        
    except Exception as e:
        handler.error_response(
            f"Failed to retrieve account: {str(e)}",
            "ACCOUNT_ERROR",
            404 if "not found" in str(e).lower() else 500
        )


# ============================================================================
# Reset System (Development Only)
# ============================================================================
@router.post("/dev/reset")
async def reset_system(
    confirmation: Dict[str, Any] = Body(...),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """Reset database to clean state - DEVELOPMENT ONLY."""
    
    # Check if development mode
    import os
    if os.getenv("ENVIRONMENT", "production").lower() not in ["development", "dev", "local"]:
        from fastapi import HTTPException
        raise HTTPException(
            status_code=403,
            detail="Reset endpoint only available in development environment"
        )
    
    # Create temporary handler for reset endpoint
    from api_gateway.dependencies.auth import CurrentUser
    temp_user = CurrentUser(id=None, account_id=None, workspace_id=None)
    handler = ServiceHandler(session, temp_user)
    service = AccountService(session)
    
    # Validate confirmation
    if not confirmation.get('confirm_reset'):
        handler.validation_error("Reset confirmation required", ["confirm_reset: Must be true"])
    
    try:
        # Use service to reset system (follows architecture)
        reset_result = await service.reset_system()
        
        return handler.success_response(
            message="Database reset successfully",
            data=reset_result
        )
        
    except Exception as e:
        handler.error_response(
            f"Failed to reset database: {str(e)}",
            "RESET_ERROR",
            500
        )