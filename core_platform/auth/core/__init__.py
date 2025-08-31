"""
Auth Engine Core - Core authentication and authorization components
"""

# Avoid circular imports - these will be imported when needed
# from ...services.auth_service import AuthService
# from ...services.token_service import TokenService
from typing import Optional
from core_platform.exceptions import (
    AuthEngineError,
    AuthenticationError,
    AuthorizationError,
    TokenError,
    PermissionError
)

# Create singleton instances - commented out to avoid circular imports
# _auth_service = AuthService()
# _token_service = TokenService()


# # Public API
# def authenticate(username: str, password: str):
#     """Authenticate user and return token"""
#     return _auth_service.authenticate(username, password)


# def authorize(token: str, resource: str, action: str) -> bool:
#     """Check if token has permission for resource/action"""
#     return _auth_service.authorize(token, resource, action)


# def create_token(user_id: str, claims: Optional[dict] = None):
#     """Create JWT token"""
#     return _token_service.create_token(user_id, claims)


# def verify_token(token: str):
#     """Verify and decode JWT token"""
#     return _token_service.verify_token(token)


# def get_current_user(token: str):
#     """Get current user from token"""
#     return _auth_service.get_current_user(token)


__all__ = [
    # "AuthService",
    # "TokenService",
    "AuthEngineError",
    "AuthenticationError", 
    "AuthorizationError",
    "TokenError",
    "PermissionError",
    # "authenticate",
    # "authorize",
    # "create_token",
    # "verify_token",
    # "get_current_user",
]
