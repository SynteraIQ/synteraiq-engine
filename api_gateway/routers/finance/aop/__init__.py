"""
AOP (Annual Operating Plan) Routers

This module contains all API routers related to AOP functionality:
- Project management
- Budget allocation
- File uploads and imports
"""

from .aop_project_router import router as aop_project_router
from .aop_upload_router import router as aop_upload_router

__all__ = [
    "aop_project_router",
    "aop_upload_router"
]