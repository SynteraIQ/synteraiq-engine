"""
Admin Routers

Administrative endpoints requiring elevated permissions.
"""

from .feature_flags import router as feature_flags_router

__all__ = [
    "feature_flags_router",
]

