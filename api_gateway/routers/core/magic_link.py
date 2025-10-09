"""
Magic Link Router - Passwordless Authentication

Provides secure, user-friendly magic link authentication endpoints.
Professional alternative to password-based login, similar to Slack, Notion, etc.
"""

from typing import Dict, Any
import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.contracts.v1.core.magic_link import (
    SendMagicLinkRequest,
    SendMagicLinkResponse,
    VerifyMagicLinkRequest,
    VerifyMagicLinkResponse,
    SignupWithMagicLinkRequest
)
from core_platform.db.async_session import get_async_session
from api_gateway.dependencies.common import (
    get_request_id,
    get_client_ip,
    get_user_agent
)
from api_gateway.middleware.rate_limit import limiter
from core_platform.services.magic_link_service import MagicLinkService, MagicLinkType
from core_platform.services.auth_service import AuthService
from core_platform.services.core.user_service import UserService
from core_platform.services.core.account_service import AccountService
from core_platform.exceptions.business import (
    ValidationException,
    RateLimitException,
    ExternalServiceException,
    AuthenticationException
)
from core_platform.utils.logging import get_logger
from api_gateway.utils.audit import AuditAction, audit_logger
from api_gateway.mappers.core.auth import AuthMapper

logger = get_logger(__name__)
router = APIRouter(prefix="/magic-link", tags=["Magic Link Authentication"])


