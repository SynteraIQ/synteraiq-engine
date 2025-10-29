"""
Connect IQ - Unified Integration Platform

Provides centralized integration hub for external services:
- Microsoft 365 (Outlook, OneDrive, Teams, Calendar)
- SAP ERP (future)
- AODB (future)
- Bank APIs (future)
"""

from .core.token_manager import TokenManager
from .core.integration_manager import (
    IntegrationManager,
    IntegrationManagerError,
    IntegrationNotFoundError,
    ProviderNotFoundError,
    IntegrationAlreadyExistsError
)
from .core.base_connector import BaseConnector, AuthType, ConnectorStatus
from .mcp.mcp_wrapper import MCPWrapper

__all__ = [
    "TokenManager",
    "IntegrationManager",
    "IntegrationManagerError",
    "IntegrationNotFoundError",
    "ProviderNotFoundError",
    "IntegrationAlreadyExistsError",
    "BaseConnector",
    "AuthType",
    "ConnectorStatus",
    "MCPWrapper",
]

