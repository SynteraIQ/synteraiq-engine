"""
Shared Fixtures for API Tests

This file contains pytest fixtures that are shared across all API tests.
"""

import pytest
import pytest_asyncio
import httpx
from datetime import datetime
import random
from typing import Dict, Any, Tuple
import asyncio

# Configuration
BASE_URL = "http://localhost:8000"
API_PREFIX = "/api/v1"


@pytest_asyncio.fixture
async def async_client():
    """Create an async HTTP client for testing"""
    async with httpx.AsyncClient(base_url=BASE_URL) as client:
        yield client


@pytest.fixture
def unique_email():
    """Generate a unique email for testing"""
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S%f")
    random_num = random.randint(1000, 9999)
    return f"test_{timestamp}_{random_num}@example.com"


@pytest.fixture
def indian_email():
    """Generate a unique Indian email for testing regional settings"""
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S%f")
    random_num = random.randint(1000, 9999)
    return f"test_{timestamp}_{random_num}@example.in"


@pytest.fixture
def test_password():
    """Standard test password that meets requirements"""
    return "TestPass123!"


@pytest_asyncio.fixture
async def authenticated_client(async_client: httpx.AsyncClient, unique_email: str, test_password: str) -> Tuple[httpx.AsyncClient, Dict[str, Any]]:
    """
    Create an authenticated client with a test account.
    Returns tuple of (client_with_auth_headers, user_data)
    """
    # Create account
    signup_data = {
        "email": unique_email,
        "password": test_password,
        "first_name": "Test",
        "last_name": "User"
    }
    
    response = await async_client.post(
        f"{API_PREFIX}/core/accounts/public/signup-min",
        json=signup_data
    )
    
    assert response.status_code == 200
    data = response.json()["data"]
    
    # Add auth header to client
    access_token = data["tokens"]["access"]
    async_client.headers["Authorization"] = f"Bearer {access_token}"
    
    return async_client, data


@pytest_asyncio.fixture
async def setup_account(async_client: httpx.AsyncClient, unique_email: str, test_password: str) -> Dict[str, Any]:
    """
    Create and setup a complete account with workspace.
    Returns complete account data including tokens.
    """
    # Signup
    signup_data = {
        "email": unique_email,
        "password": test_password,
        "first_name": "Setup",
        "last_name": "Test"
    }
    
    signup_response = await async_client.post(
        f"{API_PREFIX}/core/accounts/public/signup-min",
        json=signup_data
    )
    
    assert signup_response.status_code == 200
    signup_result = signup_response.json()["data"]
    access_token = signup_result["tokens"]["access"]
    
    # Setup
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    setup_data = {
        "workspace_name": "Test Workspace",
        "company_name": "Test Company",
        "company_slug": f"test-company-{timestamp}"
    }
    
    headers = {"Authorization": f"Bearer {access_token}"}
    
    setup_response = await async_client.post(
        f"{API_PREFIX}/core/accounts/setup",
        json=setup_data,
        headers=headers
    )
    
    assert setup_response.status_code == 200
    setup_result = setup_response.json()
    
    # Return complete data
    return {
        "email": unique_email,
        "password": test_password,
        "account": setup_result["account"],
        "workspace": setup_result["workspace"],
        "user": signup_result["user"],
        "access_token": setup_result.get("tokens", {}).get("access", access_token),
        "headers": {"Authorization": f"Bearer {setup_result.get('tokens', {}).get('access', access_token)}"}
    }


@pytest.fixture
def api_endpoints():
    """Dictionary of API endpoints for easy reference"""
    return {
        # Account endpoints
        "signup": f"{API_PREFIX}/core/accounts/public/signup",
        "signup_min": f"{API_PREFIX}/core/accounts/public/signup-min",
        "setup": f"{API_PREFIX}/core/accounts/setup",
        "current_account": f"{API_PREFIX}/core/accounts/current",
        "update_account": f"{API_PREFIX}/core/accounts/current",
        
        # Auth endpoints
        "login": f"{API_PREFIX}/auth/login",
        "logout": f"{API_PREFIX}/auth/logout",
        "refresh": f"{API_PREFIX}/auth/refresh",
        "me": f"{API_PREFIX}/auth/me",
        
        # Role endpoints
        "roles": f"{API_PREFIX}/core/roles/",
        "assign_role": f"{API_PREFIX}/core/roles/assign",
        
        # Permission endpoints
        "permissions": f"{API_PREFIX}/core/permissions/",
        "check_permission": f"{API_PREFIX}/core/permissions/check",
        
        # User endpoints
        "users": f"{API_PREFIX}/core/users/",
        "current_user": f"{API_PREFIX}/core/users/me",
        
        # Workspace endpoints
        "workspaces": f"{API_PREFIX}/core/workspaces/",
        "current_workspace": f"{API_PREFIX}/core/workspaces/current",
    }


@pytest.fixture
def assert_success_response():
    """Helper function to assert successful API response"""
    def _assert(response: httpx.Response, expected_status: int = 200):
        assert response.status_code == expected_status, f"Expected {expected_status}, got {response.status_code}: {response.text}"
        data = response.json()
        if "success" in data:
            assert data["success"] is True, f"Response indicates failure: {data}"
        return data
    return _assert


@pytest.fixture
def assert_error_response():
    """Helper function to assert error API response"""
    def _assert(response: httpx.Response, expected_status: int = 400, expected_error: str = None):
        assert response.status_code == expected_status, f"Expected {expected_status}, got {response.status_code}"
        data = response.json()
        if expected_error:
            assert expected_error.lower() in str(data).lower(), f"Expected error '{expected_error}' not found in: {data}"
        return data
    return _assert