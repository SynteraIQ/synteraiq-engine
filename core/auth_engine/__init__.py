"""
Auth Engine - Authentication and Authorization Framework

Handles all authentication and authorization concerns for the platform.
"""

from .core import (
    authenticate,
    authorize,
    create_token,
    verify_token,
    get_current_user,
    require_permission,
    require_role
)

__all__ = [
    'authenticate',
    'authorize', 
    'create_token',
    'verify_token',
    'get_current_user',
    'require_permission',
    'require_role'
]