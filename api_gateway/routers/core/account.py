"""
Account Router - Migrated to ServiceHandler

Account management with clean ServiceHandler pattern.
"""

from typing import Dict, Any, List, Optional
from uuid import UUID
from fastapi import APIRouter, Query, Body, Request, Depends

from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.dependencies.auth import CurrentUser, get_current_user
from core_platform.db.async_session import get_async_session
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
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """Create account with admin user - no authentication required."""
    
    # Special handling for public endpoint - no authentication check
    # Create temporary handler without user context for public endpoint
    from api_gateway.dependencies.auth import CurrentUser
    temp_user = CurrentUser(id=None, account_id=None, workspace_id=None)
    handler = ServiceHandler(session, temp_user)
    
    # Validate required fields
    if not request_data.get('company_name'):
        handler.validation_error("Company name is required", ["company_name: This field is required"])
    if not request_data.get('admin_email'):
        handler.validation_error("Admin email is required", ["admin_email: This field is required"])
    
    # Check if this is allowed (e.g., first account creation)
    service = AccountService(session)
    account_count_result = await service.get_account_count()
    
    if not account_count_result.success:
        handler.error_response("Failed to check account count", "SERVICE_ERROR", 500)
    
    if account_count_result.data and account_count_result.data > 0:
        handler.error_response(
            "Public signup is disabled. Please contact your administrator.",
            "SIGNUP_DISABLED",
            403
        )
    
    # Execute with transaction
    async with session.begin():
        result = await service.create_account_with_admin(
            client_ip=request.client.host,
            **request_data
        )
    
    if not result.success:
        handler.error_response(
            result.message,
            result.errors[0] if result.errors else "ACCOUNT_CREATION_FAILED",
            500
        )
    
    return handler.success_response(
        data=AccountMapper.to_signup_response_dict(result.data),
        message="Account created successfully"
    )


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
    
    result = await handler.execute_service(
        service_class=AccountService,
        method_name="get_account_by_id",
        account_id=current_user.account_id
    )
    
    if not result.success:
        handler.error_response(
            result.message,
            result.errors[0] if result.errors else "ACCOUNT_ERROR",
            404 if "NOT_FOUND" in str(result.errors) else 500
        )
    
    return handler.success_response(
        data=AccountMapper.to_account_detail_dict(result.data),
        message="Account retrieved successfully"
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
    
    # Validate required fields if needed
    # TODO: Implement validation in ServiceHandler or use existing validators
    
    # Execute with transaction
    async with session.begin():
        result = await handler.execute_service(
            service_class=AccountService,
            method_name="update_account",
            account_id=current_user.account_id,
            **request_data
        )
    
    if not result.success:
        handler.error_response(
            result.message,
            result.errors[0] if result.errors else "UPDATE_ERROR",
            500
        )
    
    return handler.success_response(
        data=AccountMapper.to_account_detail_dict(result.data),
        message="Account updated successfully"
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
    
    # Use paginated response helper
    return await handler.paginated_response(
        service_class=AccountService,
        method_name="list_accounts",
        page=page,
        page_size=page_size,
        search=search,
        status=status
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
    
    result = await handler.execute_service(
        service_class=AccountService,
        method_name="get_account_by_id",
        account_id=account_id
    )
    
    if not result.success:
        handler.error_response(
            result.message,
            result.errors[0] if result.errors else "ACCOUNT_ERROR",
            404 if "NOT_FOUND" in str(result.errors) else 500
        )
    
    if not result.data:
        handler.not_found("Account", account_id)
    
    return handler.success_response(
        data=AccountMapper.to_account_detail_dict(result.data),
        message="Account details retrieved successfully"
    )


# ============================================================================
# Account Settings
# ============================================================================
@router.get("/current/settings")
async def get_account_settings(
    _: bool = Depends(PermissionChecker("account.settings.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get account settings."""
    
    handler = ServiceHandler(session, current_user)
    
    result = await handler.execute_service(
        service_class=AccountService,
        method_name="get_account_settings",
        account_id=current_user.account_id
    )
    
    if not result.success:
        handler.error_response(
            result.message,
            result.errors[0] if result.errors else "SETTINGS_ERROR",
            500
        )
    
    return handler.success_response(
        data=AccountMapper.to_settings_dict(result.data),
        message="Settings retrieved successfully"
    )


# ============================================================================
# Update Account Settings
# ============================================================================
@router.patch("/current/settings")
async def update_account_settings(
    request_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("account.settings.update")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Update account settings."""
    
    handler = ServiceHandler(session, current_user)
    
    # TODO: Implement validation in ServiceHandler or use existing validators
    
    # Execute with transaction
    async with session.begin():
        result = await handler.execute_service(
            service_class=AccountService,
            method_name="update_account_settings",
            account_id=current_user.account_id,
            **request_data
        )
    
    if not result.success:
        handler.error_response(
            result.message,
            result.errors[0] if result.errors else "SETTINGS_UPDATE_ERROR",
            500
        )
    
    return handler.success_response(
        data=AccountMapper.to_settings_dict(result.data),
        message="Settings updated successfully"
    )


# ============================================================================
# Account Branding
# ============================================================================
@router.get("/current/branding")
async def get_account_branding(
    _: bool = Depends(PermissionChecker("account.branding.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get account branding configuration."""
    
    handler = ServiceHandler(session, current_user)
    
    result = await handler.execute_service(
        service_class=AccountService,
        method_name="get_account_branding",
        account_id=current_user.account_id
    )
    
    if not result.success:
        handler.error_response(
            result.message,
            result.errors[0] if result.errors else "BRANDING_ERROR",
            500
        )
    
    return handler.success_response(
        data=AccountMapper.to_branding_dict(result.data),
        message="Branding retrieved successfully"
    )


# ============================================================================
# Update Account Branding
# ============================================================================
@router.patch("/current/branding")
async def update_account_branding(
    request_data: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("account.branding.update")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Update account branding."""
    
    handler = ServiceHandler(session, current_user)
    
    # TODO: Implement validation in ServiceHandler or use existing validators
    
    # Execute with transaction
    async with session.begin():
        result = await handler.execute_service(
            service_class=AccountService,
            method_name="update_account_branding",
            account_id=current_user.account_id,
            **request_data
        )
    
    if not result.success:
        handler.error_response(
            result.message,
            result.errors[0] if result.errors else "BRANDING_UPDATE_ERROR",
            500
        )
    
    return handler.success_response(
        data=AccountMapper.to_branding_dict(result.data),
        message="Branding updated successfully"
    )


# ============================================================================
# Account Subscription & Usage
# ============================================================================
@router.get("/current/subscription")
async def get_account_subscription(
    _: bool = Depends(PermissionChecker("account.subscription.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get account subscription information."""
    
    handler = ServiceHandler(session, current_user)
    
    result = await handler.execute_service(
        service_class=AccountService,
        method_name="get_subscription_info",
        account_id=current_user.account_id
    )
    
    if not result.success:
        handler.error_response(
            result.message,
            result.errors[0] if result.errors else "SUBSCRIPTION_ERROR",
            500
        )
    
    return handler.success_response(
        data=AccountMapper.to_subscription_dict(result.data),
        message="Subscription retrieved successfully"
    )


# ============================================================================
# Account Usage Statistics
# ============================================================================
@router.get("/current/usage")
async def get_account_usage(
    days: int = Query(30, ge=1, le=365, description="Number of days"),
    _: bool = Depends(PermissionChecker("account.usage.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get account usage statistics."""
    
    handler = ServiceHandler(session, current_user)
    
    result = await handler.execute_service(
        service_class=AccountService,
        method_name="get_usage_statistics",
        account_id=current_user.account_id,
        days=days
    )
    
    if not result.success:
        handler.error_response(
            result.message,
            result.errors[0] if result.errors else "USAGE_ERROR",
            500
        )
    
    return handler.success_response(
        data=result.data,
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
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    _: bool = Depends(PermissionChecker("account.audit.read")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get account audit log."""
    
    handler = ServiceHandler(session, current_user)
    
    # Use paginated response helper
    return await handler.paginated_response(
        service_class=AccountService,
        method_name="get_audit_log",
        page=page,
        page_size=page_size,
        account_id=current_user.account_id,
        action=action,
        user_id=user_id,
        date_from=date_from,
        date_to=date_to
    )


# ============================================================================
# Delete Account (Super Admin Only)
# ============================================================================
@router.delete("/{account_id}")
async def delete_account(
    account_id: UUID,
    confirmation: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("account.admin")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Delete account (super admin only)."""
    
    handler = ServiceHandler(session, current_user)
    
    # TODO: Implement validation in ServiceHandler or use existing validators
    
    # Execute with transaction
    async with session.begin():
        result = await handler.execute_service(
            service_class=AccountService,
            method_name="delete_account",
            account_id=account_id,
            **confirmation
        )
    
    if not result.success:
        handler.error_response(
            result.message,
            result.errors[0] if result.errors else "DELETE_ERROR",
            404 if "NOT_FOUND" in str(result.errors) else 500
        )
    
    if not result.data:
        handler.not_found("Account", account_id)
    
    return handler.success_response(
        message="Account deleted successfully"
    )