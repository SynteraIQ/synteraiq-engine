"""
Professional OTP (One-Time Password) Service

Provides secure OTP generation, storage, and verification for email verification,
2FA, and other authentication flows. Uses Redis for fast, secure storage.
"""

from __future__ import annotations
from typing import Optional, Dict, Any, Tuple
import logging
import secrets
import string
from datetime import datetime, timezone, timedelta
import json
import hashlib

import redis.asyncio as redis
from redis.asyncio import Redis

from core_platform.config import settings
from core_platform.services.base_service import BaseService
from core_platform.services.email_service import EmailService
from core_platform.exceptions.business import ValidationException, RateLimitException
from core_platform.utils.logging import get_logger
from core_platform.configuration.feature_flags import FeatureFlagName
from core_platform.services.feature_flag_service import check_feature_flag

logger = get_logger(__name__)


class OTPType:
    """OTP type constants"""
    EMAIL_VERIFICATION = "email_verification"
    PASSWORD_RESET = "password_reset"
    TWO_FACTOR_AUTH = "2fa"
    AZURE_SSO_SIGNUP = "azure_sso_signup"


class OTPService(BaseService):
    """
    Professional OTP service with Redis backend.
    
    Features:
    - Secure 6-digit OTP generation
    - Rate limiting (max 3 attempts per 15 minutes)
    - Configurable expiration times
    - Email delivery integration
    - Audit logging
    - Anti-brute force protection
    """
    
    def __init__(self, session=None):
        super().__init__(session=session)
        
        # Initialize Redis connection
        self.redis_url = getattr(settings, 'REDIS_URL', 'redis://localhost:6379/0')
        self.redis_client: Optional[Redis] = None
        self._initialize_redis()
        
        # Initialize email service
        self.email_service = EmailService(session=session)
        
        # OTP configuration
        self.otp_length = 6
        self.default_expiry_minutes = 10
        self.max_attempts = 2
        self.rate_limit_window_minutes = 15
        self.max_sends_per_hour = 5
    
    def get_service_name(self) -> str:
        return "OTPService"
    
    def _initialize_redis(self):
        """Initialize Redis connection."""
        try:
            self.redis_client = redis.from_url(
                self.redis_url,
                encoding="utf-8",
                decode_responses=True,
                socket_timeout=5,
                socket_connect_timeout=5,
                retry_on_timeout=True
            )
            logger.info("Redis connection initialized for OTP service")
        except Exception as e:
            logger.error(f"Failed to initialize Redis connection: {str(e)}")
            self.redis_client = None
    
    async def _ensure_redis_connection(self):
        """Ensure Redis connection is available."""
        if not self.redis_client:
            raise ValidationException("OTP service unavailable - Redis not configured")
        
        try:
            await self.redis_client.ping()
        except Exception as e:
            logger.error(f"Redis connection failed: {str(e)}")
            raise ValidationException("OTP service temporarily unavailable")
    
    def _generate_otp_code(self) -> str:
        """Generate a secure 6-digit OTP code."""
        # Use cryptographically secure random number generation
        return ''.join(secrets.choice(string.digits) for _ in range(self.otp_length))
    
    def _get_otp_key(self, identifier: str, otp_type: str) -> str:
        """Generate Redis key for OTP storage."""
        # Hash the identifier for privacy
        hashed_identifier = hashlib.sha256(identifier.encode()).hexdigest()[:16]
        return f"otp:{otp_type}:{hashed_identifier}"
    
    def _get_attempts_key(self, identifier: str, otp_type: str) -> str:
        """Generate Redis key for attempt tracking."""
        hashed_identifier = hashlib.sha256(identifier.encode()).hexdigest()[:16]
        return f"otp_attempts:{otp_type}:{hashed_identifier}"
    
    def _get_rate_limit_key(self, identifier: str, otp_type: str) -> str:
        """Generate Redis key for rate limiting."""
        hashed_identifier = hashlib.sha256(identifier.encode()).hexdigest()[:16]
        return f"otp_rate_limit:{otp_type}:{hashed_identifier}"
    
    async def generate_and_send_otp(
        self,
        email: str,
        user_name: str,
        otp_type: str = OTPType.EMAIL_VERIFICATION,
        expiry_minutes: Optional[int] = None,
        context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Generate OTP and send via email.
        
        Args:
            email: Recipient email address
            user_name: User's display name
            otp_type: Type of OTP (email_verification, password_reset, etc.)
            expiry_minutes: OTP expiration time (default: 10 minutes)
            context: Additional context for email template
            
        Returns:
            Dictionary with generation result
        """
        await self._ensure_redis_connection()
        
        email = email.lower().strip()
        expiry_minutes = expiry_minutes or self.default_expiry_minutes
        
        # Check rate limiting
        # await self._check_rate_limit(email, otp_type)
        
        # Generate OTP
        otp_code = self._generate_otp_code()
        
        # Store OTP in Redis
        otp_key = self._get_otp_key(email, otp_type)
        otp_data = {
            "code": otp_code,
            "email": email,
            "user_name": user_name,
            "otp_type": otp_type,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=expiry_minutes)).isoformat(),
            "attempts": 0,
            "context": context or {}
        }
        
        try:
            # Store OTP with expiration
            await self.redis_client.setex(
                otp_key,
                timedelta(minutes=expiry_minutes),
                json.dumps(otp_data)
            )
            
            # Initialize attempts counter
            attempts_key = self._get_attempts_key(email, otp_type)
            await self.redis_client.setex(
                attempts_key,
                timedelta(minutes=self.rate_limit_window_minutes),
                0
            )
            
            # Update rate limiting
            await self._update_rate_limit(email, otp_type)
            
            logger.info(f"OTP generated for {email} (type: {otp_type})")
            
            # Check if email notifications are enabled via feature flag (with database override support)
            email_enabled = await check_feature_flag(
                FeatureFlagName.ENABLE_EMAIL_NOTIFICATIONS,
                session=self.session
            )
            
            if not email_enabled:
                logger.info(f"[FEATURE FLAG] Email notifications disabled - skipping email to {email}")
                return {
                    "success": True,
                    "message": f"OTP generated (email notifications disabled by feature flag)",
                    "expires_in_minutes": expiry_minutes,
                    "otp_type": otp_type,
                    "note": "Email sending skipped due to feature flag"
                }
            
            # Send email based on OTP type
            email_result = await self._send_otp_email(
                email=email,
                user_name=user_name,
                otp_code=otp_code,
                otp_type=otp_type,
                expiry_minutes=expiry_minutes,
                context=context or {}
            )
            
            if not email_result.get("success"):
                # If email failed, clean up the OTP
                await self.redis_client.delete(otp_key)
                return {
                    "success": False,
                    "message": "Failed to send OTP email",
                    "error": email_result.get("message")
                }
            
            return {
                "success": True,
                "message": f"OTP sent to {email}",
                "expires_in_minutes": expiry_minutes,
                "otp_type": otp_type
            }
            
        except Exception as e:
            logger.error(f"Failed to generate OTP for {email}: {str(e)}")
            return {
                "success": False,
                "message": "Failed to generate OTP",
                "error": str(e)
            }
    
    async def verify_otp(
        self,
        email: str,
        otp_code: str,
        otp_type: str = OTPType.EMAIL_VERIFICATION,
        consume: bool = True
    ) -> Dict[str, Any]:
        """
        Verify OTP code.
        
        Args:
            email: Email address used to generate OTP
            otp_code: OTP code to verify
            otp_type: Type of OTP to verify
            consume: Whether to consume (delete) the OTP after successful verification
            
        Returns:
            Dictionary with verification result
        """
        await self._ensure_redis_connection()
        
        email = email.lower().strip()
        otp_code = otp_code.strip()
        
        # Get OTP data
        otp_key = self._get_otp_key(email, otp_type)
        
        try:
            otp_data_str = await self.redis_client.get(otp_key)
            
            if not otp_data_str:
                logger.warning(f"OTP verification failed - no OTP found for {email} (type: {otp_type})")
                return {
                    "success": False,
                    "message": "Invalid or expired OTP",
                    "error_code": "OTP_NOT_FOUND"
                }
            
            otp_data = json.loads(otp_data_str)
            
            # Check if OTP has expired
            expires_at = datetime.fromisoformat(otp_data["expires_at"])
            if datetime.now(timezone.utc) > expires_at:
                await self.redis_client.delete(otp_key)
                logger.warning(f"OTP verification failed - expired OTP for {email}")
                return {
                    "success": False,
                    "message": "OTP has expired",
                    "error_code": "OTP_EXPIRED"
                }
            
            # Check attempt limits
            attempts_key = self._get_attempts_key(email, otp_type)
            current_attempts = await self.redis_client.get(attempts_key) or 0
            current_attempts = int(current_attempts)
            
            if current_attempts >= self.max_attempts:
                logger.warning(f"OTP verification failed - max attempts exceeded for {email}")
                await self.redis_client.delete(otp_key)  # Clean up
                return {
                    "success": False,
                    "message": f"Maximum verification attempts ({self.max_attempts}) exceeded",
                    "error_code": "MAX_ATTEMPTS_EXCEEDED"
                }
            
            # Verify the code
            if otp_data["code"] != otp_code:
                # Increment attempts
                await self.redis_client.incr(attempts_key)
                remaining_attempts = self.max_attempts - current_attempts
                
                logger.warning(f"OTP verification failed - invalid code for {email} ({remaining_attempts} attempts remaining)")
                
                return {
                    "success": False,
                    "message": f"Invalid OTP code. {remaining_attempts} attempts remaining.",
                    "error_code": "INVALID_OTP",
                    "remaining_attempts": remaining_attempts
                }
            
            # OTP is valid
            logger.info(f"OTP verification successful for {email} (type: {otp_type})")
            
            # Clean up if consuming
            if consume:
                await self.redis_client.delete(otp_key)
                await self.redis_client.delete(attempts_key)
            
            return {
                "success": True,
                "message": "OTP verified successfully",
                "otp_type": otp_type,
                "context": otp_data.get("context", {})
            }
            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse OTP data for {email}: {str(e)}")
            await self.redis_client.delete(otp_key)  # Clean up corrupted data
            return {
                "success": False,
                "message": "Invalid OTP data",
                "error_code": "DATA_CORRUPTION"
            }
        
        except Exception as e:
            logger.error(f"Failed to verify OTP for {email}: {str(e)}")
            return {
                "success": False,
                "message": "OTP verification failed",
                "error": str(e)
            }
    
    async def _check_rate_limit(self, email: str, otp_type: str):
        """Check if user has exceeded rate limits for OTP generation."""
        rate_limit_key = self._get_rate_limit_key(email, otp_type)
        
        try:
            current_count = await self.redis_client.get(rate_limit_key) or 0
            current_count = int(current_count)
            
            if current_count >= self.max_sends_per_hour:
                logger.warning(f"Rate limit exceeded for OTP generation: {email}")
                raise RateLimitException(
                    f"Too many OTP requests. Maximum {self.max_sends_per_hour} per hour allowed."
                )
        
        except RateLimitException:
            raise
        except Exception as e:
            logger.error(f"Failed to check rate limit for {email}: {str(e)}")
            # Don't block on rate limit check failures
    
    async def _update_rate_limit(self, email: str, otp_type: str):
        """Update rate limiting counter."""
        rate_limit_key = self._get_rate_limit_key(email, otp_type)
        
        try:
            # Increment counter with 1-hour expiry
            await self.redis_client.incr(rate_limit_key)
            await self.redis_client.expire(rate_limit_key, timedelta(hours=1))
        
        except Exception as e:
            logger.error(f"Failed to update rate limit for {email}: {str(e)}")
            # Don't block on rate limit update failures
    
    async def _send_otp_email(
        self,
        email: str,
        user_name: str,
        otp_code: str,
        otp_type: str,
        expiry_minutes: int,
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Send OTP email based on type."""
        try:
            if otp_type in [OTPType.EMAIL_VERIFICATION, OTPType.AZURE_SSO_SIGNUP]:
                return await self.email_service.send_otp_verification_email(
                    to_email=email,
                    user_name=user_name,
                    otp_code=otp_code,
                    expires_in_minutes=expiry_minutes
                )
            else:
                # For other types, use generic OTP email
                return await self.email_service.send_otp_verification_email(
                    to_email=email,
                    user_name=user_name,
                    otp_code=otp_code,
                    expires_in_minutes=expiry_minutes
                )
        
        except Exception as e:
            logger.error(f"Failed to send OTP email to {email}: {str(e)}")
            return {
                "success": False,
                "message": f"Failed to send email: {str(e)}"
            }
    
    async def cleanup_expired_otps(self):
        """Clean up expired OTPs (for maintenance tasks)."""
        await self._ensure_redis_connection()
        
        try:
            # Redis automatically handles expiration, but we can do additional cleanup
            # This method can be called by a scheduled task
            logger.info("OTP cleanup completed (Redis handles automatic expiration)")
            
        except Exception as e:
            logger.error(f"Failed to cleanup expired OTPs: {str(e)}")
    
    async def get_otp_status(self, email: str, otp_type: str) -> Dict[str, Any]:
        """Get current OTP status for debugging/admin purposes."""
        await self._ensure_redis_connection()
        
        email = email.lower().strip()
        otp_key = self._get_otp_key(email, otp_type)
        attempts_key = self._get_attempts_key(email, otp_type)
        rate_limit_key = self._get_rate_limit_key(email, otp_type)
        
        try:
            otp_data_str = await self.redis_client.get(otp_key)
            attempts = await self.redis_client.get(attempts_key) or 0
            rate_limit_count = await self.redis_client.get(rate_limit_key) or 0
            
            if otp_data_str:
                otp_data = json.loads(otp_data_str)
                return {
                    "has_active_otp": True,
                    "created_at": otp_data["created_at"],
                    "expires_at": otp_data["expires_at"],
                    "attempts": int(attempts),
                    "max_attempts": self.max_attempts,
                    "rate_limit_count": int(rate_limit_count),
                    "max_sends_per_hour": self.max_sends_per_hour
                }
            else:
                return {
                    "has_active_otp": False,
                    "attempts": int(attempts),
                    "rate_limit_count": int(rate_limit_count)
                }
        
        except Exception as e:
            logger.error(f"Failed to get OTP status for {email}: {str(e)}")
            return {"error": str(e)}
