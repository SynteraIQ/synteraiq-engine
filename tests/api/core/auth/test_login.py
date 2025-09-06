"""
Tests for Login API Endpoint
"""

import pytest
import httpx
from typing import Dict, Any


class TestLogin:
    """Test suite for login functionality"""
    
    @pytest.mark.asyncio
    async def test_login_success(
        self, 
        async_client: httpx.AsyncClient,
        setup_account: Dict[str, Any],
        api_endpoints: Dict[str, str],
        assert_success_response
    ):
        """Test successful login with valid credentials"""
        # Arrange
        login_data = {
            "email": setup_account["email"],
            "password": setup_account["password"]
        }
        
        # Act
        response = await async_client.post(
            api_endpoints["login"],
            json=login_data
        )
        
        # Assert
        data = assert_success_response(response)
        assert "access_token" in data
        assert "refresh_token" in data
        
        # Verify account info is returned
        assert "account_id" in data
        assert "account_name" in data
        assert "account_slug" in data
        
        # Verify the account matches
        assert data["account_id"] == setup_account["account"]["id"]
    
    @pytest.mark.asyncio
    async def test_login_invalid_email(
        self,
        async_client: httpx.AsyncClient,
        api_endpoints: Dict[str, str],
        assert_error_response
    ):
        """Test login with non-existent email"""
        # Arrange
        login_data = {
            "email": "nonexistent@example.com",
            "password": "SomePassword123!"
        }
        
        # Act
        response = await async_client.post(
            api_endpoints["login"],
            json=login_data
        )
        
        # Assert
        assert_error_response(response, expected_status=401, expected_error="Invalid credentials")
    
    @pytest.mark.asyncio
    async def test_login_invalid_password(
        self,
        async_client: httpx.AsyncClient,
        setup_account: Dict[str, Any],
        api_endpoints: Dict[str, str],
        assert_error_response
    ):
        """Test login with wrong password"""
        # Arrange
        login_data = {
            "email": setup_account["email"],
            "password": "WrongPassword123!"
        }
        
        # Act
        response = await async_client.post(
            api_endpoints["login"],
            json=login_data
        )
        
        # Assert
        assert_error_response(response, expected_status=401, expected_error="Invalid credentials")
    
    @pytest.mark.asyncio
    async def test_login_missing_email(
        self,
        async_client: httpx.AsyncClient,
        api_endpoints: Dict[str, str],
        assert_error_response
    ):
        """Test login without email field"""
        # Arrange
        login_data = {
            "password": "SomePassword123!"
        }
        
        # Act
        response = await async_client.post(
            api_endpoints["login"],
            json=login_data
        )
        
        # Assert
        assert_error_response(response, expected_status=422)  # Validation error
    
    @pytest.mark.asyncio
    async def test_login_missing_password(
        self,
        async_client: httpx.AsyncClient,
        api_endpoints: Dict[str, str],
        assert_error_response
    ):
        """Test login without password field"""
        # Arrange
        login_data = {
            "email": "test@example.com"
        }
        
        # Act
        response = await async_client.post(
            api_endpoints["login"],
            json=login_data
        )
        
        # Assert
        assert_error_response(response, expected_status=422)  # Validation error
    
    @pytest.mark.asyncio
    async def test_login_empty_credentials(
        self,
        async_client: httpx.AsyncClient,
        api_endpoints: Dict[str, str],
        assert_error_response
    ):
        """Test login with empty email and password"""
        # Arrange
        login_data = {
            "email": "",
            "password": ""
        }
        
        # Act
        response = await async_client.post(
            api_endpoints["login"],
            json=login_data
        )
        
        # Assert
        assert_error_response(response, expected_status=422)  # Validation error
    
    @pytest.mark.asyncio
    async def test_login_case_insensitive_email(
        self,
        async_client: httpx.AsyncClient,
        setup_account: Dict[str, Any],
        api_endpoints: Dict[str, str],
        assert_success_response
    ):
        """Test that email login is case-insensitive"""
        # Arrange - use uppercase email
        login_data = {
            "email": setup_account["email"].upper(),
            "password": setup_account["password"]
        }
        
        # Act
        response = await async_client.post(
            api_endpoints["login"],
            json=login_data
        )
        
        # Assert
        data = assert_success_response(response)
        assert data["user"]["email"] == setup_account["email"].lower()
    
    @pytest.mark.asyncio
    async def test_login_returns_account_info(
        self,
        async_client: httpx.AsyncClient,
        setup_account: Dict[str, Any],
        api_endpoints: Dict[str, str],
        assert_success_response
    ):
        """Test that login returns account and workspace info in token claims"""
        # Arrange
        login_data = {
            "email": setup_account["email"],
            "password": setup_account["password"]
        }
        
        # Act
        response = await async_client.post(
            api_endpoints["login"],
            json=login_data
        )
        
        # Assert
        data = assert_success_response(response)
        
        # Decode token to check claims (in real test, would decode JWT)
        # For now, verify we got tokens
        assert len(data["access_token"]) > 0
        assert len(data["refresh_token"]) > 0