"""
Core Platform Services

Business logic layer with proper separation of concerns.
All services use AsyncSession and repositories for data access.
"""

from .base import BaseService, CRUDService
from .account_service import AccountService
from .auth_service import AuthService

__all__ = [
    # Base classes
    "BaseService",
    "CRUDService",
    
    # Core services
    "AccountService",
    "AuthService",
]