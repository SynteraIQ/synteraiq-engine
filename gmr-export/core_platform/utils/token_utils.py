"""
Token Utilities

Pure functions for JWT token creation and verification.
Used for authentication, password reset, email verification, etc.
"""

import jwt
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from core_platform.config import settings


def create_refresh_token(
    user_id: str,
    email: str,
    username: str,
    roles: List[Any] = None
) -> str:
    """
    Create a refresh token with longer expiration.

    Pure function - just encodes JWT.

    Args:
        user_id: User's UUID
        email: User's email
        username: User's username
        roles: List of user roles

    Returns:
        JWT refresh token
    """
    payload = {
        "sub": user_id,
        "email": email,
        "username": username,
        "roles": roles or [],
        "exp": datetime.now(timezone.utc) + timedelta(days=7),  # 7 days
        "iat": datetime.now(timezone.utc),
        "type": "refresh",
        "jti": secrets.token_hex(16)  # JWT ID for tracking
    }

    return jwt.encode(
        payload,
        settings.SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM
    )


def verify_refresh_token(token: str) -> Optional[Dict[str, Any]]:
    """
    Verify and decode a refresh token.

    Pure function - just decodes JWT.

    Args:
        token: JWT refresh token

    Returns:
        Token payload if valid, None otherwise
    """
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM]
        )

        # Check if it's a refresh token
        if payload.get("type") != "refresh":
            return None

        return payload

    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError:
        return None
    except Exception:
        return None


def create_password_reset_token(user_id: str, email: str) -> str:
    """
    Create a password reset token.

    Pure function - just encodes JWT.

    Args:
        user_id: User's UUID
        email: User's email

    Returns:
        JWT password reset token
    """
    payload = {
        "sub": user_id,
        "email": email,
        "exp": datetime.now(timezone.utc) + timedelta(hours=1),  # 1 hour
        "iat": datetime.now(timezone.utc),
        "type": "password_reset",
        "jti": secrets.token_hex(16)
    }

    return jwt.encode(
        payload,
        settings.SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM
    )


def verify_password_reset_token(token: str) -> Optional[Dict[str, Any]]:
    """
    Verify and decode a password reset token.

    Pure function - just decodes JWT.

    Args:
        token: JWT password reset token

    Returns:
        Token payload if valid, None otherwise
    """
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM]
        )

        # Check if it's a password reset token
        if payload.get("type") != "password_reset":
            return None

        return payload

    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError:
        return None
    except Exception:
        return None


def create_email_verification_token(user_id: str, email: str) -> str:
    """
    Create an email verification token.

    Pure function - just encodes JWT.

    Args:
        user_id: User's UUID
        email: User's email

    Returns:
        JWT email verification token
    """
    payload = {
        "sub": user_id,
        "email": email,
        "exp": datetime.now(timezone.utc) + timedelta(days=3),  # 3 days
        "iat": datetime.now(timezone.utc),
        "type": "email_verification",
        "jti": secrets.token_hex(16)
    }

    return jwt.encode(
        payload,
        settings.SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM
    )


def verify_email_verification_token(token: str) -> Optional[Dict[str, Any]]:
    """
    Verify and decode an email verification token.

    Pure function - just decodes JWT.

    Args:
        token: JWT email verification token

    Returns:
        Token payload if valid, None otherwise
    """
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM]
        )

        # Check if it's an email verification token
        if payload.get("type") != "email_verification":
            return None

        return payload

    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError:
        return None
    except Exception:
        return None

