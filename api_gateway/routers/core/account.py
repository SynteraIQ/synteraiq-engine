"""
Account Router - Migrated to UnifiedHandler

Account management with complete UnifiedHandler integration.
"""

from typing import Dict, Any, List, Optional
from uuid import UUID
from fastapi import APIRouter, Query, Body, Request, Depends

from api_gateway.dependencies.unified_handler import (
    UnifiedHandler,
    PaginationParams,
    OperationMode,
    IsolationLevel,
    get_handler,
    readonly_handler,
    transactional_handler,
    cached_handler,
    bulk_handler,
    get_pagination
)
from api_gateway.validators.core.account import AccountValidator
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
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Create account with admin user - no authentication required."""
    
    # Special handling for public endpoint - no authentication check
    # Rate limiting should be handled at middleware level
    
    # Validate input
    is_valid, validated_data, errors = handler.validate(
        data=request_data,
        validator=AccountValidator.validate_public_signup
    )
    
    if not is_valid:
        return handler.error("Validation failed", "VALIDATION_ERROR", 422)
    
    # Check if this is allowed (e.g., first account creation)
    account_count = await handler.execute(
        operation=handler.service(AccountService).get_account_count,
        operation_name="check_signup_allowed"
    )
    
    if account_count and account_count > 0:
        return handler.error(
            "Public signup is disabled. Please contact your administrator.",
            "SIGNUP_DISABLED",
            403
        )
    
    # Create account with admin user
    result = await handler.execute(
        operation=handler.service(AccountService).create_account_with_admin,
        operation_name="public_signup",
        with_transaction=True,
        client_ip=request.client.host,
        **validated_data
    )
    
    return handler.success(
        data=AccountMapper.to_signup_response_dict(result),
        message="Account created successfully"
    )


# ============================================================================
# Get Current Account
# ============================================================================
@router.get("/current")
async def get_current_account(
    handler: UnifiedHandler = Depends(cached_handler(300))  # 5 minutes cache
) -> Dict[str, Any]:
    """Get current account information."""
    
    result = await handler.execute(
        operation=handler.service(AccountService).get_account_details,
        operation_name="get_current_account",
        with_cache=True,
        account_id=handler.current_user.account_id
    )
    
    return AccountMapper.to_account_detail_dict(result)


# ============================================================================
# Update Current Account
# ============================================================================
@router.patch("/current")
async def update_current_account(
    request_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("account.update")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Update current account information."""
    
    # Validate input
    is_valid, validated_data, errors = handler.validate(
        data=request_data,
        validator=AccountValidator.validate_update_account
    )
    
    if not is_valid:
        return handler.error("Validation failed", "VALIDATION_ERROR", 422)
    
    result = await handler.execute(
        operation=handler.service(AccountService).update_account,
        operation_name="update_account",
        with_transaction=True,
        account_id=handler.current_user.account_id,
        **validated_data
    )
    
    return handler.success(
        data=AccountMapper.to_account_detail_dict(result),
        message="Account updated successfully"
    )


# ============================================================================
# List Accounts (Super Admin Only)
# ============================================================================
@router.get("")
async def list_accounts(
    search: Optional[str] = Query(None, description="Search by name or slug"),
    status: Optional[str] = Query(None, description="Filter by status"),
    pagination: PaginationParams = Depends(get_pagination),
    _: bool = Depends(PermissionChecker("account.admin")),
    handler: UnifiedHandler = Depends(cached_handler(60))  # 1 minute cache
) -> Dict[str, Any]:
    """List all accounts (super admin only)."""
    
    filters = {}
    if search:
        filters["search"] = search
    if status:
        filters["status"] = status
    
    return await handler.paginate(
        operation=handler.service(AccountService).list_accounts,
        pagination=pagination,
        mapper=AccountMapper.to_account_list_item,
        **filters
    )


# ============================================================================
# Get Account Details (Super Admin Only)
# ============================================================================
@router.get("/{account_id}")
async def get_account(
    account_id: UUID,
    _: bool = Depends(PermissionChecker("account.admin")),
    handler: UnifiedHandler = Depends(cached_handler(300))
) -> Dict[str, Any]:
    """Get account details (super admin only)."""
    
    result = await handler.execute(
        operation=handler.service(AccountService).get_account_details,
        operation_name="get_account",
        with_cache=True,
        account_id=account_id
    )
    
    if not result:
        return handler.not_found("Account", account_id)
    
    return AccountMapper.to_account_detail_dict(result)


# ============================================================================
# Account Settings
# ============================================================================
@router.get("/current/settings")
async def get_account_settings(
    _: bool = Depends(PermissionChecker("account.settings.read")),
    handler: UnifiedHandler = Depends(cached_handler(300))
) -> Dict[str, Any]:
    """Get account settings."""
    
    result = await handler.execute(
        operation=handler.service(AccountService).get_account_settings,
        operation_name="get_account_settings",
        with_cache=True,
        account_id=handler.current_user.account_id
    )
    
    return AccountMapper.to_settings_dict(result)


