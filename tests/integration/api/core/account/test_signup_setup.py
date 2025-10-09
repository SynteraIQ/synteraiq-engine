"""
Comprehensive API Tests for Account Signup and Setup Process

Tests the complete flow:
1. Minimal signup (creates account + user)
2. Setup (creates workspace, seeds RBAC, creates templates)
3. Verification of all created entities
"""

import pytest
import pytest_asyncio
import httpx
from datetime import datetime

# Test configuration
BASE_URL = "http://localhost:8000"
API_PREFIX = "/api/v1/core"


class TestAccountSignupSetup:
    """Test suite for account signup and setup process"""
    
    @pytest_asyncio.fixture
    async def async_client(self):
        """Create an async HTTP client for testing"""
        async with httpx.AsyncClient(base_url=BASE_URL) as client:
            yield client
    
    @pytest.fixture
    def unique_email(self):
        """Generate a unique email for testing"""
        import random
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S%f")
        random_num = random.randint(1000, 9999)
        return f"test_{timestamp}_{random_num}@example.com"
    
    @pytest.fixture
    def indian_email(self):
        """Generate a unique Indian email for testing regional settings"""
        import random
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S%f")
        random_num = random.randint(1000, 9999)
        return f"test_{timestamp}_{random_num}@example.in"
    
    # ========================================================================
    # SIGNUP TESTS
    # ========================================================================
    
    @pytest.mark.asyncio
    async def test_minimal_signup_success(self, async_client: httpx.AsyncClient, unique_email: str):
        """Test successful minimal signup"""
        # Arrange
        signup_data = {
            "email": unique_email,
            "password": "TestPass123!",
            "first_name": "Test",
            "last_name": "User"
        }
        
        # Act
        response = await async_client.post(
            f"{API_PREFIX}/accounts/public/signup",
            json=signup_data
        )
        
        # Assert
        assert response.status_code == 200
        data = response.json()
        
        # Verify response structure
        assert data["success"] is True
        assert "data" in data
        assert "account" in data["data"]
        assert "user" in data["data"]
        assert "tokens" in data["data"]
        
        # Verify account details
        account = data["data"]["account"]
        assert account["status"] == "trial"  # SETUP_REQUIRED status
        assert account["type"] == "business"
        assert account["subscription_tier"] == "trial"
        
        # Verify user details
        user = data["data"]["user"]
        assert user["email"] == unique_email
        assert user["first_name"] == "Test"
        assert user["last_name"] == "User"
        
        # Verify token is provided
        assert data["data"]["tokens"]["access"] is not None
        
        return data["data"]  # Return for use in subsequent tests
    
    
    
    
    # ========================================================================
    # SETUP TESTS
    # ========================================================================
    
    
    # ========================================================================
    # VERIFICATION TESTS
    # ========================================================================
    
    
    @pytest.mark.asyncio
    async def test_verify_roles_created(self, async_client: httpx.AsyncClient, unique_email: str):
        """Verify default roles ARE created during setup with RBAC seeding"""
        # Do signup and setup
        signup_data = {
            "email": unique_email,
            "password": "TestPass123!",
            "first_name": "Test",
            "last_name": "User"
        }
        
        signup_response = await async_client.post(
            f"{API_PREFIX}/accounts/public/signup",
            json=signup_data
        )
        access_token = signup_response.json()["data"]["tokens"]["access"]
        
        setup_data = {
            "company_name": "Role Test Company",
            "slug": "role-test",
            "is_admin": True
        }
        
        headers = {"Authorization": f"Bearer {access_token}"}
        
        setup_response = await async_client.post(
            f"{API_PREFIX}/accounts/setup",
            json=setup_data,
            headers=headers
        )
        
        # Verify setup succeeded and RBAC was created
        assert setup_response.status_code == 200
        data = setup_response.json()
        
        # Check that RBAC summary is in response
        assert "rbac_summary" in data
        rbac = data["rbac_summary"]
        
        # Verify permissions were created
        assert rbac["permissions_created"] > 0  # Should have created core permissions
        
        # Verify roles were created
        assert rbac["roles_created"] == 2  # Admin and Member roles
        
        # Verify admin role was assigned
        assert rbac["admin_role_assigned"] is True
        
        # Verify admin info
        assert data["admin_info"]["admin_assigned"] is True
    
    @pytest.mark.asyncio
    async def test_verify_permissions_created(self, async_client: httpx.AsyncClient, unique_email: str):
        """Verify default permissions ARE created during setup with RBAC seeding"""
        # Similar to roles test - verify setup completes
        # In production, would verify specific permissions exist
        
        signup_data = {
            "email": unique_email,
            "password": "TestPass123!",
            "first_name": "Test",
            "last_name": "User"
        }
        
        signup_response = await async_client.post(
            f"{API_PREFIX}/accounts/public/signup",
            json=signup_data
        )
        access_token = signup_response.json()["data"]["tokens"]["access"]
        
        setup_data = {
            "company_name": "Permission Test Company",
            "slug": "permission-test",
            "is_admin": True
        }
        
        headers = {"Authorization": f"Bearer {access_token}"}
        
        setup_response = await async_client.post(
            f"{API_PREFIX}/accounts/setup",
            json=setup_data,
            headers=headers
        )
        
        assert setup_response.status_code == 200
        data = setup_response.json()
        
        # Verify permissions were created
        assert "rbac_summary" in data
        rbac = data["rbac_summary"]
        
        # Should have created 20 permissions (account, workspace, user, role management)
        assert rbac["permissions_created"] >= 20
        
        # Verify specific permission categories were created
        # We know we create permissions for: account (4), workspace (5), user (5), role (6) = 20 total
        assert rbac["permissions_created"] == 20
    
    # ========================================================================
    # END-TO-END FLOW TEST
    # ========================================================================
    
    @pytest.mark.asyncio
    async def test_complete_signup_setup_flow(self, async_client: httpx.AsyncClient):
        """Test the complete signup and setup flow end-to-end"""
        # Generate unique test data
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        email = f"e2e_test_{timestamp}@gmr.in"
        
        # Step 1: Signup
        signup_data = {
            "email": email,
            "password": "SecurePass123!",
            "first_name": "End2End",
            "last_name": "TestUser"
        }
        
        signup_response = await async_client.post(
            f"{API_PREFIX}/accounts/public/signup",
            json=signup_data
        )
        
        assert signup_response.status_code == 200
        signup_result = signup_response.json()["data"]
        
        # Verify signup results
        assert signup_result["account"]["status"] == "trial"
        assert signup_result["account"]["country"] == "IND"  # Indian email
        assert signup_result["user"]["email"] == email
        access_token = signup_result["tokens"]["access"]
        
        # Step 2: Setup (using new payload structure without workspace)
        setup_data = {
            "company_name": "GMR Group",
            "slug": f"gmr-{timestamp}",
            "is_admin": True
        }
        
        headers = {"Authorization": f"Bearer {access_token}"}
        
        setup_response = await async_client.post(
            f"{API_PREFIX}/accounts/setup",
            json=setup_data,
            headers=headers
        )
        
        assert setup_response.status_code == 200
        setup_result = setup_response.json()
        
        # Verify setup results
        assert setup_result["success"] is True
        assert setup_result["account"]["status"] == "active"
        assert setup_result["account"]["name"] == "GMR Group"
        # No workspace created in new flow
        
        # Step 3: Verify account is accessible and active
        account_response = await async_client.get(
            f"{API_PREFIX}/accounts/current",
            headers=headers
        )
        
        assert account_response.status_code == 200
        account = account_response.json()["data"]
        assert account["status"] == "active"
        assert account["name"] == "GMR Group"
        
        print(f"✅ Complete E2E flow successful for {email}")
        return {
            "email": email,
            "account_id": signup_result["account"]["id"],
            "access_token": access_token
            # No workspace_id in new flow
        }


