"""
Account Router - Core CRUD Operations

Simplified account management with essential operations:
- Public signup for initial account creation
- Basic CRUD operations (get, update, list)
- Account deletion (admin only)
"""

from typing import Dict, Any, Optional
from uuid import UUID
from fastapi import APIRouter, Query, Body, Depends

from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.dependencies.auth import CurrentUser, get_current_user
from core_platform.db.async_session import get_async_session
from api_gateway.mappers.core.account import AccountMapper
from api_gateway.contracts.v1.core.account import (
    SignupMinRequest,
    SetupRequest, SetupResponse,
    DomainEnableRequest, DomainEnableResponse,
    AccountSignupRequest, UpdateAccountRequest
)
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
    request_data: AccountSignupRequest,
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """Create account with admin user - no authentication required."""

    # Pydantic handles validation automatically

    try:
        service = AccountService(session)

        # Test the actual account creation method call
        account_data = {
            "name": request_data.company_name,
            "display_name": request_data.company_name,  # Use company_name as display_name
            "description": None,  # Not in AccountSignupRequest
            "type": "business",  # Default type
            "subscription_tier": request_data.subscription_tier,
            "slug": request_data.company_slug,
            "country": request_data.country,
            "currency": request_data.currency,
            "timezone": request_data.timezone,
            "language": request_data.language,
        }

        # Call the actual service method
        account, workspace_id, user_id, temp_password = await service.create_account_with_admin(
            account_data=account_data,
            admin_email=request_data.admin_email,
            admin_first_name=request_data.admin_first_name,
            admin_last_name=request_data.admin_last_name,
            admin_password=request_data.admin_password,
            default_workspace_name=request_data.workspace_name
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
# PUBLIC MINIMAL SIGNUP (email + password, no workspace)
# ============================================================================
@router.post(
    "/public/signup-min",
    summary="Minimal signup (email + password)",
    description="Create account (SETUP_REQUIRED) and admin user. No workspace yet. Returns access token."
)
async def public_signup_min(
    payload: SignupMinRequest = Body(...),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    # For public endpoints, we don't use ServiceHandler since it requires a CurrentUser
    # Instead, call the service directly
    service = AccountService(session)
    
    try:
        result = await service.create_account_minimal(
            email=payload.email,
            password=payload.password,
            first_name=payload.first_name,
            last_name=payload.last_name,
            country=payload.country,
            currency=payload.currency,
            timezone=payload.timezone,
            language=payload.language,
        )
        data = AccountMapper.to_signup_min_response(result)
        
        # Return success response directly
        return {
            "success": True,
            "data": data,
            "message": "Signup successful. Setup required."
        }
    except Exception as e:
        # Handle errors
        from fastapi import HTTPException
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================================
# SETUP ENDPOINT (Authenticated)
# ============================================================================
@router.post(
    "/setup",
    summary="Complete account setup",
    description="Create first workspace, seed RBAC, activate account"
)
async def complete_setup(
    payload: SetupRequest = Body(...),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> SetupResponse:
    handler = ServiceHandler(session, current_user)
    result = await handler.execute_service(
        AccountService,
        "complete_account_setup",
        account_id=current_user.account_id,
        user_id=current_user.id,
        workspace_name=payload.workspace_name,
        company_name=payload.company_name,
        company_slug=payload.company_slug,
        workspace_admin_emails=payload.workspace_admin_emails,
    )
    data = AccountMapper.to_setup_response(result)
    # Include top-level progress for convenience
    if "progress" in result:
        data["progress"] = result["progress"]
    
    # Return SetupResponse object directly
    return SetupResponse(
        success=True,
        message="Account setup completed",
        account=data.get("account", {}),
        workspace=data.get("workspace", {}),
        seeded=data.get("seeded", True),
        tokens=data.get("tokens")
    )


# ============================================================================
# DOMAIN ENABLE (Authenticated)
# ============================================================================
@router.post(
    "/domains/enable",
    summary="Enable domain (e.g., finance) and seed RBAC",
    description="Set domain flag and seed domain-specific roles/permissions"
)
async def enable_domain(
    payload: DomainEnableRequest = Body(...),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> DomainEnableResponse:
    handler = ServiceHandler(session, current_user)
    result = await handler.execute_service(
        AccountService,
        "enable_finance_domain",
        account_id=current_user.account_id,
        capex_admin_emails=payload.capex_admin_emails,
        proposal_initiator_emails=payload.proposal_initiator_emails,
        approver_emails=payload.approver_emails,
    ) if payload.domain == "finance" else handler.error_response("Unsupported domain", "UNSUPPORTED_DOMAIN", 400)
    return handler.success_response(data={"domain": payload.domain, "enabled": True, "roles_seeded": result.get("roles_seeded", []), "progress": result.get("progress", [])}, message="Domain enabled")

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

    # Use execute_service for consistency
    account = await handler.execute_service(
        service_class=AccountService,
        method_name="get_account",
        account_id=current_user.account_id
    )

    if not account:
        handler.not_found("Account", current_user.account_id)

    # Use mapper for transformation
    account_data = AccountMapper.to_response_dict(account)

    return handler.success_response(
        data=account_data,
        message="Account retrieved successfully"
    )


# ============================================================================
# Update Current Account
# ============================================================================
@router.patch("/current")
async def update_current_account(
    request_data: UpdateAccountRequest,
    _: bool = Depends(PermissionChecker("account.update")),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Update current account information."""

    handler = ServiceHandler(session, current_user)

    # Get update data from Pydantic model
    update_data = request_data.model_dump(exclude_none=True)

    if not update_data:
        handler.validation_error("No valid fields to update", ["No updateable fields provided"])

    # Use execute_service for consistency
    updated_account = await handler.execute_service(
        service_class=AccountService,
        method_name="update_account",
        account_id=current_user.account_id,
        update_data=update_data
    )

    if not updated_account:
        handler.not_found("Account", current_user.account_id)

    # Use mapper for transformation
    account_data = AccountMapper.to_response_dict(updated_account)

    return handler.success_response(
        data=account_data,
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

    # Use execute_service for consistency
    account = await handler.execute_service(
        service_class=AccountService,
        method_name="get_account",
        account_id=account_id
    )

    if not account:
        handler.not_found("Account", account_id)

    # Use mapper for transformation with admin details
    account_data = AccountMapper.to_admin_response_dict(account)

    return handler.success_response(
        data=account_data,
        message="Account details retrieved successfully"
    )


# ============================================================================
# Reset System (Development Only)
# ============================================================================
@router.post("/dev/reset")
async def reset_system(
    confirm_reset: bool = Body(..., description="Confirmation flag - must be true", embed=True),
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
    if not confirm_reset:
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