# ============================================================================
# Update Account Settings
# ============================================================================
@router.patch("/current/settings")
async def update_account_settings(
    request_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("account.settings.update")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Update account settings."""
    
    # Validate input
    is_valid, validated_data, errors = handler.validate(
        data=request_data,
        validator=AccountValidator.validate_update_settings
    )
    
    if not is_valid:
        return handler.error("Validation failed", "VALIDATION_ERROR", 422)
    
    result = await handler.execute(
        operation=handler.service(AccountService).update_account_settings,
        operation_name="update_account_settings",
        with_transaction=True,
        account_id=handler.current_user.account_id,
        **validated_data
    )
    
    return handler.success(
        data=AccountMapper.to_settings_dict(result),
        message="Settings updated successfully"
    )


# ============================================================================
# Account Branding
# ============================================================================
@router.get("/current/branding")
async def get_account_branding(
    _: bool = Depends(PermissionChecker("account.branding.read")),
    handler: UnifiedHandler = Depends(cached_handler(3600))  # 1 hour cache
) -> Dict[str, Any]:
    """Get account branding configuration."""
    
    result = await handler.execute(
        operation=handler.service(AccountService).get_account_branding,
        operation_name="get_account_branding",
        with_cache=True,
        account_id=handler.current_user.account_id
    )
    
    return AccountMapper.to_branding_dict(result)


# ============================================================================
# Update Account Branding
# ============================================================================
@router.patch("/current/branding")
async def update_account_branding(
    request_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("account.branding.update")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Update account branding."""
    
    # Validate input
    is_valid, validated_data, errors = handler.validate(
        data=request_data,
        validator=AccountValidator.validate_update_branding
    )
    
    if not is_valid:
        return handler.error("Validation failed", "VALIDATION_ERROR", 422)
    
    result = await handler.execute(
        operation=handler.service(AccountService).update_account_branding,
        operation_name="update_account_branding",
        with_transaction=True,
        account_id=handler.current_user.account_id,
        **validated_data
    )
    
    return handler.success(
        data=AccountMapper.to_branding_dict(result),
        message="Branding updated successfully"
    )


# ============================================================================
# Account Subscription & Usage
# ============================================================================
@router.get("/current/subscription")
async def get_account_subscription(
    _: bool = Depends(PermissionChecker("account.subscription.read")),
    handler: UnifiedHandler = Depends(cached_handler(300))
) -> Dict[str, Any]:
    """Get account subscription information."""
    
    result = await handler.execute(
        operation=handler.service(AccountService).get_subscription_info,
        operation_name="get_subscription",
        with_cache=True,
        account_id=handler.current_user.account_id
    )
    
    return AccountMapper.to_subscription_dict(result)


# ============================================================================
# Account Usage Statistics
# ============================================================================
@router.get("/current/usage")
async def get_account_usage(
    days: int = Query(30, ge=1, le=365, description="Number of days"),
    _: bool = Depends(PermissionChecker("account.usage.read")),
    handler: UnifiedHandler = Depends(cached_handler(3600))  # 1 hour cache
) -> Dict[str, Any]:
    """Get account usage statistics."""
    
    result = await handler.execute(
        operation=handler.service(AccountService).get_usage_statistics,
        operation_name="get_account_usage",
        with_cache=True,
        account_id=handler.current_user.account_id,
        days=days
    )
    
    return handler.success(
        data=result,
        message="Usage statistics retrieved successfully"
    )


# ============================================================================
# Account Audit Log
# ============================================================================
@router.get("/current/audit")
async def get_account_audit_log(
    action: Optional[str] = Query(None, description="Filter by action"),
    user_id: Optional[UUID] = Query(None, description="Filter by user"),
    date_from: Optional[str] = Query(None, description="From date (YYYY-MM-DD)"),
    date_to: Optional[str] = Query(None, description="To date (YYYY-MM-DD)"),
    pagination: PaginationParams = Depends(get_pagination),
    _: bool = Depends(PermissionChecker("account.audit.read")),
    handler: UnifiedHandler = Depends(cached_handler(300))
) -> Dict[str, Any]:
    """Get account audit log."""
    
    filters = {}
    if action:
        filters["action"] = action
    if user_id:
        filters["user_id"] = user_id
    if date_from:
        filters["date_from"] = date_from
    if date_to:
        filters["date_to"] = date_to
    
    return await handler.paginate(
        operation=handler.service(AccountService).get_audit_log,
        pagination=pagination,
        mapper=AccountMapper.to_audit_item,
        account_id=handler.current_user.account_id,
        **filters
    )


# ============================================================================
# Delete Account (Super Admin Only)
# ============================================================================
@router.delete("/{account_id}")
async def delete_account(
    account_id: UUID,
    confirmation: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("account.admin")),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Delete account (super admin only)."""
    
    # Validate confirmation
    is_valid, validated_data, errors = handler.validate(
        data=confirmation,
        validator=AccountValidator.validate_delete_confirmation
    )
    
    if not is_valid:
        return handler.error("Confirmation required", "CONFIRMATION_REQUIRED", 422)
    
    result = await handler.execute(
        operation=handler.service(AccountService).delete_account,
        operation_name="delete_account",
        with_transaction=True,
        account_id=account_id,
        **validated_data
    )
    
    if not result:
        return handler.not_found("Account", account_id)
    
    return handler.success(
        message="Account deleted successfully"
    )