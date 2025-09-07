"""
Account List and Get API Tests

Tests the account listing and detail retrieval endpoints:
1. List accounts with pagination and filters
2. Get account details with statistics
3. Permission-based access control
4. Error handling scenarios
"""

import pytest
import pytest_asyncio
import httpx
from datetime import datetime
from typing import Dict, Any
from uuid import uuid4


class TestAccountListGet:
    """Test suite for account list and get operations"""
    
    @pytest_asyncio.fixture
    async def async_client(self):
        """Create an async HTTP client for testing"""
        async with httpx.AsyncClient(base_url="http://localhost:8000") as client:
            yield client
    
    @pytest.fixture
    def unique_email(self):
        """Generate a unique email for testing"""
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S%f")
        import random
        random_num = random.randint(1000, 9999)
        return f"test_{timestamp}_{random_num}@example.com"
    
    @pytest_asyncio.fixture
    async def super_admin_token(self, async_client: httpx.AsyncClient):
        """Create a super admin user and return access token"""
        # First create an account and user
        signup_data = {
            "email": "superadmin@test.com",
            "password": "SuperAdmin123!",
            "first_name": "Super",
            "last_name": "Admin"
        }
        
        signup_response = await async_client.post(
            "/api/v1/core/accounts/public/signup",
            json=signup_data
        )
        
        if signup_response.status_code != 200:
            # User might already exist, try to login instead
            login_response = await async_client.post(
                "/api/v1/auth/login",
                json={"email": signup_data["email"], "password": signup_data["password"]}
            )
            assert login_response.status_code == 200
            return login_response.json()["access_token"]
        
        # Complete setup to activate account
        signup_result = signup_response.json()["data"]
        access_token = signup_result["tokens"]["access"]
        
        setup_response = await async_client.post(
            "/api/v1/core/accounts/setup",
            json={
                "workspace_name": "Super Admin Workspace",
                "company_name": "Super Admin Co",
                "company_slug": "super-admin-co"
            },
            headers={"Authorization": f"Bearer {access_token}"}
        )
        assert setup_response.status_code == 200
        
        # TODO: In a real implementation, we'd need to grant super admin permissions
        # For now, we'll assume the first user has admin permissions
        return access_token
    
    @pytest_asyncio.fixture
    async def test_accounts(self, async_client: httpx.AsyncClient) -> list[Dict[str, Any]]:
        """Create multiple test accounts for listing tests"""
        accounts = []
        
        # Create 3 test accounts with different properties
        test_data = [
            {
                "email": "account1@test.com",
                "password": "TestPass123!",
                "first_name": "Account",
                "last_name": "One",
                "company_name": "Test Company 1"
            },
            {
                "email": "account2@example.in",  # Indian email for regional testing
                "password": "TestPass123!",
                "first_name": "Account",
                "last_name": "Two", 
                "company_name": "Test Company 2"
            },
            {
                "email": "account3@demo.org",
                "password": "TestPass123!",
                "first_name": "Account",
                "last_name": "Three",
                "company_name": "Demo Company 3"
            }
        ]
        
        for data in test_data:
            # Signup
            signup_response = await async_client.post(
                "/api/v1/core/accounts/public/signup",
                json={
                    "email": data["email"],
                    "password": data["password"],
                    "first_name": data["first_name"],
                    "last_name": data["last_name"]
                }
            )
            
            if signup_response.status_code == 200:
                signup_result = signup_response.json()["data"]
                access_token = signup_result["tokens"]["access"]
                
                # Setup account
                setup_response = await async_client.post(
                    "/api/v1/core/accounts/setup",
                    json={
                        "workspace_name": f"{data['company_name']} Workspace",
                        "company_name": data["company_name"],
                        "company_slug": data["company_name"].lower().replace(" ", "-")
                    },
                    headers={"Authorization": f"Bearer {access_token}"}
                )
                
                if setup_response.status_code == 200:
                    setup_result = setup_response.json()
                    accounts.append({
                        "account_id": signup_result["account"]["id"],
                        "email": data["email"],
                        "company_name": data["company_name"],
                        "access_token": access_token,
                        "account_data": signup_result["account"],
                        "setup_data": setup_result
                    })
        
        return accounts
    
    # ========================================================================
    # ACCOUNT LIST TESTS
    # ========================================================================
    
    @pytest.mark.asyncio
    async def test_list_accounts_success(
        self, 
        async_client: httpx.AsyncClient, 
        super_admin_token: str,
        test_accounts: list[Dict[str, Any]]
    ):
        """Test successful account listing"""
        response = await async_client.get(
            "/api/v1/core/accounts",
            headers={"Authorization": f"Bearer {super_admin_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify response structure
        assert data["success"] is True
        assert "data" in data
        assert "items" in data["data"]
        assert "total" in data["data"]
        assert "page" in data["data"]
        assert "page_size" in data["data"]
        assert "total_pages" in data["data"]
        assert "has_next" in data["data"]
        assert "has_prev" in data["data"]
        
        # Should have at least the test accounts plus super admin
        assert data["data"]["total"] >= len(test_accounts)
        assert len(data["data"]["items"]) >= len(test_accounts)
        
        # Verify item structure
        if data["data"]["items"]:
            item = data["data"]["items"][0]
            required_fields = [
                "id", "name", "slug", "status", "status_label", "status_semantic",
                "type", "subscription_tier", "country", "currency", "user_count",
                "workspace_count", "created_at", "updated_at", "created_at_display",
                "created_at_relative", "is_active", "has_workspaces"
            ]
            for field in required_fields:
                assert field in item, f"Missing field: {field}"
    
    @pytest.mark.asyncio
    async def test_list_accounts_pagination(
        self, 
        async_client: httpx.AsyncClient, 
        super_admin_token: str,
        test_accounts: list[Dict[str, Any]]
    ):
        """Test account listing with pagination"""
        # Test first page
        response1 = await async_client.get(
            "/api/v1/core/accounts?page=1&page_size=2",
            headers={"Authorization": f"Bearer {super_admin_token}"}
        )
        
        assert response1.status_code == 200
        data1 = response1.json()["data"]
        
        assert data1["page"] == 1
        assert data1["page_size"] == 2
        assert len(data1["items"]) <= 2
        
        # If we have more than 2 accounts, test second page
        if data1["total"] > 2:
            response2 = await async_client.get(
                "/api/v1/core/accounts?page=2&page_size=2",
                headers={"Authorization": f"Bearer {super_admin_token}"}
            )
            
            assert response2.status_code == 200
            data2 = response2.json()["data"]
            
            assert data2["page"] == 2
            assert data2["page_size"] == 2
            assert data2["has_prev"] is True
            
            # Items should be different from first page
            page1_ids = [item["id"] for item in data1["items"]]
            page2_ids = [item["id"] for item in data2["items"]]
            assert not any(id in page1_ids for id in page2_ids)
    
    @pytest.mark.asyncio
    async def test_list_accounts_search(
        self, 
        async_client: httpx.AsyncClient, 
        super_admin_token: str,
        test_accounts: list[Dict[str, Any]]
    ):
        """Test account listing with search"""
        if not test_accounts:
            pytest.skip("No test accounts available for search test")
        
        # Search by company name
        company_name = test_accounts[0]["company_name"]
        search_term = company_name.split()[0]  # First word of company name
        
        response = await async_client.get(
            f"/api/v1/core/accounts?search={search_term}",
            headers={"Authorization": f"Bearer {super_admin_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()["data"]
        
        # Should find at least the account we're searching for
        found_account = False
        for item in data["items"]:
            if search_term.lower() in item["name"].lower():
                found_account = True
                break
        
        assert found_account, f"Search term '{search_term}' not found in results"
    
    @pytest.mark.asyncio
    async def test_list_accounts_filter_by_status(
        self, 
        async_client: httpx.AsyncClient, 
        super_admin_token: str,
        test_accounts: list[Dict[str, Any]]
    ):
        """Test account listing with status filter"""
        response = await async_client.get(
            "/api/v1/core/accounts?status=active",
            headers={"Authorization": f"Bearer {super_admin_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()["data"]
        
        # All returned accounts should be active
        for item in data["items"]:
            assert item["status"] == "active"
    
    @pytest.mark.asyncio
    async def test_list_accounts_filter_by_country(
        self, 
        async_client: httpx.AsyncClient, 
        super_admin_token: str,
        test_accounts: list[Dict[str, Any]]
    ):
        """Test account listing with country filter"""
        response = await async_client.get(
            "/api/v1/core/accounts?country=IND",
            headers={"Authorization": f"Bearer {super_admin_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()["data"]
        
        # All returned accounts should be from India
        for item in data["items"]:
            assert item["country"] == "IND"
    
    @pytest.mark.asyncio
    async def test_list_accounts_sorting(
        self, 
        async_client: httpx.AsyncClient, 
        super_admin_token: str,
        test_accounts: list[Dict[str, Any]]
    ):
        """Test account listing with sorting"""
        # Test sort by name ascending
        response = await async_client.get(
            "/api/v1/core/accounts?sort_by=name&sort_order=asc",
            headers={"Authorization": f"Bearer {super_admin_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()["data"]
        
        if len(data["items"]) > 1:
            # Verify ascending order by name
            names = [item["name"] for item in data["items"]]
            assert names == sorted(names), "Accounts should be sorted by name in ascending order"
    
    @pytest.mark.asyncio
    async def test_list_accounts_without_permission(
        self, 
        async_client: httpx.AsyncClient,
        unique_email: str
    ):
        """Test that regular users cannot list accounts"""
        # Create a regular user (non-admin)
        signup_response = await async_client.post(
            "/api/v1/core/accounts/public/signup",
            json={
                "email": unique_email,
                "password": "TestPass123!",
                "first_name": "Regular",
                "last_name": "User"
            }
        )
        
        assert signup_response.status_code == 200
        access_token = signup_response.json()["data"]["tokens"]["access"]
        
        # Try to list accounts - should fail
        response = await async_client.get(
            "/api/v1/core/accounts",
            headers={"Authorization": f"Bearer {access_token}"}
        )
        
        # Should return 403 Forbidden due to lack of permissions
        assert response.status_code == 403
    
    @pytest.mark.asyncio
    async def test_list_accounts_unauthenticated(self, async_client: httpx.AsyncClient):
        """Test that unauthenticated requests are rejected"""
        response = await async_client.get("/api/v1/core/accounts")
        
        # Should return 401 Unauthorized
        assert response.status_code == 401
    
    # ========================================================================
    # ACCOUNT GET TESTS
    # ========================================================================
    
    @pytest.mark.asyncio
    async def test_get_account_success(
        self, 
        async_client: httpx.AsyncClient, 
        super_admin_token: str,
        test_accounts: list[Dict[str, Any]]
    ):
        """Test successful account retrieval"""
        if not test_accounts:
            pytest.skip("No test accounts available for get test")
        
        account_id = test_accounts[0]["account_id"]
        
        response = await async_client.get(
            f"/api/v1/core/accounts/{account_id}",
            headers={"Authorization": f"Bearer {super_admin_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify response structure
        assert data["success"] is True
        assert "data" in data
        
        account_data = data["data"]
        required_fields = [
            "id", "name", "slug", "display_name", "type", "status",
            "subscription_tier", "created_at", "updated_at", "country",
            "currency", "timezone", "language", "user_count", "workspace_count"
        ]
        
        for field in required_fields:
            assert field in account_data, f"Missing field: {field}"
        
        # Verify the account ID matches
        assert account_data["id"] == account_id
        
        # Verify statistics are included
        assert isinstance(account_data["user_count"], int)
        assert isinstance(account_data["workspace_count"], int)
        assert account_data["user_count"] >= 1  # At least the admin user
        assert account_data["workspace_count"] >= 1  # At least one workspace
    
    @pytest.mark.asyncio
    async def test_get_account_not_found(
        self, 
        async_client: httpx.AsyncClient, 
        super_admin_token: str
    ):
        """Test getting non-existent account"""
        fake_account_id = str(uuid4())
        
        response = await async_client.get(
            f"/api/v1/core/accounts/{fake_account_id}",
            headers={"Authorization": f"Bearer {super_admin_token}"}
        )
        
        # Should return 404 Not Found
        assert response.status_code == 404
        data = response.json()
        assert "not found" in data["detail"].lower()
    
    @pytest.mark.asyncio
    async def test_get_account_invalid_uuid(
        self, 
        async_client: httpx.AsyncClient, 
        super_admin_token: str
    ):
        """Test getting account with invalid UUID format"""
        response = await async_client.get(
            "/api/v1/core/accounts/invalid-uuid",
            headers={"Authorization": f"Bearer {super_admin_token}"}
        )
        
        # Should return 422 Unprocessable Entity for invalid UUID
        assert response.status_code == 422
    
    @pytest.mark.asyncio
    async def test_get_account_without_permission(
        self, 
        async_client: httpx.AsyncClient,
        unique_email: str,
        test_accounts: list[Dict[str, Any]]
    ):
        """Test that regular users cannot get account details"""
        if not test_accounts:
            pytest.skip("No test accounts available for permission test")
        
        # Create a regular user (non-admin)
        signup_response = await async_client.post(
            "/api/v1/core/accounts/public/signup",
            json={
                "email": unique_email,
                "password": "TestPass123!",
                "first_name": "Regular",
                "last_name": "User"
            }
        )
        
        assert signup_response.status_code == 200
        access_token = signup_response.json()["data"]["tokens"]["access"]
        
        account_id = test_accounts[0]["account_id"]
        
        # Try to get account details - should fail
        response = await async_client.get(
            f"/api/v1/core/accounts/{account_id}",
            headers={"Authorization": f"Bearer {access_token}"}
        )
        
        # Should return 403 Forbidden due to lack of permissions
        assert response.status_code == 403
    
    @pytest.mark.asyncio
    async def test_get_account_unauthenticated(
        self, 
        async_client: httpx.AsyncClient,
        test_accounts: list[Dict[str, Any]]
    ):
        """Test that unauthenticated requests are rejected"""
        if not test_accounts:
            pytest.skip("No test accounts available for auth test")
        
        account_id = test_accounts[0]["account_id"]
        
        response = await async_client.get(f"/api/v1/core/accounts/{account_id}")
        
        # Should return 401 Unauthorized
        assert response.status_code == 401
    
    # ========================================================================
    # EDGE CASES AND ERROR HANDLING
    # ========================================================================
    
    @pytest.mark.asyncio
    async def test_list_accounts_large_page_size(
        self, 
        async_client: httpx.AsyncClient, 
        super_admin_token: str
    ):
        """Test account listing with maximum page size"""
        response = await async_client.get(
            "/api/v1/core/accounts?page_size=100",
            headers={"Authorization": f"Bearer {super_admin_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()["data"]
        assert data["page_size"] == 100
        assert len(data["items"]) <= 100
    
    @pytest.mark.asyncio
    async def test_list_accounts_invalid_page_size(
        self, 
        async_client: httpx.AsyncClient, 
        super_admin_token: str
    ):
        """Test account listing with invalid page size"""
        response = await async_client.get(
            "/api/v1/core/accounts?page_size=0",
            headers={"Authorization": f"Bearer {super_admin_token}"}
        )
        
        # Should return 422 for validation error
        assert response.status_code == 422
    
    @pytest.mark.asyncio
    async def test_list_accounts_empty_search(
        self, 
        async_client: httpx.AsyncClient, 
        super_admin_token: str
    ):
        """Test account listing with empty search that returns no results"""
        response = await async_client.get(
            "/api/v1/core/accounts?search=nonexistentcompanyname12345",
            headers={"Authorization": f"Bearer {super_admin_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()["data"]
        
        # Should return empty results
        assert data["total"] == 0
        assert len(data["items"]) == 0
        assert data["has_next"] is False
        assert data["has_prev"] is False


if __name__ == "__main__":
    # Run tests using pytest
    pytest.main([__file__, "-v"])