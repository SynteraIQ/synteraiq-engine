"""
Base Connector - Abstract interface for all integration connectors

Provides common interface for all external service integrations:
- Microsoft 365 (OAuth-based)
- SAP ERP (API key/OAuth)
- AODB (API key)
- Bank APIs (various auth methods)
- WhatsApp Business (API key)
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List
from enum import Enum

from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class AuthType(Enum):
    """Authentication types for connectors"""
    OAUTH2 = "oauth2"
    API_KEY = "api_key"
    BASIC_AUTH = "basic_auth"
    SAML = "saml"
    JWT = "jwt"
    CUSTOM = "custom"


class ConnectorStatus(Enum):
    """Connector status"""
    CONNECTED = "connected"
    DISCONNECTED = "disconnected"
    ERROR = "error"
    AUTHENTICATING = "authenticating"


class BaseConnector(ABC):
    """
    Abstract base class for all integration connectors.
    
    All external service integrations must inherit from this class
    and implement the required methods.
    
    Features:
    - Standardized authentication interface
    - Connection testing
    - Operation execution
    - Webhook handling
    - Error handling
    """
    
    def __init__(self, config: Dict[str, Any]):
        """
        Initialize connector.
        
        Args:
            config: Connector-specific configuration
        """
        self.config = config
        self.logger = get_logger(f"{__name__}.{self.__class__.__name__}")
        self._status = ConnectorStatus.DISCONNECTED
    
    @property
    @abstractmethod
    def connector_name(self) -> str:
        """
        Unique name for this connector.
        
        Returns:
            Connector name (e.g., "sap_erp", "aodb", "bank_api")
        """
        pass
    
    @property
    @abstractmethod
    def auth_type(self) -> AuthType:
        """
        Authentication type used by this connector.
        
        Returns:
            Authentication type
        """
        pass
    
    @property
    @abstractmethod
    def required_config_keys(self) -> List[str]:
        """
        Required configuration keys for this connector.
        
        Returns:
            List of required config keys
            
        Example:
            ["api_key", "base_url", "tenant_id"]
        """
        pass
    
    @property
    def status(self) -> ConnectorStatus:
        """Get current connector status"""
        return self._status
    
    def validate_config(self) -> bool:
        """
        Validate that all required configuration is present.
        
        Returns:
            True if configuration is valid
            
        Raises:
            ValueError: If configuration is invalid
        """
        missing_keys = []
        
        for key in self.required_config_keys:
            if key not in self.config or not self.config[key]:
                missing_keys.append(key)
        
        if missing_keys:
            raise ValueError(
                f"Missing required configuration keys for {self.connector_name}: "
                f"{', '.join(missing_keys)}"
            )
        
        return True
    
    @abstractmethod
    async def authenticate(self, credentials: Optional[Dict[str, Any]] = None) -> bool:
        """
        Authenticate with the external service.
        
        Args:
            credentials: Optional credentials (uses config if not provided)
            
        Returns:
            True if authentication successful
            
        Raises:
            AuthenticationError: If authentication fails
        """
        pass
    
    @abstractmethod
    async def test_connection(self) -> Dict[str, Any]:
        """
        Test connection to the external service.
        
        Returns:
            Connection test result:
            {
                "connected": bool,
                "latency_ms": int,
                "version": str (optional),
                "error": str (optional)
            }
        """
        pass
    
    @abstractmethod
    async def execute_operation(
        self,
        operation: str,
        params: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Execute a connector-specific operation.
        
        Args:
            operation: Operation name (connector-specific)
            params: Operation parameters
            
        Returns:
            Operation result
            
        Example:
            For SAP: operation="get_invoice", params={"invoice_id": "123"}
            For AODB: operation="get_flight_status", params={"flight_number": "AI123"}
        """
        pass
    
    async def handle_webhook(
        self,
        event_type: str,
        payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Handle incoming webhook from external service.
        
        Args:
            event_type: Type of webhook event
            payload: Webhook payload
            
        Returns:
            Processing result
            
        Note:
            Default implementation returns not implemented.
            Override if connector supports webhooks.
        """
        self.logger.warning(
            f"Webhook handling not implemented for {self.connector_name}"
        )
        return {
            "success": False,
            "message": "Webhook handling not implemented"
        }
    
    async def disconnect(self) -> bool:
        """
        Disconnect from the external service.
        
        Cleanup resources, revoke tokens, etc.
        
        Returns:
            True if disconnected successfully
        """
        self._status = ConnectorStatus.DISCONNECTED
        self.logger.info(f"Disconnected from {self.connector_name}")
        return True
    
    def get_capabilities(self) -> List[str]:
        """
        Get list of capabilities/operations supported by this connector.
        
        Returns:
            List of capability names
            
        Example:
            ["read_invoices", "create_purchase_order", "get_customer_data"]
        """
        return []
    
    async def health_check(self) -> Dict[str, Any]:
        """
        Perform health check on the connector.
        
        Returns:
            Health status:
            {
                "healthy": bool,
                "status": str,
                "last_check": datetime,
                "issues": List[str]
            }
        """
        issues = []
        
        # Validate configuration
        try:
            self.validate_config()
        except ValueError as e:
            issues.append(f"Configuration error: {e}")
        
        # Test connection
        try:
            connection_result = await self.test_connection()
            if not connection_result.get("connected"):
                issues.append(f"Connection failed: {connection_result.get('error', 'Unknown error')}")
        except Exception as e:
            issues.append(f"Connection test failed: {e}")
        
        healthy = len(issues) == 0 and self.status == ConnectorStatus.CONNECTED
        
        return {
            "healthy": healthy,
            "status": self.status.value,
            "connector_name": self.connector_name,
            "auth_type": self.auth_type.value,
            "issues": issues
        }

