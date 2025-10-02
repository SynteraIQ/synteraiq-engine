"""
Tests for Workspace Setup with Domain Templates

Tests the workspace domain setup functionality:
1. Create workspace
2. Setup domain (finance, hr, etc.)
3. Verify workflow templates are created
"""

import pytest
import pytest_asyncio
import httpx
from datetime import datetime
from uuid import UUID

# Test configuration
BASE_URL = "http://localhost:8000"
API_PREFIX = "/api/v1/core"


class TestWorkspaceSetup:
    """Test suite for workspace domain setup and template creation"""
    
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
        return f"workspace_test_{timestamp}_{random_num}@example.com"
    
    async def _setup_authenticated_user(self, async_client: httpx.AsyncClient, email: str) -> tuple[str, str]:
        """Helper to create and authenticate a user with account setup"""
        # Signup
        signup_data = {
            "email": email,
            "password": "TestPass123!",
            "first_name": "Test",
            "last_name": "User"
        }
        
        signup_response = await async_client.post(
            f"{API_PREFIX}/accounts/public/signup",
            json=signup_data
        )
        assert signup_response.status_code == 200
        access_token = signup_response.json()["data"]["tokens"]["access"]
        
        # Setup account
        setup_data = {
            "company_name": "Test Company",
            "slug": f"test-company-{datetime.now().strftime('%Y%m%d%H%M%S')}",
            "is_admin": True
        }
        
        headers = {"Authorization": f"Bearer {access_token}"}
        setup_response = await async_client.post(
            f"{API_PREFIX}/accounts/setup",
            json=setup_data,
            headers=headers
        )
        assert setup_response.status_code == 200
        
        account_id = setup_response.json()["account"]["id"]
        return access_token, account_id
    
    async def _create_workspace(
        self, 
        async_client: httpx.AsyncClient, 
        access_token: str,
        name: str = "Test Workspace"
    ) -> str:
        """Helper to create a workspace"""
        workspace_data = {
            "name": name,
            "slug": f"{name.lower().replace(' ', '-')}-{datetime.now().strftime('%Y%m%d%H%M%S')}",
            "description": f"{name} for testing"
        }
        
        headers = {"Authorization": f"Bearer {access_token}"}
        response = await async_client.post(
            f"{API_PREFIX}/workspaces",
            json=workspace_data,
            headers=headers
        )
        assert response.status_code == 200
        return response.json()["data"]["id"]
    
    # ========================================================================
    # WORKSPACE SETUP TESTS
    # ========================================================================
    
    @pytest.mark.asyncio
    async def test_setup_workspace_finance_domain(self, async_client: httpx.AsyncClient, unique_email: str):
        """Test setting up workspace with finance domain creates templates"""
        # Setup user and create workspace
        access_token, _ = await self._setup_authenticated_user(async_client, unique_email)
        workspace_id = await self._create_workspace(async_client, access_token, "Finance Department")
        
        # Setup finance domain
        domain_setup_data = {
            "domain": "finance",
            "settings": {
                "approval_limits": {
                    "department_head": 50000,
                    "cfo": 100000,
                    "ceo": 500000
                }
            }
        }
        
        headers = {"Authorization": f"Bearer {access_token}"}
        response = await async_client.post(
            f"{API_PREFIX}/workspaces/{workspace_id}/setup",
            json=domain_setup_data,
            headers=headers
        )
        
        # Assert setup successful
        assert response.status_code == 200
        data = response.json()["data"]
        
        # Verify domain is set
        assert data["domain"] == "finance"
        assert "finance" in data["enabled_domains"]
        
        # Verify templates were created
        templates = data.get("templates_created", [])
        assert len(templates) > 0, "Should have created finance templates"
        
        # Check for expected finance templates
        template_names = [t["name"] for t in templates]
        assert "CapEx Request Approval" in template_names
        assert "Budget Allocation" in template_names
        assert "Expense Reimbursement" in template_names
        
        # Verify each template has required fields
        for template in templates:
            assert "id" in template
            assert "name" in template
            assert "type" in template
            assert template["type"] == "approval"
    
    @pytest.mark.asyncio
    async def test_setup_workspace_invalid_domain(self, async_client: httpx.AsyncClient, unique_email: str):
        """Test that invalid domain is rejected"""
        # Setup user and create workspace
        access_token, _ = await self._setup_authenticated_user(async_client, unique_email)
        workspace_id = await self._create_workspace(async_client, access_token)
        
        # Try to setup invalid domain
        domain_setup_data = {
            "domain": "invalid_domain",
            "settings": {}
        }
        
        headers = {"Authorization": f"Bearer {access_token}"}
        response = await async_client.post(
            f"{API_PREFIX}/workspaces/{workspace_id}/setup",
            json=domain_setup_data,
            headers=headers
        )
        
        # Should fail validation
        assert response.status_code == 422
        error = response.json()
        assert "domain" in str(error["detail"]).lower()
    
    @pytest.mark.asyncio
    async def test_setup_workspace_multiple_domains(self, async_client: httpx.AsyncClient, unique_email: str):
        """Test that workspace can enable multiple domains"""
        # Setup user and create workspace
        access_token, _ = await self._setup_authenticated_user(async_client, unique_email)
        workspace_id = await self._create_workspace(async_client, access_token, "Multi-Domain Workspace")
        
        headers = {"Authorization": f"Bearer {access_token}"}
        
        # Setup finance domain first
        finance_setup = {
            "domain": "finance",
            "settings": {"default_currency": "INR"}
        }
        
        response1 = await async_client.post(
            f"{API_PREFIX}/workspaces/{workspace_id}/setup",
            json=finance_setup,
            headers=headers
        )
        assert response1.status_code == 200
        data1 = response1.json()["data"]
        assert "finance" in data1["enabled_domains"]
        
        # Setup HR domain second
        hr_setup = {
            "domain": "hr",
            "settings": {"leave_types": ["annual", "sick", "casual"]}
        }
        
        response2 = await async_client.post(
            f"{API_PREFIX}/workspaces/{workspace_id}/setup",
            json=hr_setup,
            headers=headers
        )
        assert response2.status_code == 200
        data2 = response2.json()["data"]
        
        # Both domains should be enabled
        assert "finance" in data2["enabled_domains"]
        assert "hr" in data2["enabled_domains"]
        assert len(data2["enabled_domains"]) == 2
    
    @pytest.mark.asyncio
    async def test_setup_workspace_without_permission(self, async_client: httpx.AsyncClient):
        """Test that workspace setup requires proper permissions"""
        # Create two users
        user1_email = f"user1_{datetime.now().strftime('%Y%m%d%H%M%S')}@example.com"
        user2_email = f"user2_{datetime.now().strftime('%Y%m%d%H%M%S')}@example.com"
        
        # User 1 creates workspace
        token1, _ = await self._setup_authenticated_user(async_client, user1_email)
        workspace_id = await self._create_workspace(async_client, token1)
        
        # User 2 tries to setup the workspace (should fail)
        token2, _ = await self._setup_authenticated_user(async_client, user2_email)
        
        domain_setup_data = {
            "domain": "finance",
            "settings": {}
        }
        
        headers = {"Authorization": f"Bearer {token2}"}
        response = await async_client.post(
            f"{API_PREFIX}/workspaces/{workspace_id}/setup",
            json=domain_setup_data,
            headers=headers
        )
        
        # Should fail with permission error
        assert response.status_code in [403, 404]  # 403 Forbidden or 404 if user can't see workspace
    
    @pytest.mark.asyncio
    async def test_setup_nonexistent_workspace(self, async_client: httpx.AsyncClient, unique_email: str):
        """Test setup on non-existent workspace fails gracefully"""
        # Setup user
        access_token, _ = await self._setup_authenticated_user(async_client, unique_email)
        
        # Try to setup non-existent workspace
        fake_workspace_id = "00000000-0000-0000-0000-000000000000"
        
        domain_setup_data = {
            "domain": "finance",
            "settings": {}
        }
        
        headers = {"Authorization": f"Bearer {access_token}"}
        response = await async_client.post(
            f"{API_PREFIX}/workspaces/{fake_workspace_id}/setup",
            json=domain_setup_data,
            headers=headers
        )
        
        # Should fail
        assert response.status_code in [404, 422]


if __name__ == "__main__":
    # Run tests using pytest
    pytest.main([__file__, "-v"])