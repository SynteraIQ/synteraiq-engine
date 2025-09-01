"""
Token Service - JWT token management
"""

import os
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

import jwt
from jwt.exceptions import InvalidTokenError as JWTInvalidTokenError, ExpiredSignatureError

from core_platform.auth.exceptions import TokenError
from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.utils.logging import get_logger
from uuid import UUID

logger = get_logger(__name__)

# Configuration
SECRET_KEY = os.getenv("SECRET_KEY", "your-secret-key-min-32-chars-change-in-production")
ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))


class TokenService(BaseService):
    """JWT Token management service"""

    def __init__(self, secret_key: Optional[str] = None, algorithm: str = "HS256", session=None, current_user_id=None, request_id=None) -> None:
        # Call parent init if session provided (for consistency with other services)
        if session:
            super().__init__(session, current_user_id, request_id)
        self.secret_key = secret_key or SECRET_KEY  # Use global config
        self.algorithm = algorithm or ALGORITHM
        self.token_expiry = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)  # Use config
    
    def get_service_name(self) -> str:
        """Get service name for BaseService."""
        return "TokenService"

    def create_token(self, user_id: str, claims: Optional[Dict[str, Any]] = None) -> str:
        """
        Create JWT token with user_id and additional claims
        """
        logger.debug(f"Creating token for user: {user_id}")
        
        payload = {
            "sub": user_id,  # Subject (user ID)
            "iat": datetime.now(timezone.utc),  # Issued at
            "exp": datetime.now(timezone.utc) + self.token_expiry,  # Expiration
        }

        # Add additional claims
        if claims:
            payload.update(claims)
            logger.debug(f"Added {len(claims)} custom claims to token")

        # Create token
        token = jwt.encode(payload, self.secret_key, algorithm=self.algorithm)
        
        logger.info(f"Token created for user: {user_id}, expires in: {self.token_expiry}")
        return token

    def verify_token(self, token: str) -> Dict[str, Any]:
        """
        Verify and decode JWT token
        Returns payload if valid
        """
        try:
            # Decode token
            payload = jwt.decode(token, self.secret_key, algorithms=[self.algorithm])
            
            user_id = payload.get("sub", "unknown")
            logger.debug(f"Token verified successfully for user: {user_id}")
            return payload

        except jwt.ExpiredSignatureError:
            logger.warning("Token verification failed: Token has expired")
            raise TokenError("Token has expired")
        except JWTInvalidTokenError as e:
            logger.warning(f"Token verification failed: {str(e)}")
            raise TokenError(f"Invalid token: {str(e)}")

    def refresh_token(self, token: str) -> str:
        """
        Refresh token by creating new one with same claims
        """
        logger.debug("Refreshing token")
        
        # Verify current token
        payload = self.verify_token(token)

        # Remove old timestamps
        payload.pop("iat", None)
        payload.pop("exp", None)

        # Extract user_id
        user_id = payload.pop("sub")
        
        logger.info(f"Refreshing token for user: {user_id}")

        # Create new token with refreshed expiry
        return self.create_token(user_id, payload)

    def get_token_expiry(self, token: str) -> Optional[datetime]:
        """Get token expiration time"""
        try:
            payload = jwt.decode(
                token,
                self.secret_key,
                algorithms=[self.algorithm],
                options={"verify_exp": False},  # Don't verify expiry
            )

            exp = payload.get("exp")
            if exp:
                return datetime.fromtimestamp(exp, tz=timezone.utc)

            return None

        except Exception:
            return None
    
    # ============= Clean Architecture Methods =============
    
    def create_token_clean(self, data: Dict[str, Any]) -> ServiceResult[Dict[str, Any]]:
        """
        Create JWT token (clean architecture method).
        
        Args:
            data: Request data containing user_id and optional claims
            
        Returns:
            ServiceResult containing the token
        """
        try:
            user_id = data.get("user_id")
            if not user_id:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.VALIDATION_ERROR,
                    message="User ID is required",
                    errors=["Missing user_id"]
                )
            
            # Extract additional claims
            claims = data.get("claims", {})
            
            # Set custom expiry if provided
            if data.get("expires_delta_minutes"):
                try:
                    minutes = int(data["expires_delta_minutes"])
                    self.token_expiry = timedelta(minutes=minutes)
                except (ValueError, TypeError):
                    return ServiceResult(
                        success=False,
                        status=ServiceResultStatus.VALIDATION_ERROR,
                        message="Invalid expires_delta_minutes value",
                        errors=["expires_delta_minutes must be an integer"]
                    )
            
            # Create the token
            token = self.create_token(str(user_id), claims)
            
            return ServiceResult(
                success=True,
                status=ServiceResultStatus.CREATED,
                message="Token created successfully",
                data={
                    "token": token,
                    "expires_in_seconds": int(self.token_expiry.total_seconds()),
                    "token_type": "Bearer"
                }
            )
            
        except Exception as e:
            logger.error(f"Failed to create token: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.SERVER_ERROR,
                message="Failed to create token",
                errors=[str(e)]
            )
    
    def verify_token_clean(self, data: Dict[str, Any]) -> ServiceResult[Dict[str, Any]]:
        """
        Verify and decode JWT token (clean architecture method).
        
        Args:
            data: Request data containing token
            
        Returns:
            ServiceResult containing decoded payload
        """
        try:
            token = data.get("token")
            if not token:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.VALIDATION_ERROR,
                    message="Token is required",
                    errors=["Missing token"]
                )
            
            # Verify the token
            payload = self.verify_token(token)
            
            return ServiceResult(
                success=True,
                status=ServiceResultStatus.SUCCESS,
                message="Token verified successfully",
                data={
                    "valid": True,
                    "payload": payload,
                    "user_id": payload.get("sub")
                }
            )
            
        except TokenError as e:
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.UNAUTHORIZED,
                message=str(e),
                errors=[str(e)]
            )
        except Exception as e:
            logger.error(f"Failed to verify token: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.SERVER_ERROR,
                message="Failed to verify token",
                errors=[str(e)]
            )
    
    def refresh_token_clean(self, data: Dict[str, Any]) -> ServiceResult[Dict[str, Any]]:
        """
        Refresh JWT token (clean architecture method).
        
        Args:
            data: Request data containing current token
            
        Returns:
            ServiceResult containing new token
        """
        try:
            token = data.get("token")
            if not token:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.VALIDATION_ERROR,
                    message="Token is required",
                    errors=["Missing token"]
                )
            
            # Refresh the token
            new_token = self.refresh_token(token)
            
            return ServiceResult(
                success=True,
                status=ServiceResultStatus.SUCCESS,
                message="Token refreshed successfully",
                data={
                    "token": new_token,
                    "expires_in_seconds": int(self.token_expiry.total_seconds()),
                    "token_type": "Bearer"
                }
            )
            
        except TokenError as e:
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.UNAUTHORIZED,
                message=str(e),
                errors=[str(e)]
            )
        except Exception as e:
            logger.error(f"Failed to refresh token: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.SERVER_ERROR,
                message="Failed to refresh token",
                errors=[str(e)]
            )
    
    def get_token_info_clean(self, data: Dict[str, Any]) -> ServiceResult[Dict[str, Any]]:
        """
        Get token information without verifying (clean architecture method).
        
        Args:
            data: Request data containing token
            
        Returns:
            ServiceResult containing token info
        """
        try:
            token = data.get("token")
            if not token:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.VALIDATION_ERROR,
                    message="Token is required",
                    errors=["Missing token"]
                )
            
            # Get token expiry
            expiry = self.get_token_expiry(token)
            
            # Decode without verification to get claims
            try:
                payload = jwt.decode(
                    token,
                    self.secret_key,
                    algorithms=[self.algorithm],
                    options={"verify_exp": False, "verify_signature": False}
                )
            except Exception:
                payload = {}
            
            # Check if expired
            is_expired = False
            if expiry:
                is_expired = expiry < datetime.now(timezone.utc)
            
            return ServiceResult(
                success=True,
                status=ServiceResultStatus.SUCCESS,
                message="Token information retrieved",
                data={
                    "expiry": expiry.isoformat() if expiry else None,
                    "is_expired": is_expired,
                    "user_id": payload.get("sub"),
                    "issued_at": datetime.fromtimestamp(payload["iat"], tz=timezone.utc).isoformat() if payload.get("iat") else None,
                    "claims": {k: v for k, v in payload.items() if k not in ["sub", "iat", "exp"]}
                }
            )
            
        except Exception as e:
            logger.error(f"Failed to get token information: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.SERVER_ERROR,
                message="Failed to get token information",
                errors=[str(e)]
            )


