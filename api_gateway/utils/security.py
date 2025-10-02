"""
Security Utilities - Input sanitization, file validation, and security helpers

Production-ready security utilities for the API Gateway.
"""

import re
import hashlib
import secrets
from pathlib import Path
from typing import Any, List, Optional, Set, Tuple
from fastapi import UploadFile, HTTPException, status
import bleach
from api_gateway.constants import (
    MAX_FILE_SIZE,
    ALLOWED_FILE_EXTENSIONS,
    ALLOWED_MIME_TYPES,
    MAX_NAME_LENGTH,
    MAX_DESCRIPTION_LENGTH
)


def sanitize_html(text: str, allowed_tags: Optional[List[str]] = None) -> str:
    """
    Remove potentially harmful HTML/scripts from input text.
    
    Args:
        text: Input text to sanitize
        allowed_tags: List of allowed HTML tags (default: none)
    
    Returns:
        Sanitized text with HTML removed
    
    Example:
        clean_text = sanitize_html(user_input)
    """
    if not text:
        return text
    
    # Default: strip all HTML tags
    if allowed_tags is None:
        allowed_tags = []
    
    # Use bleach to clean the input
    cleaned = bleach.clean(
        text,
        tags=allowed_tags,
        strip=True,
        strip_comments=True
    )
    
    # Additional cleanup: remove multiple spaces/newlines
    cleaned = re.sub(r'\s+', ' ', cleaned).strip()
    
    return cleaned


def sanitize_filename(filename: str) -> str:
    """
    Sanitize a filename to prevent directory traversal and other attacks.
    
    Args:
        filename: Original filename
    
    Returns:
        Safe filename
    
    Example:
        safe_name = sanitize_filename(uploaded_file.filename)
    """
    if not filename:
        return "unnamed"
    
    # Remove path components
    filename = Path(filename).name
    
    # Remove dangerous characters
    # Allow only alphanumeric, dash, underscore, and dot
    filename = re.sub(r'[^\w\-_\.]', '_', filename)
    
    # Remove multiple dots to prevent extension confusion
    filename = re.sub(r'\.+', '.', filename)
    
    # Limit length
    if len(filename) > 255:
        name, ext = filename.rsplit('.', 1) if '.' in filename else (filename, '')
        filename = name[:240] + ('.' + ext if ext else '')
    
    # Ensure it doesn't start with a dot (hidden file)
    if filename.startswith('.'):
        filename = '_' + filename
    
    return filename or "unnamed"


def validate_text_input(
    text: str,
    field_name: str,
    max_length: Optional[int] = None,
    min_length: int = 0,
    allow_html: bool = False,
    required: bool = True
) -> str:
    """
    Validate and sanitize text input.
    
    Args:
        text: Input text
        field_name: Name of field for error messages
        max_length: Maximum allowed length
        min_length: Minimum required length
        allow_html: Whether to allow HTML tags
        required: Whether field is required
    
    Returns:
        Sanitized text
    
    Raises:
        HTTPException: If validation fails
    """
    # Check required
    if required and not text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "message": f"{field_name} is required",
                "code": "FIELD_REQUIRED",
                "field": field_name
            }
        )
    
    if not text:
        return ""
    
    # Sanitize
    if not allow_html:
        text = sanitize_html(text)
    
    # Check length
    if min_length and len(text) < min_length:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "message": f"{field_name} must be at least {min_length} characters",
                "code": "FIELD_TOO_SHORT",
                "field": field_name,
                "min_length": min_length
            }
        )
    
    if max_length and len(text) > max_length:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "message": f"{field_name} must not exceed {max_length} characters",
                "code": "FIELD_TOO_LONG",
                "field": field_name,
                "max_length": max_length
            }
        )
    
    return text


