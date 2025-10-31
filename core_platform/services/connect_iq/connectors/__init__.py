"""
Integration Connectors

Connector implementations for various external services:
- SAP ERP (stub - future implementation)
- AODB (stub - future implementation)
- Bank APIs (stub - future implementation)
- WhatsApp Business (future)
"""

from .base_api_connector import (
    BaseAPIConnector,
    APIConnectorError,
    APIAuthenticationError,
    APIRequestError
)
from .sap_connector import SAPConnector
from .aodb_connector import AODBConnector
from .bank_api_connector import BankAPIConnector

__all__ = [
    "BaseAPIConnector",
    "APIConnectorError",
    "APIAuthenticationError",
    "APIRequestError",
    "SAPConnector",
    "AODBConnector",
    "BankAPIConnector",
]

