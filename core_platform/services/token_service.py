"""
Token Service - JWT token management
"""

import os
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

import jwt
from jwt.exceptions import InvalidTokenError as JWTInvalidTokenError, ExpiredSignatureError

from core_platform.auth.exceptions import TokenError

# Configuration
SECRET_KEY = os.getenv("SECRET_KEY", "your-secret-key-min-32-chars-change-in-production")
ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))


class TokenService:
    """JWT Token management service"""

    def __init__(self, secret_key: str = None, algorithm: str = "HS256"):
        self.secret_key = secret_key or "your-secret-key"  # Should come from config
        self.algorithm = algorithm
        self.token_expiry = timedelta(hours=24)  # Default 24 hours

    def create_token(self, user_id: str, claims: Dict[str, Any] = None) -> str:
        """
        Create JWT token with user_id and additional claims
        """
        payload = {
            "sub": user_id,  # Subject (user ID)
            "iat": datetime.utcnow(),  # Issued at
            "exp": datetime.utcnow() + self.token_expiry,  # Expiration
        }

        # Add additional claims
        if claims:
            payload.update(claims)

        # Create token
        token = jwt.encode(payload, self.secret_key, algorithm=self.algorithm)

        return token

    def verify_token(self, token: str) -> Dict[str, Any]:
        """
        Verify and decode JWT token
        Returns payload if valid
        """
        try:
            # Decode token
            payload = jwt.decode(token, self.secret_key, algorithms=[self.algorithm])

            return payload

        except jwt.ExpiredSignatureError:
            raise TokenError("Token has expired")
        except JWTInvalidTokenError as e:
            raise TokenError(f"Invalid token: {str(e)}")

    def refresh_token(self, token: str) -> str:
        """
        Refresh token by creating new one with same claims
        """
        # Verify current token
        payload = self.verify_token(token)

        # Remove old timestamps
        payload.pop("iat", None)
        payload.pop("exp", None)

        # Extract user_id
        user_id = payload.pop("sub")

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
                return datetime.fromtimestamp(exp)

            return None

        except Exception:
            return None


# ============================================================================
# Function-based API (for simpler usage)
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
        return payload
        
    except ExpiredSignatureError:
        raise TokenError("Token has expired")
    except JWTInvalidTokenError as e:
        raise TokenError(f"Invalid token: {str(e)}")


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
