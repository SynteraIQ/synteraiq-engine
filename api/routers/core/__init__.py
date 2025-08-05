"""
Core API Routers

Essential functionality for the platform
"""

from .accounts import router as accounts_router
from .auth import router as auth_router
from .health import router as health_router
from .public import router as public_router

__all__ = ["auth_router", "accounts_router", "public_router", "health_router"]
