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
    SignupRequest,
    SetupRequest, SetupResponse,
    DomainEnableRequest, DomainEnableResponse,
    UpdateAccountRequest,
    AccountListRequest, AccountListResponse,
    AccountDetailResponse
)
from api_gateway.middleware.authorization import PermissionChecker

from core_platform.services.core.account_service import AccountService

router = APIRouter(prefix="/accounts", tags=["accounts"])


# ============================================================================
# PUBLIC COMPLETE SIGNUP (email + password + company)
# ============================================================================
@router.post(
    "/public/signup",
    summary="Complete Signup (email + password + company)",
    description="Create account, admin user, and complete setup in one step. Returns access token for fully activated account."
)
async def public_signup(
    payload: SignupRequest = Body(...),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    # For public endpoints, we don't use ServiceHandler since it requires a CurrentUser
    # Instead, call the service directly
    service = AccountService(session)

    try:
        # Generate default company name and slug if not provided
        def _generate_company_name_from_email(email: str) -> str:
            """Generate company name from email domain."""
            domain = email.split("@")[-1].lower() if "@" in email else ""
            generic_domains = {
                "gmail.com", "outlook.com", "hotmail.com", "yahoo.com", "icloud.com",
                "proton.me", "protonmail.com", "aol.com", "gmx.com", "live.com"
            }

            if domain and domain not in generic_domains:
                # Corporate email - use domain as company name
                company = domain.split(".")[0].replace("-", " ").title()
            else:
                # Personal email - use first + last name or email prefix
                if payload.first_name and payload.last_name:
                    company = f"{payload.first_name} {payload.last_name} Company"
                else:
                    company = f"{payload.email.split('@')[0].title()} Company"

            return company

        def _generate_slug_from_company(company_name: str) -> str:
            """Generate URL-friendly slug from company name."""
            import re
            slug = re.sub(r"[^a-z0-9-]", "-", company_name.lower()).strip("-")
            # Remove consecutive dashes and ensure valid slug
            slug = re.sub(r"-+", "-", slug)
            return slug or "company"

        # Use provided values or generate defaults
        company_name = payload.company_name or _generate_company_name_from_email(payload.email)
        slug = payload.slug or _generate_slug_from_company(company_name)

        # Build kwargs, only including non-None regional settings to allow auto-detection
        kwargs = {
            'email': payload.email,
            'password': payload.password,
            'first_name': payload.first_name,
            'last_name': payload.last_name,
            'company_name': company_name,
            'slug': slug,
        }

        # Only pass regional settings if explicitly provided (not None)
        # This allows auto-detection to work for None values
        if payload.country is not None:
            kwargs['country'] = payload.country
        if payload.currency is not None:
            kwargs['currency'] = payload.currency
        if payload.timezone is not None:
            kwargs['timezone'] = payload.timezone
        if payload.language is not None:
            kwargs['language'] = payload.language

        result = await service.create_account_complete(**kwargs)
        data = AccountMapper.to_setup_response(result)

        # Return success response directly
        return {
            "success": True,
            "data": data,
            "message": "Signup completed successfully. Account is ready to use."
        }
    except Exception as e:
        # Handle errors
        from fastapi import HTTPException
        raise HTTPException(status_code=500, detail=str(e))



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
    """List all accounts with pagination and filters (super admin only)."""

    handler = ServiceHandler(session, current_user)

    # Calculate offset from page
    offset = (page - 1) * page_size

    # Use execute_service to call the existing list_accounts method
    accounts = await handler.execute_service(
        service_class=AccountService,
        method_name="list_accounts",
        limit=page_size,
        offset=offset,
        search=search,
        status=status
    )

    # Simple response following projects pattern
    total_count = len(accounts)
    total_pages = 1 if total_count == 0 else ((total_count - 1) // page_size + 1)

    return handler.success_response(
        data={
            "items": [AccountMapper.to_response_dict(account) for account in accounts],
            "total": total_count,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
            "has_next": len(accounts) == page_size,
            "has_prev": page > 1
        },
        message="Accounts retrieved successfully"
    )


# ============================================================================
# Get Account Metadata
# ============================================================================
@router.get("/metadata")
async def get_account_metadata(
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get account metadata including configuration options, limits, and available features."""

    handler = ServiceHandler(session, current_user)

    # Get current account to include its settings
    account = await handler.execute_service(
        service_class=AccountService,
        method_name="get_account",
        account_id=current_user.account_id
    )

    if not account:
        handler.not_found("Account", current_user.account_id)

    # Build comprehensive metadata
    metadata = {
        "account": {
            "id": str(account.id),
            "name": account.name,
            "slug": account.slug,
            "type": account.type,
            "status": account.status,
            "subscription_tier": account.subscription_tier,
            "max_workspaces": account.max_workspaces,
            "max_users": account.max_users
        },
        "regional_settings": {
            "country": account.country,
            "currency": account.currency,
            "timezone": account.timezone,
            "language": account.language
        },
        "available_features": {
            "iq_modules": [
                {
                    "id": "knowledge",
                    "name": "KnowledgeIQ",
                    "description": "Transform organizational documents into searchable knowledge",
                    "status": "available"
                },
                {
                    "id": "capex",
                    "name": "CapExIQ",
                    "description": "Streamline capital expenditure planning and approvals",
                    "status": "available"
                },
                {
                    "id": "field",
                    "name": "FieldIQ",
                    "description": "Optimize field operations with real-time data",
                    "status": "available"
                }
            ],
            "subscription_tiers": ["trial", "standard", "professional", "enterprise"],
            "account_types": ["individual", "business", "enterprise", "demo"],
            "account_statuses": ["trial", "active", "suspended", "inactive", "cancelled"]
        },
        "limits": {
            "max_workspaces": account.max_workspaces,
            "max_users": account.max_users,
            "max_file_size_mb": 100,
            "max_storage_gb": 100
        },
        "settings": account.settings if account.settings else {},
        "ui_labels": account.ui_labels if account.ui_labels else {}
    }

    return handler.success_response(
        data=metadata,
        message="Account metadata retrieved successfully"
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

    # Use execute_service for consistency with existing pattern
    account = await handler.execute_service(
        service_class=AccountService,
        method_name="get_account",
        account_id=account_id
    )

    if not account:
        handler.not_found("Account", account_id)

    # Use mapper for transformation
    account_data = AccountMapper.to_response_dict(account)

    return handler.success_response(
        data=account_data,
        message="Account details retrieved successfully"
    )


