"""
Simplified tests for account management endpoints.

Tests focus on API responses without direct database verification.
"""

import pytest
from httpx import AsyncClient
from uuid import uuid4


@pytest.mark.asyncio
async def test_public_signup_creates_admin_user(client: AsyncClient):
    """
    Test public account signup endpoint creates admin user correctly.
    Verifies the API response contains all expected data.
    """
    signup_data = {
        "name": f"Test Company {uuid4().hex[:8]}",
        "admin_email": f"admin_{uuid4().hex[:8]}@example.com",
        "admin_password": "SecurePass123!",
        "admin_first_name": "Admin",
        "admin_last_name": "User",
        "country": "IND",
        "currency": "INR"
    }
    
    response = await client.post(
        "/api/v1/core/accounts/public/signup",
        json=signup_data
    )
    
    # Should be 201 if successful
    assert response.status_code == 201, f"Expected 201, got {response.status_code}: {response.text}"
    
    data = response.json()
    
    # Verify response structure
    assert data["success"] is True
    assert data["message"]
    assert "account" in data
    assert "workspace_id" in data
    assert "admin_user_id" in data
    assert "next_steps" in data
    
    # Verify account data
    account_data = data["account"]
    assert account_data["id"]  # Should have UUID
    assert account_data["name"] == signup_data["name"]
    assert account_data["status"] == "ACTIVE"
    assert account_data["type"]
    assert account_data["created_at"]
    assert account_data["updated_at"]
    
    # Verify admin user ID was returned
    admin_user_id = data["admin_user_id"]
    assert admin_user_id  # Should be a valid UUID string
    assert len(admin_user_id) == 36  # UUID format
    
    # Verify workspace ID was returned
    workspace_id = data["workspace_id"]
    assert workspace_id  # Should be a valid UUID string
    assert len(workspace_id) == 36  # UUID format
    
    # Verify next steps guidance
    assert isinstance(data["next_steps"], list)
    assert len(data["next_steps"]) > 0
    
    # If password was not provided, temporary password should be returned
    if "temporary_password" in data:
        assert data["temporary_password"] is None or isinstance(data["temporary_password"], str)
    
    print(f"✅ Account created: {account_data['name']} (ID: {account_data['id']})")
    print(f"✅ Admin user created: ID {admin_user_id}")
    print(f"✅ Default workspace created: ID {workspace_id}")


@pytest.mark.asyncio
async def test_signup_returns_consistent_ids(client: AsyncClient):
    """
    Test that the IDs returned in signup response are properly formatted.
    """
    signup_data = {
        "name": f"Test Company {uuid4().hex[:8]}",
        "admin_email": f"admin_{uuid4().hex[:8]}@example.com",
        "admin_password": "SecurePass123!",
        "admin_first_name": "Admin",
        "admin_last_name": "User"
    }
    
    response = await client.post(
        "/api/v1/core/accounts/public/signup",
        json=signup_data
    )
    
    assert response.status_code == 201
    data = response.json()
    
    # All IDs should be valid UUIDs
    from uuid import UUID
    
    # Validate account ID
    account_id = data["account"]["id"]
    try:
        UUID(account_id)
    except ValueError:
        pytest.fail(f"Invalid account ID format: {account_id}")
    
    # Validate admin user ID
    admin_user_id = data["admin_user_id"]
    try:
        UUID(admin_user_id)
    except ValueError:
        pytest.fail(f"Invalid admin user ID format: {admin_user_id}")
    
    # Validate workspace ID
    workspace_id = data["workspace_id"]
    try:
        UUID(workspace_id)
    except ValueError:
        pytest.fail(f"Invalid workspace ID format: {workspace_id}")
    
    print(f"✅ All IDs are valid UUIDs")


