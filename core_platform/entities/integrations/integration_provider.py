"""
IntegrationProvider entity - External service providers.
"""

from sqlalchemy import Column, String, JSON
from sqlalchemy.dialects.postgresql import UUID, JSONB
from core_platform.entities.base import BaseEntity


class IntegrationProvider(BaseEntity):
    """
    External service providers (Microsoft 365, SAP, AODB, etc.)
    
    This entity represents third-party services that can be integrated
    with SynteraIQ platform.
    
    Attributes:
        name: Unique identifier for provider (e.g., "microsoft_365", "sap_erp")
        display_name: Human-readable name (e.g., "Microsoft 365")
        provider_type: Type of authentication (oauth2, api_key, saml)
        status: Provider status (active, inactive, maintenance)
        config: Provider-specific configuration (JSONB)
        capabilities: List of available services (JSONB array)
    """
    
    __tablename__ = "integration_providers"
    
    # Provider identification
    name = Column(String(100), nullable=False, unique=True, index=True)
    display_name = Column(String(255), nullable=False)
    
    # Provider configuration
    provider_type = Column(String(50), nullable=False, default="oauth2")  # oauth2, api_key, saml
    status = Column(String(50), nullable=False, default="active")  # active, inactive, maintenance
    
    # Provider-specific settings
    config = Column(JSONB, nullable=False, default=dict)
    # Example: {"authority": "https://login.microsoftonline.com", "api_base": "https://graph.microsoft.com"}
    
    # Available capabilities/services
    capabilities = Column(JSONB, nullable=False, default=list)
    # Example: ["outlook", "onedrive", "teams", "calendar"]
    
    def __repr__(self) -> str:
        return f"<IntegrationProvider(name='{self.name}', display_name='{self.display_name}')>"

