"""
Core API Routers

Essential platform functionality.
"""

from .account import router as account_router
from .auth import router as auth_router
from .workspace import router as workspace_router
from .user import router as user_router
from .role import router as role_router

__all__ = ["account_router", "auth_router", "workspace_router", "user_router", "role_router"]