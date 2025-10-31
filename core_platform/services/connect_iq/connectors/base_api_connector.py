"""
Base API Connector

Base class for REST API-based integrations with common HTTP client functionality.
"""

from typing import Dict, Any, Optional
import time

import httpx
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type
)

from core_platform.services.connect_iq.core.base_connector import (
    BaseConnector,
    AuthType,
    ConnectorStatus
)
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class APIConnectorError(Exception):
    """Base exception for API connector errors"""
    pass


class APIAuthenticationError(APIConnectorError):
    """Raised when API authentication fails"""
    pass


class APIRequestError(APIConnectorError):
    """Raised when API request fails"""
    pass


class BaseAPIConnector(BaseConnector):
    """
    Base class for REST API-based connectors.
    
    Provides common HTTP client functionality:
    - HTTP methods (GET, POST, PUT, DELETE, PATCH)
    - Authentication header injection
    - Error handling
    - Retry logic
    - Response parsing
    
    Subclasses should implement:
    - connector_name
    - auth_type
    - required_config_keys
    - authenticate()
    - _build_headers() (for auth)
    """
    
    def __init__(
        self,
        config: Dict[str, Any],
        timeout: int = 30
    ):
        """
        Initialize API connector.
        
        Args:
            config: Connector configuration
            timeout: Request timeout in seconds
        """
        super().__init__(config)
        
        self.timeout = timeout
        self.base_url = config.get("base_url", "")
        self._auth_token: Optional[str] = None
    
    @property
    def required_config_keys(self) -> list:
        """Common required config keys for API connectors"""
        return ["base_url"]
    
    def _build_headers(self) -> Dict[str, str]:
        """
        Build HTTP headers with authentication.
        
        Subclasses should override to add authentication headers.
        
        Returns:
            Headers dictionary
        """
        return {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "SynteraIQ-ConnectIQ/1.0"
        }
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type(httpx.HTTPStatusError),
        reraise=True
    )
    async def _request(
        self,
        method: str,
        endpoint: str,
        params: Optional[Dict[str, Any]] = None,
        json_data: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None
    ) -> Dict[str, Any]:
        """
        Make HTTP request to API.
        
        Args:
            method: HTTP method (GET, POST, PUT, DELETE, PATCH)
            endpoint: API endpoint (relative to base_url)
            params: Optional query parameters
            json_data: Optional JSON request body
            headers: Optional additional headers
            
        Returns:
            Response data as dictionary
            
        Raises:
            APIRequestError: On request failures
        """
        # Build full URL
        url = f"{self.base_url.rstrip('/')}/{endpoint.lstrip('/')}"
        
        # Build headers
        request_headers = self._build_headers()
        if headers:
            request_headers.update(headers)
        
        self.logger.debug(f"API request: {method} {url}")
        
        start_time = time.time()
        
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.request(
                    method=method,
                    url=url,
                    params=params,
                    json=json_data,
                    headers=request_headers
                )
                
                response_time = time.time() - start_time
                
                # Raise for 4xx/5xx errors
                response.raise_for_status()
                
                # Parse response
                if response.status_code == 204:  # No Content
                    response_data = {}
                else:
                    response_data = response.json() if response.text else {}
                
                self.logger.debug(
                    f"API response: {response.status_code} ({response_time:.2f}s)"
                )
                
                return response_data
                
        except httpx.HTTPStatusError as e:
            self.logger.error(
                f"API request failed: {e.response.status_code} - {e.response.text}"
            )
            
            if e.response.status_code == 401:
                raise APIAuthenticationError(
                    f"Authentication failed: {e.response.text}"
                )
            else:
                raise APIRequestError(
                    f"API request failed ({e.response.status_code}): {e.response.text}"
                )
                
        except httpx.TimeoutException:
            self.logger.error(f"API request timeout: {method} {url}")
            raise APIRequestError(f"Request timeout after {self.timeout}s")
            
        except Exception as e:
            self.logger.error(f"Unexpected error during API request: {e}")
            raise APIRequestError(f"API request failed: {e}")
    
    async def get(
        self,
        endpoint: str,
        params: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Make GET request.
        
        Args:
            endpoint: API endpoint
            params: Optional query parameters
            
        Returns:
            Response data
        """
        return await self._request("GET", endpoint, params=params)
    
    async def post(
        self,
        endpoint: str,
        json_data: Dict[str, Any],
        params: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Make POST request.
        
        Args:
            endpoint: API endpoint
            json_data: JSON request body
            params: Optional query parameters
            
        Returns:
            Response data
        """
        return await self._request("POST", endpoint, params=params, json_data=json_data)
    
    async def put(
        self,
        endpoint: str,
        json_data: Dict[str, Any],
        params: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Make PUT request.
        
        Args:
            endpoint: API endpoint
            json_data: JSON request body
            params: Optional query parameters
            
        Returns:
            Response data
        """
        return await self._request("PUT", endpoint, params=params, json_data=json_data)
    
    async def patch(
        self,
        endpoint: str,
        json_data: Dict[str, Any],
        params: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Make PATCH request.
        
        Args:
            endpoint: API endpoint
            json_data: JSON request body
            params: Optional query parameters
            
        Returns:
            Response data
        """
        return await self._request("PATCH", endpoint, params=params, json_data=json_data)
    
    async def delete(
        self,
        endpoint: str,
        params: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Make DELETE request.
        
        Args:
            endpoint: API endpoint
            params: Optional query parameters
            
        Returns:
            Response data
        """
        return await self._request("DELETE", endpoint, params=params)
    
    async def test_connection(self) -> Dict[str, Any]:
        """
        Default connection test implementation.
        
        Subclasses can override with service-specific health check endpoint.
        
        Returns:
            Connection test result
        """
        try:
            start_time = time.time()
            
            # Try a basic GET request to base URL or health endpoint
            health_endpoint = self.config.get("health_endpoint", "/health")
            
            try:
                response = await self.get(health_endpoint)
                latency_ms = int((time.time() - start_time) * 1000)
                
                return {
                    "connected": True,
                    "latency_ms": latency_ms,
                    "connector": self.connector_name
                }
            except APIRequestError:
                # Health endpoint might not exist, try root
                response = await self.get("/")
                latency_ms = int((time.time() - start_time) * 1000)
                
                return {
                    "connected": True,
                    "latency_ms": latency_ms,
                    "connector": self.connector_name
                }
                
        except Exception as e:
            return {
                "connected": False,
                "error": str(e),
                "connector": self.connector_name
            }

