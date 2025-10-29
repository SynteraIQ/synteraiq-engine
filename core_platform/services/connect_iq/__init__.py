"""
Connect IQ - Unified Integration Platform

Provides centralized integration hub for external services:
- Microsoft 365 (Outlook, OneDrive, Teams, Calendar)
- SAP ERP (future)
- AODB (future)
- Bank APIs (future)
"""

from .core.token_manager import TokenManager
from .core.integration_manager import IntegrationManager

__all__ = [
    "TokenManager",
    "IntegrationManager",
]

