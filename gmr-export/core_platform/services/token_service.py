"""
Token Service - JWT token management
"""

import os
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

import jwt
from jwt.exceptions import InvalidTokenError as JWTInvalidTokenError, ExpiredSignatureError

from core_platform.auth.core.exceptions import TokenError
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

