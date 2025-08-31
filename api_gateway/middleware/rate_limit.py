"""
Rate Limiting Middleware - Production-ready rate limiting

Implements tiered rate limiting based on endpoint sensitivity.
"""

from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from fastapi import Request, HTTPException
from typing import Any
from api_gateway.constants import (
    RATE_LIMIT_DEFAULT,
    RATE_LIMIT_AUTH,
    RATE_LIMIT_CREATE,
    RATE_LIMIT_UPLOAD,
    RATE_LIMIT_EXPORT
)


def get_real_ip(request: Request) -> str:
    """
    Get the real client IP, considering proxy headers.
    
    Args:
        request: FastAPI request object
        
    Returns:
        Client IP address
    """
    # Check for proxy headers first
    forwarded_for = request.headers.get("X-Forwarded-For")
    if forwarded_for:
        # Take the first IP in the chain
        return forwarded_for.split(",")[0].strip()
    
    # Check X-Real-IP header
    real_ip = request.headers.get("X-Real-IP")
    if real_ip:
        return real_ip
    
    # Fall back to direct client IP
    return get_remote_address(request)


# Create limiter instance with custom key function
limiter = Limiter(
    key_func=get_real_ip,
    default_limits=[RATE_LIMIT_DEFAULT],
    headers_enabled=False,  # Disable rate limit headers to avoid Response dependency
    swallow_errors=False,  # Don't swallow errors in production
    storage_uri="memory://",  # Use in-memory storage (Redis recommended for production)
)


def rate_limit_handler(request: Request, exc: RateLimitExceeded) -> None:
    """
    Custom handler for rate limit exceeded errors.
    
    Args:
        request: FastAPI request
        exc: Rate limit exception
        
    Returns:
        JSON response with rate limit information
    """
    response = {
        "error": "Rate limit exceeded",
        "message": f"Too many requests. {exc.detail}",
        "code": "RATE_LIMIT_EXCEEDED"
    }
    
    # Add retry-after header if available
    if hasattr(exc, 'retry_after'):
        response["retry_after"] = exc.retry_after
    
    raise HTTPException(status_code=429, detail=response)


# Export decorators for different rate limit tiers
auth_limit = limiter.limit(RATE_LIMIT_AUTH)
create_limit = limiter.limit(RATE_LIMIT_CREATE)
upload_limit = limiter.limit(RATE_LIMIT_UPLOAD)
export_limit = limiter.limit(RATE_LIMIT_EXPORT)


def get_limiter() -> Any:
    """Get the limiter instance for app integration."""
    return limiter