@router.post(
    "/send",
    summary="Send magic link via email",
    description="Generate and send a secure magic link to the specified email address. Passwordless authentication alternative to OTP.",
    response_model=SendMagicLinkResponse,
    responses={
        200: {"description": "Magic link sent successfully"},
        400: {"description": "Invalid request or validation error"},
        422: {"description": "Validation error"},
        429: {"description": "Rate limit exceeded - too many magic link requests"},
        503: {"description": "Email service unavailable"}
    }
)
# @limiter.limit("3 per 15 minutes")  # Rate limit magic link generation
async def send_magic_link(
    request: Request,
    request_body: SendMagicLinkRequest,
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    user_agent: str = Depends(get_user_agent),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Send magic link via email for passwordless authentication.
    
    Generates a secure, time-limited magic link and sends it to the specified email.
    Users click the link to authenticate without entering a password.
    """
    try:
        logger.info(
            f"Magic link send request for: {request_body.email} (type: {request_body.link_type})",
            extra={"request_id": request_id, "ip": client_ip}
        )
        
        # Derive user name from email if not provided
        user_name = request_body.user_name
        if not user_name:
            # Use email prefix as fallback
            user_name = request_body.email.split('@')[0].replace('.', ' ').replace('_', ' ').title()
        
        # Initialize Magic Link service
        magic_link_service = MagicLinkService(session=session)
        
        # Generate and send magic link
        result = await magic_link_service.generate_and_send_magic_link(
            email=request_body.email,
            user_name=user_name,
            link_type=request_body.link_type,
            context=request_body.context or {},
            redirect_path=request_body.redirect_path
        )
        
        if not result.get("success"):
            error_message = result.get("message", "Failed to send magic link")
            
            # Check for specific error types
            if "rate limit" in error_message.lower():
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail={
                        "message": error_message,
                        "code": "RATE_LIMIT_EXCEEDED"
                    }
                )
            elif "email" in error_message.lower():
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail={
                        "message": "Email service temporarily unavailable",
                        "code": "EMAIL_SERVICE_ERROR"
                    }
                )
            else:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "message": error_message,
                        "code": "MAGIC_LINK_GENERATION_FAILED"
                    }
                )
        
        logger.info(f"Magic link sent successfully to: {request_body.email}")
        
        # Audit log
        audit_logger.log(
            action=AuditAction.AUTH_PASSWORD_RESET_REQUEST,  # Reuse for now
            user_id=None,
            account_id=None,
            ip_address=client_ip,
            request_id=request_id,
            details={
                "email": request_body.email,
                "link_type": request_body.link_type,
                "method": "magic_link"
            }
        )
        
        return {
            "success": True,
            "message": result["message"],
            "expires_in_minutes": result["expires_in_minutes"],
            "link_type": result["link_type"]
        }
        
    except HTTPException:
        raise
    except RateLimitException as e:
        logger.warning(f"Rate limit exceeded for magic link send: {request_body.email}")
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "message": str(e),
                "code": "RATE_LIMIT_EXCEEDED"
            }
        )
    except ValidationException as e:
        logger.warning(f"Validation error for magic link send: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "message": str(e),
                "code": "VALIDATION_ERROR"
            }
        )
    except ExternalServiceException as e:
        logger.error(f"External service error for magic link send: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "message": "Email service temporarily unavailable",
                "code": "EMAIL_SERVICE_ERROR"
            }
        )
    except Exception as e:
        logger.error(f"Unexpected error during magic link send: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to send magic link. Please try again.",
                "code": "INTERNAL_ERROR"
            }
        )


@router.post(
    "/verify",
    summary="Verify magic link and authenticate",
    description="Verify magic link token and authenticate user. Returns authentication tokens for existing users or registration details for new users.",
    responses={
        200: {"description": "Magic link verified - returns either authentication tokens (existing user) or registration details (new user)"},
        400: {"description": "Invalid or expired magic link"},
        401: {"description": "Authentication failed"},
        422: {"description": "Validation error"}
    }
)
async def verify_magic_link(
    request: Request,
    request_body: VerifyMagicLinkRequest,
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    user_agent: str = Depends(get_user_agent),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Verify magic link and authenticate user.
    
    This endpoint:
    1. Verifies the magic link token
    2. Checks if user exists in the system
    3. If user exists: Authenticates and returns tokens + user data
    4. If user doesn't exist: Returns registration required response
    """
    try:
        logger.info(
            f"Magic link verification request",
            extra={"request_id": request_id, "ip": client_ip}
        )
        
        # Initialize Magic Link service
        magic_link_service = MagicLinkService(session=session)
        
        # Verify magic link token
        verification_result = await magic_link_service.verify_magic_link(
            token=request_body.token,
            consume=True  # Consume the token after successful verification
        )
        
        if not verification_result.get("success"):
            error_code = verification_result.get("error_code", "VERIFICATION_FAILED")
            error_message = verification_result.get("message", "Magic link verification failed")
            
            # Determine appropriate HTTP status based on error
            if error_code == "TOKEN_EXPIRED":
                status_code = status.HTTP_400_BAD_REQUEST
            elif error_code == "TOKEN_NOT_FOUND":
                status_code = status.HTTP_400_BAD_REQUEST
            elif error_code == "TOKEN_ALREADY_USED":
                status_code = status.HTTP_400_BAD_REQUEST
            else:
                status_code = status.HTTP_400_BAD_REQUEST
            
            logger.warning(f"Magic link verification failed: {error_message}")
            
            raise HTTPException(
                status_code=status_code,
                detail={
                    "message": error_message,
                    "code": error_code
                }
            )
        
        # Extract verified data
        email = verification_result["email"]
        user_name = verification_result["user_name"]
        link_type = verification_result["link_type"]
        context = verification_result.get("context", {})
        redirect_path = verification_result.get("redirect_path")
        
        logger.info(f"Magic link verified successfully for: {email}")
        
        # Check if user exists
        user_service = UserService(session)
        existing_user = await user_service.get_user_by_email(email=email)
        
        if existing_user:
            # User exists - authenticate and return tokens
            logger.info(f"Magic link authentication for existing user: {email}")
            
            # Authenticate user (passwordless)
            auth_service = AuthService(session)
            auth_result = await auth_service.authenticate_sso_user(
                session=session,
                email=email,
                account_slug=None
            )
            
            if not auth_result.get("success"):
                logger.error(f"Failed to authenticate user after magic link verification: {email}")
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail={
                        "message": "Authentication failed after magic link verification",
                        "code": "AUTH_FAILED"
                    }
                )
            
            # Audit successful login
            audit_logger.log(
                action=AuditAction.AUTH_LOGIN,
                user_id=auth_result["user"]["id"],
                account_id=auth_result["account"]["id"],
                ip_address=client_ip,
                user_agent=user_agent,
                request_id=request_id,
                details={
                    "email": email,
                    "account_slug": auth_result["account"].get("slug"),
                    "method": "magic_link",
                    "link_type": link_type
                }
            )
            
            # Get IQ modules catalog
            from core_platform.services.token_service import decode_token
            from core_platform.configuration.iq_modules_catalog import get_iq_modules_catalog
            
            token_payload = decode_token(auth_result["access_token"])
            user_permissions = token_payload.get("permissions", []) if token_payload else []
            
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
            
            # Transform to response using mapper
            login_response = AuthMapper.to_login_response(
                access_token=auth_result["access_token"],
                refresh_token=auth_result.get("refresh_token", ""),
                user_data=auth_result["user"],
                account_data=auth_result["account"],
                workspace_data=auth_result["workspace"],
                account_status=auth_result.get("account_status")
            )
            
            # Add IQ modules and magic link specific data
            login_response["iq_modules"] = iq_modules
            login_response["user_exists"] = True
            login_response["link_type"] = link_type
            if redirect_path:
                login_response["redirect_path"] = redirect_path
            
            return login_response
        
        else:
            # User doesn't exist - create signup session and return registration required
            logger.info(f"Magic link verified for new user, registration required: {email}")
            
            # Create temporary signup session (secure, server-side storage)
            signup_session = await magic_link_service.create_signup_session(
                email=email,
                user_name=user_name,
                context=context
            )
            
            if not signup_session.get("success"):
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail={
                        "message": "Failed to create signup session",
                        "code": "SESSION_CREATION_FAILED"
                    }
                )
            
            # Audit verification (not login since user doesn't exist yet)
            audit_logger.log(
                action=AuditAction.AUTH_LOGIN,
                user_id=None,
                account_id=None,
                ip_address=client_ip,
                user_agent=user_agent,
                request_id=request_id,
                details={
                    "email": email,
                    "method": "magic_link_verification",
                    "link_type": link_type,
                    "registration_required": True
                }
            )
            
            return {
                "success": True,
                "message": "Magic link verified. Please complete your registration.",
                "user_exists": False,
                "email": email,  # Safe to return email (it's not sensitive)
                "link_type": link_type,
                "registration_required": True,
                "signup_token": signup_session["signup_token"],  # Secure session token
                "expires_in_minutes": signup_session["expires_in_minutes"],
                "redirect_path": redirect_path,
                "next_steps": {
                    "step": "complete_signup",
                    "endpoint": "/api/v1/core/magic-link/signup",
                    "description": "Complete your account setup to get started"
                }
            }
        
    except HTTPException:
        raise
    except AuthenticationException as e:
        logger.warning(f"Authentication error during magic link verification: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "message": str(e),
                "code": "AUTH_FAILED"
            }
        )
    except ValidationException as e:
        logger.warning(f"Validation error for magic link verification: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "message": str(e),
                "code": "VALIDATION_ERROR"
            }
        )
    except Exception as e:
        logger.error(f"Unexpected error during magic link verification: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Magic link verification failed. Please try again.",
                "code": "INTERNAL_ERROR"
            }
        )


