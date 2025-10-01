"""
Account Router - Core CRUD Operations

Simplified account management with essential operations:
- Public signup for initial account creation
- Basic CRUD operations (get, update, list)
- Account deletion (admin only)
"""

from typing import Any, Dict, Optional
from uuid import UUID
from fastapi import APIRouter, Query, Body, Depends, HTTPException

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.contracts.v1.core.account import (
    SignupRequest,
    UpdateAccountRequest,
)
from api_gateway.contracts.v1.core.otp import SignupWithOTPRequest
from api_gateway.dependencies.auth import CurrentUser, get_current_user
from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.mappers.core.account import AccountMapper
from api_gateway.middleware.authorization import PermissionChecker
from core_platform.db.async_session import get_async_session
from core_platform.services.core.account_service import AccountService
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)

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
        # Handle Azure SSO validation if Azure fields are provided
        if payload.azure_token and payload.azure_id:
            # Validate Azure token using Azure SSO service
            from core_platform.services.azure_sso_service import AzureSSOService
            azure_sso_service = AzureSSOService(session)
            
            try:
                # Validate the Azure token
                azure_claims = await azure_sso_service.validate_azure_token(payload.azure_token)
                
                # Verify the email matches
                token_email = azure_claims.get("email") or azure_claims.get("preferred_username")
                if token_email and token_email.lower() != payload.email.lower():
                    from fastapi import HTTPException
                    raise HTTPException(
                        status_code=400,
                        detail="Email in Azure token does not match provided email"
                    )
                
                logger.info(f"Azure SSO token validated for registration: {payload.email}")
                
            except Exception as e:
                from fastapi import HTTPException
                logger.error(f"Azure token validation failed during registration: {str(e)}")
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid Azure token: {str(e)}"
                )
        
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
# Enhanced Signup with OTP Verification
# ============================================================================
@router.post(
    "/public/signup-with-sso",
    summary="Complete Signup with OTP Verification",
    description="Create account with mandatory OTP email verification. Professional signup flow for Azure SSO and regular users."
)
async def public_signup_with_sso(
    payload: SignupWithOTPRequest = Body(...),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Enhanced signup endpoint with mandatory OTP verification.
    
    This endpoint provides a professional signup experience similar to OpenAI/Claude:
    1. User receives OTP via email
    2. User enters OTP code during signup
    3. OTP is verified before account creation
    4. Account is created and user is logged in
    """
    from fastapi import HTTPException
    from core_platform.services.otp_service import OTPService, OTPType
    from core_platform.services.email_service import EmailService
    
    service = AccountService(session)

    try:
        if payload.azure_token and payload.azure_id:
            from core_platform.services.azure_sso_service import AzureSSOService
            azure_sso_service = AzureSSOService(session)
            
            try:
                # Validate the Azure token
                azure_claims = await azure_sso_service.validate_azure_token(payload.azure_token)
                
                # Verify the email matches
                token_email = azure_claims.get("email") or azure_claims.get("preferred_username")
                if token_email and token_email.lower() != payload.email.lower():
                    raise HTTPException(
                        status_code=400,
                        detail={
                            "message": "Email in Azure token does not match provided email",
                            "code": "AZURE_EMAIL_MISMATCH"
                        }
                    )
                
                logger.info(f"Azure SSO token validated for registration: {payload.email}")
                
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Azure token validation failed during registration: {str(e)}")
                raise HTTPException(
                    status_code=400,
                    detail={
                        "message": f"Invalid Azure token: {str(e)}",
                        "code": "AZURE_TOKEN_INVALID"
                    }
                )
        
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

        # Step 4: Build kwargs for account creation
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

        # Step 5: Create account
        result = await service.create_account_complete(**kwargs)
        
        logger.info(f"Account created successfully with OTP verification: {payload.email}")
        
        # Step 6: Authenticate the user and get tokens (like regular login)
        from core_platform.services.auth_service import AuthService
        from api_gateway.mappers.core.auth import AuthMapper
        from core_platform.configuration.iq_modules_catalog import get_iq_modules_catalog
        from core_platform.services.token_service import decode_token
        
        auth_service = AuthService(session)
        
        # Authenticate the newly created user
        # For Azure SSO users, we don't have a password, so we need to authenticate by email only
        if payload.azure_token and payload.azure_id:
            # SSO user - authenticate without password
            auth_result = await auth_service.authenticate_sso_user(
                session=session,
                email=payload.email,
                account_slug=None
            )
        else:
            # Regular user - authenticate with password
            auth_result = await auth_service.authenticate(
                session=session,
                email=payload.email,
                password=payload.password,  # Use the password they just set
                account_slug=None
            )
        
        if not auth_result.get("success"):
            logger.error(f"Failed to authenticate newly created user: {payload.email}")
            # Still return success for account creation, but without tokens
            data = AccountMapper.to_setup_response(result)
            return {
                "success": True,
                "data": data,
                "message": "Account created successfully. Please log in to continue.",
                "login_required": True
            }
        
        # Get user permissions for IQ modules
        token_payload = decode_token(auth_result["access_token"])
        user_permissions = token_payload.get("permissions", []) if token_payload else []
        
        # Get IQ modules catalog
        iq_modules = get_iq_modules_catalog(
            user_permissions=user_permissions,
            workspace_settings={}
        )
        
        # Add workspace context
        iq_modules["workspace_context"] = {
            "account_slug": auth_result["account"].get("slug"),
            "current_workspace": {
                "id": str(auth_result["workspace"]["id"]) if auth_result.get("workspace") else None,
                "name": auth_result["workspace"]["name"] if auth_result.get("workspace") else None,
                "slug": auth_result["workspace"]["slug"] if auth_result.get("workspace") else None,
            }
        }
        
        # Transform to login response format (with tokens)
        login_response = AuthMapper.to_login_response(
            access_token=auth_result["access_token"],
            refresh_token=auth_result.get("refresh_token", ""),
            user_data=auth_result["user"],
            account_data=auth_result["account"],
            workspace_data=auth_result["workspace"],
            account_status=auth_result.get("account_status")
        )
        
        # Add IQ modules data
        login_response["iq_modules"] = iq_modules
        
        # Step 7: Send welcome email (async, don't block on failure)
        # try:
        #     await email_service.send_welcome_email(
        #         to_email=payload.email,
        #         user_name=f"{payload.first_name} {payload.last_name}".strip() or payload.email.split('@')[0],
        #         company_name=company_name
        #     )
        #     logger.info(f"Welcome email sent to: {payload.email}")
        # except Exception as e:
        #     logger.warning(f"Failed to send welcome email to {payload.email}: {str(e)}")
            # Don't fail the signup if welcome email fails

        # Return authentication response (like login) with tokens
        return {
            "success": True,
            "message": "Signup completed successfully with email verification. Welcome to SynteraIQ!",
            **login_response  # Include all login response data (tokens, user, account, workspace, etc.)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error during enhanced signup: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=500, 
            detail={
                "message": "Signup failed. Please try again.",
                "code": "SIGNUP_ERROR"
            }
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
