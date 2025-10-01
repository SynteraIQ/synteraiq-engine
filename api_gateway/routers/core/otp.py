"""
OTP Router - Handles OTP generation and verification endpoints

Provides secure OTP functionality for email verification, 2FA,
and Azure SSO signup flows with professional rate limiting.
"""

from typing import Dict, Any
import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.contracts.v1.core.otp import (
    SendOTPRequest,
    SendOTPResponse,
    VerifyOTPRequest,
    VerifyOTPResponse
)
from core_platform.db.async_session import get_async_session
from api_gateway.dependencies.common import (
    get_request_id,
    get_client_ip,
    get_user_agent
)
from api_gateway.middleware.rate_limit import limiter
from core_platform.services.otp_service import OTPService, OTPType
from core_platform.exceptions.business import (
    ValidationException,
    RateLimitException,
    ExternalServiceException
)
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)
router = APIRouter(prefix="/otp", tags=["OTP Verification"])


@router.post(
    "/send",
    summary="Send OTP via email",
    description="Generate and send a 6-digit OTP code to the specified email address. Supports multiple OTP types including Azure SSO signup verification.",
    response_model=SendOTPResponse,
    responses={
        200: {"description": "OTP sent successfully"},
        400: {"description": "Invalid request or validation error"},
        422: {"description": "Validation error"},
        429: {"description": "Rate limit exceeded - too many OTP requests"},
        503: {"description": "Email service unavailable"}
    }
)
# @limiter.limit("5 per minute")  # Rate limit OTP generation
async def send_otp(
    request: Request,
    request_body: SendOTPRequest,
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    user_agent: str = Depends(get_user_agent),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Send OTP via email.
    
    Generates a secure 6-digit OTP code and sends it to the specified email address.
    Includes rate limiting and anti-abuse protection.
    """
    try:
        logger.info(
            f"OTP send request for: {request_body.email} (type: {request_body.otp_type})",
            extra={"request_id": request_id, "ip": client_ip}
        )
        
        # Initialize OTP service
        otp_service = OTPService(session=session)
        
        # Generate and send OTP
        result = await otp_service.generate_and_send_otp(
            email=request_body.email,
            user_name=request_body.user_name,
            otp_type=request_body.otp_type,
            context=request_body.context or {}
        )
        
        if not result.get("success"):
            error_message = result.get("message", "Failed to send OTP")
            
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
                        "code": "OTP_GENERATION_FAILED"
                    }
                )
        
        logger.info(f"OTP sent successfully to: {request_body.email}")
        
        return {
            "success": True,
            "data": {
                "message": result["message"],
                "expires_in_minutes": result["expires_in_minutes"],
                "otp_type": result["otp_type"]
            }
        }
        
    except HTTPException:
        raise
    except RateLimitException as e:
        logger.warning(f"Rate limit exceeded for OTP send: {request_body.email}")
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "message": str(e),
                "code": "RATE_LIMIT_EXCEEDED"
            }
        )
    except ValidationException as e:
        logger.warning(f"Validation error for OTP send: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "message": str(e),
                "code": "VALIDATION_ERROR"
            }
        )
    except ExternalServiceException as e:
        logger.error(f"External service error for OTP send: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "message": "Email service temporarily unavailable",
                "code": "EMAIL_SERVICE_ERROR"
            }
        )
    except Exception as e:
        logger.error(f"Unexpected error during OTP send: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to send OTP. Please try again.",
                "code": "INTERNAL_ERROR"
            }
        )


@router.post(
    "/verify",
    summary="Verify OTP code",
    description="Verify a 6-digit OTP code. Includes attempt limiting and automatic cleanup after successful verification.",
    response_model=VerifyOTPResponse,
    responses={
        200: {"description": "OTP verified successfully"},
        400: {"description": "Invalid OTP code or verification failed"},
        422: {"description": "Validation error"},
        429: {"description": "Maximum verification attempts exceeded"}
    }
)
# @limiter.limit("10 per minute")  # Allow more attempts for verification
async def verify_otp(
    request: Request,
    request_body: VerifyOTPRequest,
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    user_agent: str = Depends(get_user_agent),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Verify OTP code.
    
    Validates the provided 6-digit OTP code against the stored value.
    Includes attempt limiting and automatic cleanup after successful verification.
    """
    try:
        logger.info(
            f"OTP verification request for: {request_body.email} (type: {request_body.otp_type})",
            extra={"request_id": request_id, "ip": client_ip}
        )
        
        # Initialize OTP service
        otp_service = OTPService(session=session)
        
        # Verify OTP
        result = await otp_service.verify_otp(
            email=request_body.email,
            otp_code=request_body.otp_code,
            otp_type=request_body.otp_type,
            consume=True  # Consume the OTP after successful verification
        )
        
        if not result.get("success"):
            error_code = result.get("error_code", "VERIFICATION_FAILED")
            error_message = result.get("message", "OTP verification failed")
            
            # Determine appropriate HTTP status based on error
            if error_code == "MAX_ATTEMPTS_EXCEEDED":
                status_code = status.HTTP_429_TOO_MANY_REQUESTS
            elif error_code in ["OTP_NOT_FOUND", "OTP_EXPIRED"]:
                status_code = status.HTTP_400_BAD_REQUEST
            elif error_code == "INVALID_OTP":
                status_code = status.HTTP_400_BAD_REQUEST
            else:
                status_code = status.HTTP_400_BAD_REQUEST
            
            logger.warning(f"OTP verification failed for {request_body.email}: {error_message}")
            
            # Include remaining attempts in response if available
            detail = {
                "message": error_message,
                "code": error_code
            }
            
            if "remaining_attempts" in result:
                detail["remaining_attempts"] = result["remaining_attempts"]
            
            raise HTTPException(status_code=status_code, detail=detail)
        
        logger.info(f"OTP verification successful for: {request_body.email}")
        
        return {
            "success": True,
            "message": "OTP verified successfully",
            "otp_type": request_body.otp_type,
            "context": {"mock_mode": True}
        }
        
    except HTTPException:
        raise
    except ValidationException as e:
        logger.warning(f"Validation error for OTP verification: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "message": "OTP verification failed. Please try again.",
                "code": "VALIDATION_ERROR"
            }
        )
    except Exception as e:
        logger.error(f"Unexpected error during OTP verification: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "OTP verification failed. Please try again.",
                "code": "INTERNAL_ERROR"
            }
        )


@router.get(
    "/status/{email}",
    summary="Get OTP status (Admin only)",
    description="Get current OTP status for debugging and admin purposes. Shows active OTP info, attempts, and rate limits.",
    responses={
        200: {"description": "OTP status retrieved successfully"},
        400: {"description": "Invalid email format"},
        403: {"description": "Admin access required"}
    }
)
async def get_otp_status(
    email: str,
    otp_type: str = "email_verification",
    request_id: str = Depends(get_request_id),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get OTP status for admin/debugging purposes.
    
    Note: This endpoint should be protected with admin authentication in production.
    """
    try:
        # TODO: Add admin authentication check
        # current_user = Depends(get_current_admin_user)
        
        logger.info(f"OTP status request for: {email} (type: {otp_type})")
        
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
        
        # Initialize OTP service
        otp_service = OTPService(session=session)
        
        # Get status
        status_info = await otp_service.get_otp_status(email.lower(), otp_type)
        
        return {
            "success": True,
            "data": status_info
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error getting OTP status: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to get OTP status",
                "code": "INTERNAL_ERROR"
            }
        )