# ========================================================================
# HELPER FUNCTIONS FOR DATABASE VERIFICATION (Optional)
# ========================================================================

async def verify_database_entities(account_id: str):
    """
    Helper function to verify entities directly in database
    This would be used in integration tests with database access
    """
    from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy import text
    
    DATABASE_URL = "postgresql+asyncpg://postgres:postgres@localhost:5432/synteraiq_engine"
    
    engine = create_async_engine(DATABASE_URL)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    async with async_session() as session:
        # Verify roles
        result = await session.execute(
            text("SELECT COUNT(*) FROM roles WHERE account_id = :account_id"),
            {"account_id": account_id}
        )
        role_count = result.scalar()
        assert role_count >= 3  # At least 3 default roles
        
        # Verify permissions
        result = await session.execute(
            text("SELECT COUNT(*) FROM permissions WHERE account_id = :account_id"),
            {"account_id": account_id}
        )
        permission_count = result.scalar()
        assert permission_count >= 11  # At least 11 default permissions
        
        # Verify workspace
        result = await session.execute(
            text("SELECT COUNT(*) FROM workspaces WHERE account_id = :account_id"),
            {"account_id": account_id}
        )
        workspace_count = result.scalar()
        assert workspace_count >= 1  # At least 1 workspace
        
        # Verify workflow templates
        result = await session.execute(
            text("SELECT COUNT(*) FROM workflow_templates WHERE account_id = :account_id"),
            {"account_id": account_id}
        )
        template_count = result.scalar()
        assert template_count >= 3  # At least 3 workflow templates
    
    await engine.dispose()
    print(f"✅ Database verification successful for account {account_id}")


if __name__ == "__main__":
    # Run tests using pytest
    pytest.main([__file__, "-v"])