@router.post(
    "/signup",
    summary="Complete signup with magic link",
    description="Complete account registration after magic link verification. Creates account and authenticates user.",
    responses={
        200: {"description": "Signup completed successfully with authentication tokens"},
        400: {"description": "Invalid magic link or user already exists"},
        422: {"description": "Validation error"}
    }
)
async def signup_with_magic_link(
    request: Request,
    request_body: SignupWithMagicLinkRequest,
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    user_agent: str = Depends(get_user_agent),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Complete signup after magic link verification.
    
    This endpoint:
    1. Verifies the magic link token (without consuming, as it might have been used for /verify)
    2. Creates a new account and user
    3. Authenticates the user
    4. Returns tokens and user data
    """
    try:
        logger.info(
            f"Magic link signup request",
            extra={"request_id": request_id, "ip": client_ip}
        )
        
        # Initialize services
        magic_link_service = MagicLinkService(session=session)
        account_service = AccountService(session)
        auth_service = AuthService(session)
        
        # Verify signup session token (secure, server-side verified)
        session_result = await magic_link_service.verify_signup_session(
            signup_token=request_body.token,
            consume=True  # Single-use signup token
        )
        
        if not session_result.get("success"):
            error_code = session_result.get("error_code", "VERIFICATION_FAILED")
            error_message = session_result.get("message", "Invalid or expired signup session")
            
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": error_message,
                    "code": error_code
                }
            )
        
        # Extract verified data from secure session (not from frontend)
        email = session_result["email"]
        user_name = session_result["user_name"]
        context = session_result.get("context", {})
        
        logger.info(f"Processing magic link signup for: {email}")
        
        # Check if user already exists
        user_service = UserService(session)
        existing_user = await user_service.get_user_by_email(email=email)
        
        if existing_user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": "An account with this email already exists. Please sign in instead.",
                    "code": "USER_ALREADY_EXISTS"
                }
            )
        
        # Generate company name and slug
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
                if request_body.first_name and request_body.last_name:
                    company = f"{request_body.first_name} {request_body.last_name} Company"
                else:
                    company = f"{email.split('@')[0].title()} Company"
            
            return company
        
        def _generate_slug_from_company(company_name: str) -> str:
            """Generate URL-friendly slug from company name."""
            import re
            slug = re.sub(r"[^a-z0-9-]", "-", company_name.lower()).strip("-")
            slug = re.sub(r"-+", "-", slug)
            return slug or "company"
        
        # Use provided values or generate defaults
        company_name = request_body.company_name or _generate_company_name_from_email(email)
        slug = request_body.slug or _generate_slug_from_company(company_name)
        
        # Build kwargs for account creation
        kwargs = {
            'email': email,
            'password': request_body.password,  # Can be None for passwordless
            'first_name': request_body.first_name,
            'last_name': request_body.last_name,
            'company_name': company_name,
            'slug': slug,
        }
        
        # Only pass regional settings if explicitly provided
        if request_body.country is not None:
            kwargs['country'] = request_body.country
        if request_body.currency is not None:
            kwargs['currency'] = request_body.currency
        if request_body.timezone is not None:
            kwargs['timezone'] = request_body.timezone
        if request_body.language is not None:
            kwargs['language'] = request_body.language
        
        # Create account
        result = await account_service.create_account_complete(**kwargs)
        
        logger.info(f"Account created successfully with magic link: {email}")
        
        # Authenticate the newly created user
        if request_body.password:
            # User set a password
            auth_result = await auth_service.authenticate(
                session=session,
                email=email,
                password=request_body.password,
                account_slug=None
            )
        else:
            # Passwordless authentication
            auth_result = await auth_service.authenticate_sso_user(
                session=session,
                email=email,
                account_slug=None
            )
        
        if not auth_result.get("success"):
            logger.error(f"Failed to authenticate newly created user: {email}")
            # Still return success for account creation
            return {
                "success": True,
                "message": "Account created successfully. Please log in to continue.",
                "login_required": True
            }
        
        # Get user permissions and IQ modules
        from core_platform.services.token_service import decode_token
        from core_platform.configuration.iq_modules_catalog import get_iq_modules_catalog
        
        token_payload = decode_token(auth_result["access_token"])
        user_permissions = token_payload.get("permissions", []) if token_payload else []
        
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
        
        # Transform to login response format
        login_response = AuthMapper.to_login_response(
            access_token=auth_result["access_token"],
            refresh_token=auth_result.get("refresh_token", ""),
            user_data=auth_result["user"],
            account_data=auth_result["account"],
            workspace_data=auth_result["workspace"],
            account_status=auth_result.get("account_status")
        )
        
        # Add IQ modules
        login_response["iq_modules"] = iq_modules
        
        # Audit successful signup and login
        audit_logger.log(
            action=AuditAction.AUTH_LOGIN,
            user_id=auth_result["user"]["id"],
            account_id=auth_result["account"]["id"],
            ip_address=client_ip,
            user_agent=user_agent,
            request_id=request_id,
            details={
                "email": email,
                "method": "magic_link_signup",
                "account_slug": auth_result["account"].get("slug")
            }
        )
        
        return {
            "success": True,
            "message": "Signup completed successfully with magic link. Welcome to SynteraIQ!",
            **login_response
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error during magic link signup: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Signup failed. Please try again.",
                "code": "SIGNUP_ERROR"
            }
        )


@router.get(
    "/status/{email}",
    summary="Get magic link status (Admin only)",
    description="Get current magic link status for debugging and admin purposes.",
    responses={
        200: {"description": "Magic link status retrieved successfully"},
        400: {"description": "Invalid email format"},
        403: {"description": "Admin access required"}
    }
)
async def get_magic_link_status(
    email: str,
    link_type: str = "email_login",
    request_id: str = Depends(get_request_id),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get magic link status for admin/debugging purposes.
    
    Note: This endpoint should be protected with admin authentication in production.
    """
    try:
        # TODO: Add admin authentication check
        # current_user = Depends(get_current_admin_user)
        
        logger.info(f"Magic link status request for: {email} (type: {link_type})")
        
        # Validate email format
        import re
        email_regex = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(email_regex, email):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": "Invalid email format",
                    "code": "INVALID_EMAIL"
                }
            )
        
        # Initialize Magic Link service
        magic_link_service = MagicLinkService(session=session)
        
        # Get status
        status_info = await magic_link_service.get_magic_link_status(email.lower(), link_type)
        
        return {
            "success": True,
            "data": status_info
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error getting magic link status: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to get magic link status",
                "code": "INTERNAL_ERROR"
            }
        )

