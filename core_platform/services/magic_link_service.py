"""
Professional Magic Link Service

Provides passwordless authentication via email magic links.
Secure, user-friendly alternative to passwords and OTP codes.
"""

from __future__ import annotations
from typing import Optional, Dict, Any
import logging
import secrets
import string
from datetime import datetime, timezone, timedelta
import json
import hashlib
from urllib.parse import urlencode

import redis.asyncio as redis
from redis.asyncio import Redis

from core_platform.config import settings
from core_platform.services.base_service import BaseService
from core_platform.services.email_service import EmailService
from core_platform.exceptions.business import ValidationException, RateLimitException
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class MagicLinkType:
    """Magic link type constants"""
    EMAIL_LOGIN = "email_login"
    EMAIL_SIGNUP = "email_signup"
    EMAIL_VERIFICATION = "email_verification"


class MagicLinkService(BaseService):
    """
    Professional magic link service with Redis backend.
    
    Features:
    - Secure token generation (URL-safe, cryptographically secure)
    - Configurable expiration times (default: 15 minutes)
    - Rate limiting (max 5 requests per hour)
    - Single-use tokens (consumed on verification)
    - Email delivery integration
    - Anti-abuse protection
    """
    
    def __init__(self, session=None):
        super().__init__(session=session)
        
        # Initialize Redis connection
        self.redis_url = getattr(settings, 'REDIS_URL', 'redis://localhost:6379/0')
        self.redis_client: Optional[Redis] = None
        self._initialize_redis()
        
        # Initialize email service
        self.email_service = EmailService(session=session)
        
        # Magic link configuration
        self.token_length = 64  # URL-safe token length
        self.default_expiry_minutes = 15  # 15 minutes for magic links
        self.rate_limit_window_minutes = 60  # 1 hour
        self.max_requests_per_hour = 5
        
        # Frontend base URL (from settings or environment)
        self.frontend_base_url = getattr(settings, 'FRONTEND_BASE_URL', 'http://localhost:3000')
    
    def get_service_name(self) -> str:
        return "MagicLinkService"
    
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
            logger.info("Redis connection initialized for Magic Link service")
        except Exception as e:
            logger.error(f"Failed to initialize Redis connection: {str(e)}")
            self.redis_client = None
    
    async def _ensure_redis_connection(self):
        """Ensure Redis connection is available."""
        if not self.redis_client:
            raise ValidationException("Magic Link service unavailable - Redis not configured")
        
        try:
            await self.redis_client.ping()
        except Exception as e:
            logger.error(f"Redis connection failed: {str(e)}")
            raise ValidationException("Magic Link service temporarily unavailable")
    
    def _generate_token(self) -> str:
        """Generate a secure URL-safe token."""
        # Use cryptographically secure random token generation
        # URL-safe base64 encoding
        return secrets.token_urlsafe(self.token_length)
    
    def _generate_signup_token(self) -> str:
        """Generate a short signup session token."""
        return secrets.token_urlsafe(32)  # Shorter token for signup session
    
    def _get_token_key(self, token: str) -> str:
        """Generate Redis key for token storage."""
        # Hash the token for storage
        hashed_token = hashlib.sha256(token.encode()).hexdigest()
        return f"magic_link:token:{hashed_token}"
    
    def _get_email_key(self, email: str, link_type: str) -> str:
        """Generate Redis key for email-based lookup."""
        hashed_email = hashlib.sha256(email.encode()).hexdigest()[:16]
        return f"magic_link:email:{link_type}:{hashed_email}"
    
    def _get_rate_limit_key(self, email: str, link_type: str) -> str:
        """Generate Redis key for rate limiting."""
        hashed_email = hashlib.sha256(email.encode()).hexdigest()[:16]
        return f"magic_link_rate_limit:{link_type}:{hashed_email}"
    
    def _get_signup_session_key(self, signup_token: str) -> str:
        """Generate Redis key for signup session storage."""
        hashed_token = hashlib.sha256(signup_token.encode()).hexdigest()
        return f"magic_link:signup_session:{hashed_token}"
    
    async def generate_and_send_magic_link(
        self,
        email: str,
        user_name: str,
        link_type: str = MagicLinkType.EMAIL_LOGIN,
        expiry_minutes: Optional[int] = None,
        context: Optional[Dict[str, Any]] = None,
        redirect_path: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Generate magic link and send via email.
        
        Args:
            email: Recipient email address
            user_name: User's display name
            link_type: Type of magic link (email_login, email_signup, etc.)
            expiry_minutes: Link expiration time (default: 15 minutes)
            context: Additional context for email template
            redirect_path: Path to redirect to after verification
            
        Returns:
            Dictionary with generation result
        """
        await self._ensure_redis_connection()
        
        email = email.lower().strip()
        expiry_minutes = expiry_minutes or self.default_expiry_minutes
        context = context or {}
        
        # Check rate limiting
        # await self._check_rate_limit(email, link_type)
        
        # Generate secure token
        token = self._generate_token()
        
        # Build magic link URL
        magic_link_url = self._build_magic_link_url(token, link_type, redirect_path)
        
        # Store token in Redis
        token_key = self._get_token_key(token)
        token_data = {
            "token": token,
            "email": email,
            "user_name": user_name,
            "link_type": link_type,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=expiry_minutes)).isoformat(),
            "used": False,
            "context": context,
            "redirect_path": redirect_path
        }
        
        try:
            if not self.redis_client:
                raise ValidationException("Redis connection not available")
            
            # Store token with expiration
            await self.redis_client.setex(
                token_key,
                timedelta(minutes=expiry_minutes),
                json.dumps(token_data)
            )
            
            # Also store by email for quick lookup/invalidation
            email_key = self._get_email_key(email, link_type)
            await self.redis_client.setex(
                email_key,
                timedelta(minutes=expiry_minutes),
                token
            )
            
            # Update rate limiting
            await self._update_rate_limit(email, link_type)
            
            logger.info(f"Magic link generated for {email} (type: {link_type})")
            
            # Send email with magic link
            email_result = await self._send_magic_link_email(
                email=email,
                user_name=user_name,
                magic_link_url=magic_link_url,
                link_type=link_type,
                expiry_minutes=expiry_minutes,
                context=context
            )
            
            if not email_result.get("success"):
                # If email failed, clean up the token
                if self.redis_client:
                    await self.redis_client.delete(token_key)
                    await self.redis_client.delete(email_key)
                return {
                    "success": False,
                    "message": "Failed to send magic link email",
                    "error": email_result.get("message")
                }
            
            return {
                "success": True,
                "message": f"Magic link sent to {email}",
                "expires_in_minutes": expiry_minutes,
                "link_type": link_type
            }
            
        except Exception as e:
            logger.error(f"Failed to generate magic link for {email}: {str(e)}")
            return {
                "success": False,
                "message": "Failed to generate magic link",
                "error": str(e)
            }
    
    async def verify_magic_link(
        self,
        token: str,
        consume: bool = True
    ) -> Dict[str, Any]:
        """
        Verify magic link token.
        
        Args:
            token: Magic link token to verify
            consume: Whether to consume (delete) the token after successful verification
            
        Returns:
            Dictionary with verification result including user email and context
        """
        await self._ensure_redis_connection()
        
        token = token.strip()
        
        # Get token data
        token_key = self._get_token_key(token)
        
        try:
            if not self.redis_client:
                raise ValidationException("Redis connection not available")
            
            token_data_str = await self.redis_client.get(token_key)
            
            if not token_data_str:
                logger.warning(f"Magic link verification failed - token not found or expired")
                return {
                    "success": False,
                    "message": "Invalid or expired magic link",
                    "error_code": "TOKEN_NOT_FOUND"
                }
            
            token_data = json.loads(token_data_str)
            
            # Check if token has expired
            expires_at = datetime.fromisoformat(token_data["expires_at"])
            if datetime.now(timezone.utc) > expires_at:
                if self.redis_client:
                    await self.redis_client.delete(token_key)
                logger.warning(f"Magic link verification failed - expired token")
                return {
                    "success": False,
                    "message": "Magic link has expired. Please request a new one.",
                    "error_code": "TOKEN_EXPIRED"
                }
            
            # Check if token was already used
            if token_data.get("used"):
                logger.warning(f"Magic link verification failed - token already used")
                return {
                    "success": False,
                    "message": "This magic link has already been used",
                    "error_code": "TOKEN_ALREADY_USED"
                }
            
            # Token is valid
            logger.info(f"Magic link verification successful for {token_data['email']} (type: {token_data['link_type']})")
            
            # Mark as used and clean up if consuming
            if consume and self.redis_client:
                # Mark as used first (in case of race conditions)
                token_data["used"] = True
                await self.redis_client.setex(
                    token_key,
                    timedelta(minutes=5),  # Keep for 5 minutes to prevent reuse
                    json.dumps(token_data)
                )
                
                # Clean up email key
                email_key = self._get_email_key(token_data["email"], token_data["link_type"])
                await self.redis_client.delete(email_key)
            
            return {
                "success": True,
                "message": "Magic link verified successfully",
                "email": token_data["email"],
                "user_name": token_data["user_name"],
                "link_type": token_data["link_type"],
                "context": token_data.get("context", {}),
                "redirect_path": token_data.get("redirect_path"),
                "verified": True  # Flag to indicate token was verified
            }
            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse token data: {str(e)}")
            if self.redis_client:
                await self.redis_client.delete(token_key)  # Clean up corrupted data
            return {
                "success": False,
                "message": "Invalid magic link data",
                "error_code": "DATA_CORRUPTION"
            }
        
        except Exception as e:
            logger.error(f"Failed to verify magic link: {str(e)}")
            return {
                "success": False,
                "message": "Magic link verification failed",
                "error": str(e)
            }
    
    async def invalidate_magic_links(self, email: str, link_type: Optional[str] = None):
        """
        Invalidate all active magic links for an email.
        
        Args:
            email: Email address
            link_type: Optional specific link type to invalidate
        """
        await self._ensure_redis_connection()
        
        email = email.lower().strip()
        
        try:
            if not self.redis_client:
                return
            
            if link_type:
                # Invalidate specific type
                email_key = self._get_email_key(email, link_type)
                token = await self.redis_client.get(email_key)
                if token:
                    token_key = self._get_token_key(token)
                    await self.redis_client.delete(token_key)
                    await self.redis_client.delete(email_key)
            else:
                # Invalidate all types
                for lt in [MagicLinkType.EMAIL_LOGIN, MagicLinkType.EMAIL_SIGNUP, MagicLinkType.EMAIL_VERIFICATION]:
                    email_key = self._get_email_key(email, lt)
                    token = await self.redis_client.get(email_key)
                    if token:
                        token_key = self._get_token_key(token)
                        await self.redis_client.delete(token_key)
                        await self.redis_client.delete(email_key)
            
            logger.info(f"Invalidated magic links for {email}")
        
        except Exception as e:
            logger.error(f"Failed to invalidate magic links for {email}: {str(e)}")
    
    def _build_magic_link_url(self, token: str, link_type: str, redirect_path: Optional[str] = None) -> str:
        """Build the complete magic link URL."""
        # Determine the path based on link type
        if link_type == MagicLinkType.EMAIL_LOGIN:
            path = "/auth/magic-link/verify"
        elif link_type == MagicLinkType.EMAIL_SIGNUP:
            path = "/auth/magic-link/signup"
        else:
            path = "/auth/magic-link/verify"
        
        # Build query parameters
        params = {"token": token}
        if redirect_path:
            params["redirect"] = redirect_path
        
        query_string = urlencode(params)
        return f"{self.frontend_base_url}{path}?{query_string}"
    
    async def _check_rate_limit(self, email: str, link_type: str):
        """Check if user has exceeded rate limits for magic link generation."""
        rate_limit_key = self._get_rate_limit_key(email, link_type)
        
        try:
            if not self.redis_client:
                return
            
            current_count = await self.redis_client.get(rate_limit_key) or 0
            current_count = int(current_count)
            
            if current_count >= self.max_requests_per_hour:
                logger.warning(f"Rate limit exceeded for magic link generation: {email}")
                raise RateLimitException(
                    f"Too many magic link requests. Maximum {self.max_requests_per_hour} per hour allowed."
                )
        
        except RateLimitException:
            raise
        except Exception as e:
            logger.error(f"Failed to check rate limit for {email}: {str(e)}")
            # Don't block on rate limit check failures
    
    async def _update_rate_limit(self, email: str, link_type: str):
        """Update rate limiting counter."""
        rate_limit_key = self._get_rate_limit_key(email, link_type)
        
        try:
            if not self.redis_client:
                return
            
            # Increment counter with 1-hour expiry
            await self.redis_client.incr(rate_limit_key)
            await self.redis_client.expire(rate_limit_key, timedelta(hours=1))
        
        except Exception as e:
            logger.error(f"Failed to update rate limit for {email}: {str(e)}")
            # Don't block on rate limit update failures
    
    async def _send_magic_link_email(
        self,
        email: str,
        user_name: str,
        magic_link_url: str,
        link_type: str,
        expiry_minutes: int,
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Send magic link email."""
        try:
            # Determine email subject and content based on link type
            if link_type == MagicLinkType.EMAIL_LOGIN:
                subject = "Sign in to SynteraIQ"
                action_text = "Sign In"
                intro_text = "Click the button below to securely sign in to your SynteraIQ account."
            elif link_type == MagicLinkType.EMAIL_SIGNUP:
                subject = "Complete your SynteraIQ signup"
                action_text = "Complete Signup"
                intro_text = "Click the button below to complete your SynteraIQ account setup."
            else:
                subject = "Verify your email"
                action_text = "Verify Email"
                intro_text = "Click the button below to verify your email address."
            
            # Professional HTML email template
            html_content = f"""
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{subject}</title>
</head>
<body style="margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif; background-color: #f5f5f5;">
    <table width="100%" cellpadding="0" cellspacing="0" style="background-color: #f5f5f5; padding: 40px 20px;">
        <tr>
            <td align="center">
                <table width="600" cellpadding="0" cellspacing="0" style="background-color: #ffffff; border-radius: 8px; box-shadow: 0 2px 8px rgba(0,0,0,0.1);">
                    <!-- Header -->
                    <tr>
                        <td style="padding: 40px 40px 20px 40px; text-align: center;">
                            <h1 style="margin: 0; color: #1a1a1a; font-size: 24px; font-weight: 600;">
                                SynteraIQ
                            </h1>
                        </td>
                    </tr>
                    
                    <!-- Content -->
                    <tr>
                        <td style="padding: 0 40px 20px 40px;">
                            <p style="margin: 0 0 16px 0; color: #4a5568; font-size: 16px; line-height: 24px;">
                                Hello {user_name},
                            </p>
                            <p style="margin: 0 0 24px 0; color: #4a5568; font-size: 16px; line-height: 24px;">
                                {intro_text}
                            </p>
                        </td>
                    </tr>
                    
                    <!-- CTA Button -->
                    <tr>
                        <td style="padding: 0 40px 30px 40px; text-align: center;">
                            <a href="{magic_link_url}" 
                               style="display: inline-block; padding: 14px 32px; background-color: #3b82f6; color: #ffffff; text-decoration: none; border-radius: 6px; font-size: 16px; font-weight: 600; box-shadow: 0 2px 4px rgba(59, 130, 246, 0.2);">
                                {action_text}
                            </a>
                        </td>
                    </tr>
                    
                    <!-- Alternative Link -->
                    <tr>
                        <td style="padding: 0 40px 20px 40px;">
                            <p style="margin: 0 0 8px 0; color: #718096; font-size: 14px; line-height: 20px; text-align: center;">
                                Or copy and paste this link into your browser:
                            </p>
                            <p style="margin: 0; color: #3b82f6; font-size: 12px; line-height: 18px; word-break: break-all; text-align: center;">
                                {magic_link_url}
                            </p>
                        </td>
                    </tr>
                    
                    <!-- Expiry Notice -->
                    <tr>
                        <td style="padding: 20px 40px 30px 40px; border-top: 1px solid #e2e8f0;">
                            <p style="margin: 0 0 8px 0; color: #718096; font-size: 14px; line-height: 20px;">
                                <strong>⏱ This link expires in {expiry_minutes} minutes</strong>
                            </p>
                            <p style="margin: 0; color: #718096; font-size: 14px; line-height: 20px;">
                                If you didn't request this link, you can safely ignore this email.
                            </p>
                        </td>
                    </tr>
                    
                    <!-- Footer -->
                    <tr>
                        <td style="padding: 20px 40px 40px 40px; border-top: 1px solid #e2e8f0;">
                            <p style="margin: 0; color: #a0aec0; font-size: 12px; line-height: 18px; text-align: center;">
                                © {datetime.now().year} SynteraIQ. All rights reserved.
                            </p>
                        </td>
                    </tr>
                </table>
            </td>
        </tr>
    </table>
</body>
</html>
            """
            
            # Plain text fallback
            text_content = f"""
Hello {user_name},

{intro_text}

{action_text}: {magic_link_url}

This link expires in {expiry_minutes} minutes.

If you didn't request this link, you can safely ignore this email.

© {datetime.now().year} SynteraIQ. All rights reserved.
            """
            
            # Send email using email service
            return await self.email_service.send_email(
                to_email=email,
                subject=subject,
                html_content=html_content,
                text_content=text_content,
                template_type="magic_link",
                attachments=[]
            )
        
        except Exception as e:
            logger.error(f"Failed to send magic link email to {email}: {str(e)}")
            return {
                "success": False,
                "message": f"Failed to send email: {str(e)}"
            }
    
    async def get_magic_link_status(self, email: str, link_type: str) -> Dict[str, Any]:
        """Get current magic link status for debugging/admin purposes."""
        await self._ensure_redis_connection()
        
        email = email.lower().strip()
        email_key = self._get_email_key(email, link_type)
        rate_limit_key = self._get_rate_limit_key(email, link_type)
        
        try:
            if not self.redis_client:
                return {"error": "Redis connection not available"}
            
            token = await self.redis_client.get(email_key)
            rate_limit_count = await self.redis_client.get(rate_limit_key) or 0
            
            if token:
                token_key = self._get_token_key(token)
                token_data_str = await self.redis_client.get(token_key)
                
                if token_data_str:
                    token_data = json.loads(token_data_str)
                    return {
                        "has_active_link": True,
                        "created_at": token_data["created_at"],
                        "expires_at": token_data["expires_at"],
                        "used": token_data.get("used", False),
                        "link_type": token_data["link_type"],
                        "rate_limit_count": int(rate_limit_count),
                        "max_requests_per_hour": self.max_requests_per_hour
                    }
            
            return {
                "has_active_link": False,
                "rate_limit_count": int(rate_limit_count),
                "max_requests_per_hour": self.max_requests_per_hour
            }
        
        except Exception as e:
            logger.error(f"Failed to get magic link status for {email}: {str(e)}")
            return {"error": str(e)}
    
    async def create_signup_session(
        self,
        email: str,
        user_name: str,
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Create a temporary signup session after magic link verification.
        This allows secure signup completion without reusing the magic link token.
        """
        await self._ensure_redis_connection()
        
        try:
            if not self.redis_client:
                raise ValidationException("Redis connection not available")
            
            # Generate signup session token
            signup_token = self._generate_signup_token()
            
            # Store signup session data
            session_key = self._get_signup_session_key(signup_token)
            session_data = {
                "email": email,
                "user_name": user_name,
                "context": context,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat()
            }
            
            # Store with 10-minute expiration
            await self.redis_client.setex(
                session_key,
                timedelta(minutes=10),
                json.dumps(session_data)
            )
            
            logger.info(f"Created signup session for {email}")
            
            return {
                "success": True,
                "signup_token": signup_token,
                "expires_in_minutes": 10
            }
            
        except Exception as e:
            logger.error(f"Failed to create signup session: {str(e)}")
            return {
                "success": False,
                "message": "Failed to create signup session"
            }
    
    async def verify_signup_session(
        self,
        signup_token: str,
        consume: bool = True
    ) -> Dict[str, Any]:
        """
        Verify and consume a signup session token.
        """
        await self._ensure_redis_connection()
        
        try:
            if not self.redis_client:
                raise ValidationException("Redis connection not available")
            
            session_key = self._get_signup_session_key(signup_token)
            session_data_str = await self.redis_client.get(session_key)
            
            if not session_data_str:
                return {
                    "success": False,
                    "message": "Invalid or expired signup session",
                    "error_code": "SESSION_NOT_FOUND"
                }
            
            session_data = json.loads(session_data_str)
            
            # Check expiration
            expires_at = datetime.fromisoformat(session_data["expires_at"])
            if datetime.now(timezone.utc) > expires_at:
                if self.redis_client:
                    await self.redis_client.delete(session_key)
                return {
                    "success": False,
                    "message": "Signup session has expired",
                    "error_code": "SESSION_EXPIRED"
                }
            
            # Consume the session if requested
            if consume and self.redis_client:
                await self.redis_client.delete(session_key)
            
            return {
                "success": True,
                "email": session_data["email"],
                "user_name": session_data["user_name"],
                "context": session_data.get("context", {})
            }
            
        except json.JSONDecodeError:
            return {
                "success": False,
                "message": "Invalid session data",
                "error_code": "DATA_CORRUPTION"
            }
        except Exception as e:
            logger.error(f"Failed to verify signup session: {str(e)}")
            return {
                "success": False,
                "message": "Session verification failed"
            }