# ============================================================================
# Function-based API (for simpler usage and backward compatibility)
# ============================================================================

def create_access_token(
    data: Dict[str, Any],
    expires_delta: Optional[timedelta] = None
) -> str:
    """
    Create a JWT access token.
    
    Args:
        data: Payload data to encode in the token
        expires_delta: Optional custom expiration time
        
    Returns:
        Encoded JWT token string
    """
    to_encode = data.copy()
    user_id = to_encode.get("sub", "unknown")
    
    # Set expiration
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    
    to_encode.update({
        "exp": expire,
        "iat": datetime.now(timezone.utc),
        "type": "access"
    })
    
    # Encode token
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    
    logger.info(f"Access token created for user: {user_id}, expires at: {expire}")
    return encoded_jwt


def decode_token(token: str) -> Dict[str, Any]:
    """
    Decode and validate a JWT token.
    
    Args:
        token: JWT token string
        
    Returns:
        Decoded token payload
        
    Raises:
        TokenError: If token is invalid or expired
    """
    try:
        # Decode token
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = payload.get("sub", "unknown")
        logger.debug(f"Token decoded successfully for user: {user_id}")
        return payload
        
    except ExpiredSignatureError:
        logger.warning("Token decode failed: Token has expired")
        raise TokenError("Token has expired")
    except JWTInvalidTokenError as e:
        logger.warning(f"Token decode failed: {str(e)}")
        raise TokenError(f"Invalid token: {str(e)}")


