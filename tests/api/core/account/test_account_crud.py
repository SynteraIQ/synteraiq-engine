"""
Tests for Account CRUD Operations
"""

import pytest
import httpx
from typing import Dict, Any


class TestAccountCRUD:
    """Test suite for account CRUD operations"""
    
    @pytest.mark.asyncio
    async def test_get_current_account(
        self,
        async_client: httpx.AsyncClient,
        setup_account: Dict[str, Any],
        api_endpoints: Dict[str, str],
        assert_success_response
    ):
        """Test getting current account details"""
        # Arrange
        headers = setup_account["headers"]
        
        # Act
        response = await async_client.get(
            api_endpoints["current_account"],
            headers=headers
        )
        
        # Assert
        data = assert_success_response(response)
        account = data.get("data") or data.get("account") or data
        
        assert account["id"] == setup_account["account"]["id"]
        assert account["status"] == "active"
        assert "name" in account
        assert "slug" in account
        assert "created_at" in account
        assert "updated_at" in account
    
    @pytest.mark.asyncio
    async def test_get_current_account_unauthenticated(
        self,
        async_client: httpx.AsyncClient,
        api_endpoints: Dict[str, str],
        assert_error_response
    ):
        """Test getting current account without authentication"""
        # Act
        response = await async_client.get(api_endpoints["current_account"])
        
        # Assert
        assert_error_response(response, expected_status=401)
    
    @pytest.mark.asyncio
    async def test_update_current_account(
        self,
        async_client: httpx.AsyncClient,
        setup_account: Dict[str, Any],
        api_endpoints: Dict[str, str],
        assert_success_response
    ):
        """Test updating current account name"""
        # Arrange
        headers = setup_account["headers"]
        update_data = {
            "name": "Updated Company Name"
        }
        
        # Act
        response = await async_client.patch(
            api_endpoints["update_account"],
            json=update_data,
            headers=headers
        )
        
        # Assert
        data = assert_success_response(response)
        account = data.get("data") or data.get("account") or data
        
        # Verify the name was updated
        assert account["name"] == "Updated Company Name"
        
        # Verify other fields remain unchanged
        assert account["id"] == setup_account["account"]["id"]
        assert account["slug"] == setup_account["account"]["slug"]
    
    @pytest.mark.asyncio
    async def test_update_account_empty_request(
        self,
        async_client: httpx.AsyncClient,
        setup_account: Dict[str, Any],
        api_endpoints: Dict[str, str],
        assert_error_response
    ):
        """Test updating account with empty request body"""
        # Arrange
        headers = setup_account["headers"]
        update_data = {}
        
        # Act
        response = await async_client.patch(
            api_endpoints["update_account"],
            json=update_data,
            headers=headers
        )
        
        # Assert - Should get validation error
        assert_error_response(response, expected_status=400)
    
    @pytest.mark.asyncio
    async def test_account_has_regional_settings(
        self,
        async_client: httpx.AsyncClient,
        setup_account: Dict[str, Any],
        api_endpoints: Dict[str, str],
        assert_success_response
    ):
        """Test that account has regional settings"""
        # Arrange
        headers = setup_account["headers"]
        
        # Act
        response = await async_client.get(
            api_endpoints["current_account"],
            headers=headers
        )
        
        # Assert
        data = assert_success_response(response)
        account = data.get("data") or data.get("account") or data
        
        # Verify regional settings exist
        assert "country" in account
        assert "currency" in account
        assert "timezone" in account
        assert "language" in account
        
        # For non-Indian email, should have US settings
        if not setup_account["email"].endswith(".in"):
            assert account["country"] == "USA"
            assert account["currency"] == "USD"
            assert account["timezone"] == "America/New_York"
            assert account["language"] == "en-US"