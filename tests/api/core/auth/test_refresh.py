"""
Tests for Token Refresh API Endpoint
"""

import pytest
import httpx
from typing import Dict, Any
import asyncio


class TestRefreshToken:
    """Test suite for token refresh functionality"""
    
    @pytest.mark.asyncio
    async def test_refresh_token_success(
        self,
        async_client: httpx.AsyncClient,
        setup_account: Dict[str, Any],
        api_endpoints: Dict[str, str],
        assert_success_response
    ):
        """Test successful token refresh with valid refresh token"""
        # First login to get tokens
        login_data = {
            "email": setup_account["email"],
            "password": setup_account["password"]
        }
        
        login_response = await async_client.post(
            api_endpoints["login"],
            json=login_data
        )
        
        login_result = assert_success_response(login_response)
        refresh_token = login_result["refresh_token"]
        
        # Wait a moment to ensure new token has different timestamp
        await asyncio.sleep(0.1)
        
        # Now refresh the token
        refresh_data = {
            "refresh_token": refresh_token
        }
        
        response = await async_client.post(
            api_endpoints["refresh"],
            json=refresh_data
        )
        
        # Assert
        data = assert_success_response(response)
        assert "access_token" in data
        assert "refresh_token" in data
        
        # New tokens should be different from original
        assert data["access_token"] != login_result["access_token"]
    
    @pytest.mark.asyncio
    async def test_refresh_token_invalid(
        self,
        async_client: httpx.AsyncClient,
        api_endpoints: Dict[str, str],
        assert_error_response
    ):
        """Test refresh with invalid refresh token"""
        # Arrange
        refresh_data = {
            "refresh_token": "invalid.refresh.token"
        }
        
        # Act
        response = await async_client.post(
            api_endpoints["refresh"],
            json=refresh_data
        )
        
        # Assert
        assert_error_response(response, expected_status=401, expected_error="Invalid")
    
    @pytest.mark.asyncio
    async def test_refresh_token_missing(
        self,
        async_client: httpx.AsyncClient,
        api_endpoints: Dict[str, str],
        assert_error_response
    ):
        """Test refresh without providing refresh token"""
        # Arrange
        refresh_data = {}
        
        # Act
        response = await async_client.post(
            api_endpoints["refresh"],
            json=refresh_data
        )
        
        # Assert
        assert_error_response(response, expected_status=422)  # Validation error
    
    @pytest.mark.asyncio
    async def test_refresh_token_expired(
        self,
        async_client: httpx.AsyncClient,
        api_endpoints: Dict[str, str],
        assert_error_response
    ):
        """Test refresh with expired refresh token (if possible to test)"""
        # This would require a way to generate an expired token
        # For now, we'll use a malformed token
        
        # Arrange - Create a token that looks valid but is expired/invalid
        refresh_data = {
            "refresh_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIiwibmFtZSI6IkpvaG4gRG9lIiwiaWF0IjoxNTE2MjM5MDIyLCJleHAiOjB9.invalid"
        }
        
        # Act
        response = await async_client.post(
            api_endpoints["refresh"],
            json=refresh_data
        )
        
        # Assert
        assert_error_response(response, expected_status=401)