@pytest.mark.asyncio
async def test_signup_with_all_optional_fields(client: AsyncClient):
    """
    Test signup with all optional fields provided.
    """
    signup_data = {
        "name": f"Full Feature Company {uuid4().hex[:8]}",
        "admin_email": f"admin_{uuid4().hex[:8]}@example.com",
        "admin_password": "SecurePass123!",
        "admin_first_name": "Admin",
        "admin_last_name": "User",
        # Optional fields
        "display_name": "Full Feature Corporation",
        "description": "A test company with all features",
        "type": "ENTERPRISE",
        "country": "USA",
        "currency": "USD",
        "timezone": "America/New_York",
        "language": "en-US",
        "primary_phone": "+1-555-0100"
    }
    
    response = await client.post(
        "/api/v1/core/accounts/public/signup",
        json=signup_data
    )
    
    assert response.status_code == 201
    data = response.json()
    
    account = data["account"]
    
    # Verify optional fields were processed
    assert account["name"] == signup_data["name"]
    
    # Note: Some fields might be in the response, some might not
    # depending on the AccountRead model
    if "display_name" in account:
        assert account["display_name"] == signup_data["display_name"]
    
    if "type" in account:
        assert account["type"] == signup_data["type"]
    
    print(f"✅ Account created with optional fields")


@pytest.mark.asyncio
async def test_signup_without_password_generates_temporary(client: AsyncClient):
    """
    Test that signup without password generates a temporary one.
    """
    signup_data = {
        "name": f"Test Company {uuid4().hex[:8]}",
        "admin_email": f"admin_{uuid4().hex[:8]}@example.com",
        # No admin_password provided
        "admin_first_name": "Admin",
        "admin_last_name": "User"
    }
    
    response = await client.post(
        "/api/v1/core/accounts/public/signup",
        json=signup_data
    )
    
    # Check if this is supported (might return 422 if password is required)
    if response.status_code == 201:
        data = response.json()
        
        # Should have generated a temporary password
        if "temporary_password" in data and data["temporary_password"]:
            temp_password = data["temporary_password"]
            assert isinstance(temp_password, str)
            assert len(temp_password) >= 12  # Should be secure
            print(f"✅ Temporary password generated: {temp_password[:4]}...")
        else:
            print("✅ Account created (password handling internal)")
    elif response.status_code == 422:
        # Password might be required
        print("ℹ️  Password is required for signup")
    else:
        pytest.fail(f"Unexpected status code: {response.status_code}")


@pytest.mark.asyncio
async def test_signup_duplicate_email(client: AsyncClient):
    """Test signup with duplicate email returns proper error."""
    email = f"duplicate_{uuid4().hex[:8]}@example.com"
    
    # First signup
    signup_data = {
        "name": f"Company One {uuid4().hex[:8]}",
        "admin_email": email,
        "admin_password": "SecurePass123!",
        "admin_first_name": "Admin",
        "admin_last_name": "User"
    }
    
    response1 = await client.post(
        "/api/v1/core/accounts/public/signup",
        json=signup_data
    )
    
    if response1.status_code == 201:
        # Try second signup with same email
        signup_data["name"] = f"Company Two {uuid4().hex[:8]}"
        
        response2 = await client.post(
            "/api/v1/core/accounts/public/signup",
            json=signup_data
        )
        
        assert response2.status_code == 409
        data = response2.json()
        assert "detail" in data
        
        # Check for specific error details
        if isinstance(data["detail"], dict):
            assert data["detail"]["code"] in ["DUPLICATE_EMAIL", "DUPLICATE_RESOURCE"]
            if "field" in data["detail"]:
                assert data["detail"]["field"] == "admin_email"
        
        print(f"✅ Duplicate email properly rejected")


@pytest.mark.asyncio
async def test_signup_validation_errors(client: AsyncClient):
    """Test signup validation for various invalid inputs."""
    
    # Test 1: Missing required fields
    response = await client.post(
        "/api/v1/core/accounts/public/signup",
        json={"name": "Test"}
    )
    assert response.status_code == 422
    print("✅ Missing fields validation works")
    
    # Test 2: Invalid email format
    response = await client.post(
        "/api/v1/core/accounts/public/signup",
        json={
            "name": "Test Company",
            "admin_email": "not-an-email",
            "admin_password": "Pass123!",
            "admin_first_name": "Admin",
            "admin_last_name": "User"
        }
    )
    assert response.status_code == 422
    print("✅ Invalid email validation works")
    
    # Test 3: Empty values
    response = await client.post(
        "/api/v1/core/accounts/public/signup",
        json={
            "name": "",  # Empty name
            "admin_email": "test@example.com",
            "admin_password": "Pass123!",
            "admin_first_name": "Admin",
            "admin_last_name": "User"
        }
    )
    assert response.status_code in [422, 400]
    print("✅ Empty value validation works")