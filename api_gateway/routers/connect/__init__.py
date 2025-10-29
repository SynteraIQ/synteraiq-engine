"""
Connect IQ API Routers

API endpoints for Connect IQ integration platform:
- Integration management (connect, disconnect, list)
- Microsoft 365 integration endpoints
- OAuth flows and callbacks
"""

from .integrations import router as integrations_router

__all__ = [
    "integrations_router",
]

