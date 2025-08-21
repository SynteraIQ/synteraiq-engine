"""Security utilities for password hashing and token generation"""

import secrets
import string
from typing import Optional
from datetime import datetime, timedelta
import bcrypt
import jwt
from jwt.exceptions import InvalidTokenError

from ..config import settings

def hash_password(password: str) -> str:
    """Hash a password using bcrypt"""
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(password.encode('utf-8'), salt)
    return hashed.decode('utf-8')

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a password against its hash"""
    return bcrypt.checkpw(
        plain_password.encode('utf-8'),
        hashed_password.encode('utf-8')
    )

def generate_token(length: int = 32) -> str:
    """Generate a secure random token"""
    return secrets.token_urlsafe(length)

def generate_temp_password(length: int = 12) -> str:
    """Generate a temporary password"""
    # Use a mix of letters, digits, and special characters
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*"
    # Ensure at least one of each type
    password = [
        secrets.choice(string.ascii_lowercase),
        secrets.choice(string.ascii_uppercase),
        secrets.choice(string.digits),
        secrets.choice("!@#$%^&*")
    ]
    # Fill the rest randomly
    for _ in range(length - 4):
        password.append(secrets.choice(alphabet))

    # Shuffle to avoid predictable patterns
    secrets.SystemRandom().shuffle(password)
    return ''.join(password)

def create_jwt_token(
    subject: str,
    token_type: str = "access",
    expires_delta: Optional[timedelta] = None
) -> str:
    """Create a JWT token"""
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(hours=24)

    payload = {
        "sub": subject,
        "type": token_type,
        "exp": expire,
        "iat": datetime.utcnow(),
        "jti": secrets.token_hex(16)  # JWT ID for revocation
    }

    return jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM
    )

def decode_jwt_token(token: str) -> dict:
    """Decode and validate a JWT token"""
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM]
        )
        return payload
    except jwt.ExpiredSignatureError:
        raise InvalidTokenError("Token has expired")
    except jwt.InvalidTokenError as e:
        raise InvalidTokenError(f"Invalid token: {str(e)}")

def create_verification_token(email: str) -> str:
    """Create an email verification token"""
    return create_jwt_token(
        subject=email,
        token_type="email_verification",
        expires_delta=timedelta(hours=48)
    )

def create_reset_token(email: str) -> str:
    """Create a password reset token"""
    return create_jwt_token(
        subject=email,
        token_type="password_reset",
        expires_delta=timedelta(hours=1)
    )
