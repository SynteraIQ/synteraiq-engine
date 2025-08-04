"""
Core API Routers

Essential functionality for the platform
"""

from .auth import router as auth_router
from .accounts import router as accounts_router
from .public import router as public_router
from .approvals import router as approvals_router
from .schema_management import router as schema_management_router
from .health import router as health_router

__all__ = [
    "auth_router",
    "accounts_router",
    "public_router", 
    "approvals_router",
    "schema_management_router",
    "health_router"
]