async def validate_file_upload(
    file: UploadFile,
    allowed_extensions: Optional[Set[str]] = None,
    allowed_mime_types: Optional[Set[str]] = None,
    max_size: Optional[int] = None,
    required: bool = False
) -> Optional[UploadFile]:
    """
    Validate uploaded file for security and requirements.
    
    Args:
        file: Uploaded file
        allowed_extensions: Set of allowed file extensions (e.g., {'.pdf', '.docx'})
        allowed_mime_types: Set of allowed MIME types
        max_size: Maximum file size in bytes
        required: Whether file is required
    
    Returns:
        Validated file or None
    
    Raises:
        HTTPException: If validation fails
    """
    # Check if file is provided
    if not file or not file.filename:
        if required:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": "File is required",
                    "code": "FILE_REQUIRED"
                }
            )
        return None
    
    # Use defaults if not specified
    if allowed_extensions is None:
        allowed_extensions = ALLOWED_FILE_EXTENSIONS
    if allowed_mime_types is None:
        allowed_mime_types = ALLOWED_MIME_TYPES
    if max_size is None:
        max_size = MAX_FILE_SIZE
    
    # Sanitize filename
    safe_filename = sanitize_filename(file.filename)
    
    # Check file extension
    file_ext = Path(safe_filename).suffix.lower()
    if file_ext not in allowed_extensions:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "message": f"File type {file_ext} is not allowed",
                "code": "INVALID_FILE_TYPE",
                "allowed_types": list(allowed_extensions)
            }
        )
    
    # Check MIME type
    if file.content_type not in allowed_mime_types:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "message": f"MIME type {file.content_type} is not allowed",
                "code": "INVALID_MIME_TYPE",
                "allowed_types": list(allowed_mime_types)
            }
        )
    
    # Check file size
    # Read a small chunk to check if file exists and get size
    content = await file.read(1024)  # Read first 1KB
    await file.seek(0)  # Reset file pointer
    
    # For actual size check, you might need to read the entire file
    # This is a simplified check
    if hasattr(file, 'size') and file.size > max_size:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "message": f"File size exceeds maximum allowed size of {max_size / 1024 / 1024:.1f}MB",
                "code": "FILE_TOO_LARGE",
                "max_size_mb": max_size / 1024 / 1024
            }
        )
    
    # Additional security checks could be added here:
    # - Virus scanning (integrate with ClamAV)
    # - Content validation (check if PDF is valid, etc.)
    # - Check for embedded scripts in documents
    
    return file


def validate_url(url: str, field_name: str = "URL") -> str:
    """
    Validate and sanitize URL input.
    
    Args:
        url: Input URL
        field_name: Name of field for error messages
    
    Returns:
        Validated URL
    
    Raises:
        HTTPException: If URL is invalid
    """
    if not url:
        return ""
    
    # Basic URL pattern
    url_pattern = re.compile(
        r'^https?://'  # http:// or https://
        r'(?:(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\.)+[A-Z]{2,6}\.?|'  # domain
        r'localhost|'  # localhost
        r'\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})'  # IP
        r'(?::\d+)?'  # optional port
        r'(?:/?|[/?]\S+)$', re.IGNORECASE
    )
    
    if not url_pattern.match(url):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "message": f"Invalid {field_name}",
                "code": "INVALID_URL",
                "field": field_name
            }
        )
    
    return url


def validate_email(email: str) -> str:
    """
    Validate email address format.
    
    Args:
        email: Email address to validate
    
    Returns:
        Validated email (lowercase)
    
    Raises:
        HTTPException: If email is invalid
    """
    if not email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "message": "Email is required",
                "code": "EMAIL_REQUIRED",
                "field": "email"
            }
        )
    
    # Basic email pattern
    email_pattern = re.compile(
        r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    )
    
    email = email.strip().lower()
    
    if not email_pattern.match(email):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "message": "Invalid email format",
                "code": "INVALID_EMAIL",
                "field": "email"
            }
        )
    
    return email


def generate_secure_token(length: int = 32) -> str:
    """
    Generate a cryptographically secure random token.
    
    Args:
        length: Length of token in bytes
    
    Returns:
        Hex string token
    """
    return secrets.token_hex(length)


def hash_password(password: str, salt: Optional[str] = None) -> Tuple[str, str]:
    """
    Hash a password with salt.
    
    Args:
        password: Plain text password
        salt: Optional salt (will generate if not provided)
    
    Returns:
        Tuple of (hashed_password, salt)
    """
    if not salt:
        salt = secrets.token_hex(32)
    
    # Use PBKDF2 for password hashing
    key = hashlib.pbkdf2_hmac(
        'sha256',
        password.encode('utf-8'),
        salt.encode('utf-8'),
        100000  # iterations
    )
    
    return key.hex(), salt


def verify_password(password: str, hashed: str, salt: str) -> bool:
    """
    Verify a password against its hash.
    
    Args:
        password: Plain text password to verify
        hashed: Stored password hash
        salt: Password salt
    
    Returns:
        True if password matches
    """
    new_hash, _ = hash_password(password, salt)
    return new_hash == hashed


def mask_sensitive_data(data: str, visible_chars: int = 4) -> str:
    """
    Mask sensitive data for logging/display.
    
    Args:
        data: Sensitive data to mask
        visible_chars: Number of characters to leave visible
    
    Returns:
        Masked string
    
    Example:
        mask_sensitive_data("secret-key-12345") -> "secr********"
    """
    if not data or len(data) <= visible_chars:
        return "*" * len(data) if data else ""
    
    return data[:visible_chars] + "*" * (len(data) - visible_chars)