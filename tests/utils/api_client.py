"""
Enhanced API Test Client

Provides a wrapper around httpx AsyncClient with authentication,
response validation, and common testing utilities.
"""

from typing import Optional, Dict, Any, Type
from httpx import AsyncClient, Response
import json
from pydantic import BaseModel


class APITestClient:
    """Enhanced test client for API testing."""
    
    def __init__(self, client: AsyncClient, base_url: str = "/api/v1"):
        self.client = client
        self.base_url = base_url
        self.auth_token: Optional[str] = None
        self.headers: Dict[str, str] = {}
    
    async def authenticate(
        self,
        email: str = "test@example.com",
        password: str = "Test@123"
    ) -> bool:
        """
        Authenticate with the API and store the token.
        
        Args:
            email: User email
            password: User password
            
        Returns:
            True if authentication successful
        """
        response = await self.client.post(
            f"{self.base_url}/auth/login",
            json={"email": email, "password": password}
        )
        
        if response.status_code == 200:
            data = response.json()
            self.auth_token = data.get("access_token")
            self.headers["Authorization"] = f"Bearer {self.auth_token}"
            return True
        
        return False
    
    async def get(
        self,
        url: str,
        params: Optional[Dict] = None,
        expected_status: int = 200,
        **kwargs
    ) -> Response:
        """
        Make GET request with automatic auth and validation.
        
        Args:
            url: Endpoint URL (will be prefixed with base_url if not absolute)
            params: Query parameters
            expected_status: Expected HTTP status code
            **kwargs: Additional arguments for httpx
            
        Returns:
            Response object
            
        Raises:
            AssertionError: If status code doesn't match expected
        """
        if not url.startswith("http"):
            url = f"{self.base_url}{url}" if url.startswith("/") else f"{self.base_url}/{url}"
        
        headers = {**self.headers, **kwargs.pop("headers", {})}
        
        response = await self.client.get(
            url,
            params=params,
            headers=headers,
            **kwargs
        )
        
        assert response.status_code == expected_status, \
            f"Expected status {expected_status}, got {response.status_code}. " \
            f"Response: {response.text}"
        
        return response
    
    async def post(
        self,
        url: str,
        json: Optional[Dict] = None,
        data: Optional[Dict] = None,
        expected_status: int = 201,
        **kwargs
    ) -> Response:
        """
        Make POST request with automatic auth and validation.
        
        Args:
            url: Endpoint URL
            json: JSON payload
            data: Form data
            expected_status: Expected HTTP status code
            **kwargs: Additional arguments for httpx
            
        Returns:
            Response object
        """
        if not url.startswith("http"):
            url = f"{self.base_url}{url}" if url.startswith("/") else f"{self.base_url}/{url}"
        
        headers = {**self.headers, **kwargs.pop("headers", {})}
        
        response = await self.client.post(
            url,
            json=json,
            data=data,
            headers=headers,
            **kwargs
        )
        
        assert response.status_code == expected_status, \
            f"Expected status {expected_status}, got {response.status_code}. " \
            f"Response: {response.text}"
        
        return response
    
    async def put(
        self,
        url: str,
        json: Optional[Dict] = None,
        expected_status: int = 200,
        **kwargs
    ) -> Response:
        """Make PUT request."""
        if not url.startswith("http"):
            url = f"{self.base_url}{url}" if url.startswith("/") else f"{self.base_url}/{url}"
        
        headers = {**self.headers, **kwargs.pop("headers", {})}
        
        response = await self.client.put(
            url,
            json=json,
            headers=headers,
            **kwargs
        )
        
        assert response.status_code == expected_status, \
            f"Expected status {expected_status}, got {response.status_code}. " \
            f"Response: {response.text}"
        
        return response
    
    async def patch(
        self,
        url: str,
        json: Optional[Dict] = None,
        expected_status: int = 200,
        **kwargs
    ) -> Response:
        """Make PATCH request."""
        if not url.startswith("http"):
            url = f"{self.base_url}{url}" if url.startswith("/") else f"{self.base_url}/{url}"
        
        headers = {**self.headers, **kwargs.pop("headers", {})}
        
        response = await self.client.patch(
            url,
            json=json,
            headers=headers,
            **kwargs
        )
        
        assert response.status_code == expected_status, \
            f"Expected status {expected_status}, got {response.status_code}. " \
            f"Response: {response.text}"
        
        return response
    
    async def delete(
        self,
        url: str,
        expected_status: int = 204,
        **kwargs
    ) -> Response:
        """Make DELETE request."""
        if not url.startswith("http"):
            url = f"{self.base_url}{url}" if url.startswith("/") else f"{self.base_url}/{url}"
        
        headers = {**self.headers, **kwargs.pop("headers", {})}
        
        response = await self.client.delete(
            url,
            headers=headers,
            **kwargs
        )
        
        assert response.status_code == expected_status, \
            f"Expected status {expected_status}, got {response.status_code}. " \
            f"Response: {response.text}"
        
        return response
    
    def assert_response_schema(
        self,
        response: Response,
        schema_class: Type[BaseModel]
    ) -> BaseModel:
        """
        Validate response against Pydantic model.
        
        Args:
            response: HTTP response
            schema_class: Pydantic model class
            
        Returns:
            Validated model instance
            
        Raises:
            ValidationError: If response doesn't match schema
        """
        data = response.json()
        return schema_class.model_validate(data)
    
    def assert_error_response(
        self,
        response: Response,
        error_code: str,
        field: Optional[str] = None
    ):
        """
        Assert error response structure.
        
        Args:
            response: HTTP response
            error_code: Expected error code
            field: Optional field that caused the error
        """
        assert response.status_code >= 400, "Expected error response"
        
        data = response.json()
        detail = data.get("detail", {})
        
        if isinstance(detail, str):
            assert error_code in detail, f"Expected error code {error_code} not found"
        else:
            assert detail.get("code") == error_code, \
                f"Expected error code {error_code}, got {detail.get('code')}"
            
            if field:
                assert detail.get("field") == field, \
                    f"Expected error field {field}, got {detail.get('field')}"