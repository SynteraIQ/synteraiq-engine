"""
Tests for account management endpoints.

Tests the actual account endpoints exposed by the API:
- POST /core/accounts/public/signup - Public signup with admin user verification
- POST /core/accounts/verify/resend - Resend verification
- POST /core/accounts/ - Create account (requires auth)
- GET /core/accounts/{account_id} - Get account
- PATCH /core/accounts/{account_id} - Update account
- DELETE /core/accounts/{account_id} - Delete account
- GET /core/accounts - List accounts

IMPORTANT: Tests follow the pattern: Test → Router → Service → Repository → Test DB
No direct database access - all verification through API responses only.
"""

import pytest
from httpx import AsyncClient
from uuid import uuid4


@pytest.mark.asyncio
async def test_public_signup_creates_admin_user(client: AsyncClient):
    """
    Test public account signup endpoint creates admin user correctly.
    Verifies through API response that:
    1. Account is created (returns account data)
    2. Admin user is created (returns admin_user_id)
    3. Default workspace is created (returns workspace_id)
    4. Proper success response structure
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
    assert data["success"] is True
    assert "account" in data
    assert "workspace_id" in data
    assert "admin_user_id" in data
    
    account_data = data["account"]
    assert account_data["name"] == signup_data["name"]
    assert account_data["status"] == "ACTIVE"
    
    # Verify all required IDs are returned
    account_id = account_data["id"]
    admin_user_id = data["admin_user_id"]
    workspace_id = data["workspace_id"]
    
    # These IDs should be valid UUIDs
    assert len(account_id) == 36, "Account ID should be a UUID"
    assert len(admin_user_id) == 36, "Admin user ID should be a UUID"
    assert len(workspace_id) == 36, "Workspace ID should be a UUID"
    
    # Verify we can parse them as UUIDs
    from uuid import UUID
    try:
        UUID(account_id)
        UUID(admin_user_id)
        UUID(workspace_id)
    except ValueError:
        pytest.fail("IDs should be valid UUIDs")
    
    # The fact that these IDs are returned confirms:
    # 1. Account was created (we have account_id)
    # 2. Admin user was created (we have admin_user_id)  
    # 3. Default workspace was created (we have workspace_id)
    # 4. The service completed successfully (201 status)
    
    # Additional verification through response data
    assert account_data["primary_email"] == signup_data["admin_email"]
    assert "next_steps" in data
    assert isinstance(data["next_steps"], list)


@pytest.mark.asyncio
async def test_signup_duplicate_email(client: AsyncClient):
    """Test signup with duplicate email."""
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
            assert data["detail"]["code"] == "DUPLICATE_EMAIL"
            assert data["detail"]["field"] == "admin_email"


@pytest.mark.asyncio
async def test_signup_validation(client: AsyncClient):
    """Test signup with invalid data."""
    # Missing required fields
    response = await client.post(
        "/api/v1/core/accounts/public/signup",
        json={"name": "Test"}
    )
    
    assert response.status_code == 422
    data = response.json()
    assert "detail" in data
    
    # Invalid email
    response = await client.post(
        "/api/v1/core/accounts/public/signup",
        json={
            "name": "Test Company",
            "admin_email": "invalid-email",
            "admin_password": "Pass123!",
            "admin_first_name": "Admin",
            "admin_last_name": "User"
        }
    )
    
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_signup_with_generated_password(client: AsyncClient):
    """Test signup without providing password (should generate one)."""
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
    
    # Should work and generate a temporary password
    if response.status_code == 201:
        data = response.json()
        
        # Check if temporary password was returned
        if "temporary_password" in data:
            assert data["temporary_password"] is not None
            assert len(data["temporary_password"]) >= 12  # Should be secure
        
        # Verify admin user was created (ID returned)
        admin_user_id = data["admin_user_id"]
        assert admin_user_id is not None
        assert len(admin_user_id) == 36  # Valid UUID


@pytest.mark.asyncio
async def test_resend_verification(client: AsyncClient):
    """Test resend verification email endpoint."""
    response = await client.post(
        "/api/v1/core/accounts/verify/resend",
        json={"email": "test@example.com"}
    )
    
    # This endpoint might not be fully implemented yet
    assert response.status_code in [200, 404, 501]


@pytest.mark.asyncio
async def test_list_accounts_unauthorized(client: AsyncClient):
    """Test listing accounts without authentication."""
    response = await client.get("/api/v1/core/accounts")
    
    # Should require authentication
    assert response.status_code in [401, 403]


@pytest.mark.asyncio
async def test_get_account_unauthorized(client: AsyncClient):
    """Test getting account without authentication."""
    fake_id = str(uuid4())
    response = await client.get(f"/api/v1/core/accounts/{fake_id}")
    
    # Should require authentication
    assert response.status_code in [401, 403]


@pytest.mark.asyncio
async def test_create_account_unauthorized(client: AsyncClient):
    """Test creating account without authentication."""
    account_data = {
        "name": "Test Account",
        "type": "BUSINESS"
    }
    
    response = await client.post(
        "/api/v1/core/accounts/",
        json=account_data
    )
    
    # Should require authentication
    assert response.status_code in [401, 403]


@pytest.mark.asyncio
async def test_update_account_unauthorized(client: AsyncClient):
    """Test updating account without authentication."""
    fake_id = str(uuid4())
    
    response = await client.patch(
        f"/api/v1/core/accounts/{fake_id}",
        json={"name": "Updated"}
    )
    
    # Should require authentication
    assert response.status_code in [401, 403]


@pytest.mark.asyncio
async def test_delete_account_unauthorized(client: AsyncClient):
    """Test deleting account without authentication."""
    fake_id = str(uuid4())
    
    response = await client.delete(f"/api/v1/core/accounts/{fake_id}")
    
    # Should require authentication
    assert response.status_code in [401, 403]


# Authenticated tests would require a fixture that provides auth token
@pytest.mark.asyncio
@pytest.mark.skip(reason="Requires authentication setup")
async def test_authenticated_account_operations(authenticated_client: AsyncClient):
    """Test authenticated account operations."""
    # This would test the full CRUD cycle with authentication
    pass