def create_access_token_clean(data: Dict[str, Any]) -> ServiceResult[Dict[str, Any]]:
    """
    Create JWT access token using clean architecture.
    Wrapper function that uses TokenService internally.
    
    Args:
        data: Request data containing user info and optional claims
        
    Returns:
        ServiceResult containing the token
    """
    service = TokenService()
    
    # Prepare data for token creation
    token_data = data.copy()
    
    # Handle both 'sub' and 'user_id' for flexibility
    if "sub" in token_data and "user_id" not in token_data:
        token_data["user_id"] = token_data["sub"]
    
    # Extract claims from the main data
    claims = {k: v for k, v in token_data.items() if k not in ["user_id", "sub", "expires_delta_minutes"]}
    
    return service.create_token_clean({
        "user_id": token_data.get("user_id", token_data.get("sub")),
        "claims": claims,
        "expires_delta_minutes": token_data.get("expires_delta_minutes")
    })


def verify_access_token_clean(token: str) -> ServiceResult[Dict[str, Any]]:
    """
    Verify JWT access token using clean architecture.
    
    Args:
        token: JWT token string
        
    Returns:
        ServiceResult containing verification result
    """
    service = TokenService()
    return service.verify_token_clean({"token": token})


# Import additional token helpers for extended functionality
try:
    from .token_helpers import (
        create_refresh_token,
        verify_refresh_token,
        create_password_reset_token,
        verify_password_reset_token,
        create_email_verification_token,
        verify_email_verification_token
    )
except ImportError:
    # Fallback if token_helpers is not available
    pass
