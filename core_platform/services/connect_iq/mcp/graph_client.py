"""
Microsoft Graph API Client

Low-level HTTP client for Microsoft Graph API calls with:
- Automatic token management
- Error handling and retries
- Response parsing
- Rate limiting handling
"""

from typing import Optional, Dict, Any, List
from uuid import UUID
import time

import httpx
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type
)

from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class GraphAPIError(Exception):
    """Base exception for Graph API errors"""
    pass


class GraphAPIUnauthorizedError(GraphAPIError):
    """Raised when API call returns 401 Unauthorized"""
    pass


class GraphAPIForbiddenError(GraphAPIError):
    """Raised when API call returns 403 Forbidden (insufficient permissions)"""
    pass


class GraphAPINotFoundError(GraphAPIError):
    """Raised when API call returns 404 Not Found"""
    pass


class GraphAPIRateLimitError(GraphAPIError):
    """Raised when API call returns 429 Too Many Requests"""
    pass


class GraphAPIServerError(GraphAPIError):
    """Raised when API call returns 5xx Server Error"""
    pass


class GraphClient:
    """
    Microsoft Graph API HTTP client.
    
    Handles low-level HTTP communication with Microsoft Graph API.
    
    Features:
    - Automatic Bearer token injection
    - Error handling with specific exceptions
    - Retry logic for transient errors
    - Rate limit handling (429 responses)
    - Request/response logging
    """
    
    GRAPH_API_BASE_URL = "https://graph.microsoft.com/v1.0"
    
    def __init__(self, timeout: int = 30):
        """
        Initialize Graph API client.
        
        Args:
            timeout: Request timeout in seconds
        """
        self.timeout = timeout
        self.base_url = self.GRAPH_API_BASE_URL
    
    def _build_headers(
        self,
        access_token: str,
        additional_headers: Optional[Dict[str, str]] = None
    ) -> Dict[str, str]:
        """
        Build request headers with Bearer token.
        
        Args:
            access_token: OAuth access token
            additional_headers: Optional additional headers
            
        Returns:
            Headers dictionary
        """
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        
        if additional_headers:
            headers.update(additional_headers)
        
        return headers
    
    def _handle_error_response(
        self,
        response: httpx.Response
    ) -> None:
        """
        Handle error responses from Graph API.
        
        Args:
            response: HTTP response
            
        Raises:
            GraphAPIError: Specific error based on status code
        """
        status_code = response.status_code
        
        # Try to parse error details
        try:
            error_data = response.json()
            error_message = error_data.get("error", {}).get("message", response.text)
            error_code = error_data.get("error", {}).get("code", "unknown")
        except Exception:
            error_message = response.text or f"HTTP {status_code}"
            error_code = "unknown"
        
        # Log error
        logger.error(
            f"Graph API error: {status_code} - {error_code}: {error_message}"
        )
        
        # Raise specific exception based on status code
        if status_code == 401:
            raise GraphAPIUnauthorizedError(
                f"Unauthorized: {error_message}. Token may be expired or invalid."
            )
        elif status_code == 403:
            raise GraphAPIForbiddenError(
                f"Forbidden: {error_message}. Check permissions/scopes."
            )
        elif status_code == 404:
            raise GraphAPINotFoundError(
                f"Not found: {error_message}"
            )
        elif status_code == 429:
            # Rate limit - extract retry-after header
            retry_after = response.headers.get("Retry-After", "60")
            raise GraphAPIRateLimitError(
                f"Rate limit exceeded. Retry after {retry_after} seconds."
            )
        elif status_code >= 500:
            raise GraphAPIServerError(
                f"Server error: {error_message}"
            )
        else:
            raise GraphAPIError(
                f"Graph API error ({status_code}): {error_message}"
            )
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((GraphAPIServerError, GraphAPIRateLimitError)),
        reraise=True
    )
    async def request(
        self,
        method: str,
        endpoint: str,
        access_token: str,
        params: Optional[Dict[str, Any]] = None,
        json_data: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """
        Make HTTP request to Microsoft Graph API.
        
        Args:
            method: HTTP method (GET, POST, PUT, DELETE, PATCH)
            endpoint: API endpoint (e.g., "/me/messages")
            access_token: OAuth access token
            params: Optional query parameters
            json_data: Optional JSON request body
            headers: Optional additional headers
            
        Returns:
            Response data as dictionary
            
        Raises:
            GraphAPIError: On API errors
        """
        # Build full URL
        url = f"{self.base_url}{endpoint}"
        
        # Build headers
        request_headers = self._build_headers(access_token, headers)
        
        # Log request
        logger.debug(
            f"Graph API request: {method} {endpoint} "
            f"(params: {params is not None}, json: {json_data is not None})"
        )
        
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
                
                # Check for errors
                if response.status_code >= 400:
                    self._handle_error_response(response)
                
                # Parse response
                if response.status_code == 204:  # No Content
                    response_data = {}
                else:
                    response_data = response.json() if response.text else {}
                
                logger.debug(
                    f"Graph API response: {response.status_code} "
                    f"({response_time:.2f}s)"
                )
                
                return response_data
                
        except httpx.TimeoutException:
            logger.error(f"Graph API request timeout: {method} {endpoint}")
            raise GraphAPIError(f"Request timeout after {self.timeout}s")
        except httpx.HTTPError as e:
            logger.error(f"HTTP error during Graph API request: {e}")
            raise GraphAPIError(f"HTTP error: {e}")
    
    async def get(
        self,
        endpoint: str,
        access_token: str,
        params: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Make GET request to Graph API.
        
        Args:
            endpoint: API endpoint
            access_token: OAuth access token
            params: Optional query parameters
            
        Returns:
            Response data
        """
        return await self.request("GET", endpoint, access_token, params=params)
    
    async def post(
        self,
        endpoint: str,
        access_token: str,
        json_data: Dict[str, Any],
        params: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Make POST request to Graph API.
        
        Args:
            endpoint: API endpoint
            access_token: OAuth access token
            json_data: JSON request body
            params: Optional query parameters
            
        Returns:
            Response data
        """
        return await self.request(
            "POST",
            endpoint,
            access_token,
            params=params,
            json_data=json_data
        )
    
    async def put(
        self,
        endpoint: str,
        access_token: str,
        json_data: Dict[str, Any],
        params: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Make PUT request to Graph API.
        
        Args:
            endpoint: API endpoint
            access_token: OAuth access token
            json_data: JSON request body
            params: Optional query parameters
            
        Returns:
            Response data
        """
        return await self.request(
            "PUT",
            endpoint,
            access_token,
            params=params,
            json_data=json_data
        )
    
    async def patch(
        self,
        endpoint: str,
        access_token: str,
        json_data: Dict[str, Any],
        params: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Make PATCH request to Graph API.
        
        Args:
            endpoint: API endpoint
            access_token: OAuth access token
            json_data: JSON request body
            params: Optional query parameters
            
        Returns:
            Response data
        """
        return await self.request(
            "PATCH",
            endpoint,
            access_token,
            params=params,
            json_data=json_data
        )
    
    async def delete(
        self,
        endpoint: str,
        access_token: str,
        params: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Make DELETE request to Graph API.
        
        Args:
            endpoint: API endpoint
            access_token: OAuth access token
            params: Optional query parameters
            
        Returns:
            Response data
        """
        return await self.request("DELETE", endpoint, access_token, params=params)

