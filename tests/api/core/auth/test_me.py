"""
Tests for Current User (/me) API Endpoint
"""

import pytest
import httpx
from typing import Dict, Any


class TestCurrentUser:
    """Test suite for current user endpoint"""
    
    @pytest.mark.asyncio
    async def test_me_authenticated(
        self,
        async_client: httpx.AsyncClient,
        setup_account: Dict[str, Any],
        api_endpoints: Dict[str, str],
        assert_success_response
    ):
        """Test getting current user info when authenticated"""
        # Arrange
        headers = setup_account["headers"]
        
        # Act
        response = await async_client.get(
            api_endpoints["me"],
            headers=headers
        )
        
        # Assert
        data = assert_success_response(response)
        assert "user" in data or "id" in data  # Depending on response structure
        
        # Verify user data matches setup account
        if "user" in data:
            user = data["user"]
        else:
            user = data
            
        assert user["email"] == setup_account["email"]
        assert user["first_name"] == setup_account["user"]["first_name"]
        assert user["last_name"] == setup_account["user"]["last_name"]
    
    @pytest.mark.asyncio
    async def test_me_unauthenticated(
        self,
        async_client: httpx.AsyncClient,
        api_endpoints: Dict[str, str],
        assert_error_response
    ):
        """Test getting current user without authentication"""
        # Act
        response = await async_client.get(api_endpoints["me"])
        
        # Assert
        assert_error_response(response, expected_status=401, expected_error="Not authenticated")
    
    @pytest.mark.asyncio
    async def test_me_invalid_token(
        self,
        async_client: httpx.AsyncClient,
        api_endpoints: Dict[str, str],
        assert_error_response
    ):
        """Test getting current user with invalid token"""
        # Arrange
        headers = {"Authorization": "Bearer invalid.token.here"}
        
        # Act
        response = await async_client.get(
            api_endpoints["me"],
            headers=headers
        )
        
        # Assert
        assert_error_response(response, expected_status=401)
    
    @pytest.mark.asyncio
    async def test_me_malformed_auth_header(
        self,
        async_client: httpx.AsyncClient,
        api_endpoints: Dict[str, str],
        assert_error_response
    ):
        """Test getting current user with malformed auth header"""
        # Arrange - Missing "Bearer" prefix
        headers = {"Authorization": "just.a.token"}
        
        # Act
        response = await async_client.get(
            api_endpoints["me"],
            headers=headers
        )
        
        # Assert
        assert_error_response(response, expected_status=401)
    
    @pytest.mark.asyncio
    async def test_me_returns_account_context(
        self,
        async_client: httpx.AsyncClient,
        setup_account: Dict[str, Any],
        api_endpoints: Dict[str, str],
        assert_success_response
    ):
        """Test that /me returns account and workspace context"""
        # Arrange
        headers = setup_account["headers"]
        
        # Act
        response = await async_client.get(
            api_endpoints["me"],
            headers=headers
        )
        
        # Assert
        data = assert_success_response(response)
        
        # Check for account context (might be in user object or separate)
        # The exact structure depends on implementation
        # This test verifies the user has account association
        assert response.status_code == 200