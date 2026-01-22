"""
Auth Engine Exceptions
"""


class AuthEngineError(Exception):
    """Base exception for auth engine"""

    pass


class AuthenticationError(AuthEngineError):
    """Raised when authentication fails"""

    pass


class AuthorizationError(AuthEngineError):
    """Raised when authorization fails"""

    pass


class TokenError(AuthEngineError):
    """Raised when token operations fail"""

    pass


class PermissionError(AuthEngineError):
    """Raised when permission check fails"""

    pass
