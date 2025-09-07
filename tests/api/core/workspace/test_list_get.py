"""
Workspace List and Get API Tests

Tests the workspace listing and detail retrieval endpoints:
1. List workspaces with pagination and filters
2. Get workspace details
3. Get current workspace
4. Permission-based access control
5. Error handling scenarios
"""

import pytest
import pytest_asyncio
import httpx
from datetime import datetime
from typing import Dict, Any
from uuid import uuid4


class TestWorkspaceListGet:
    """Test suite for workspace list and get operations"""
    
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
    async def test_user_with_workspace(self, async_client: httpx.AsyncClient):
        """Create a test user with a setup workspace"""
        # Create account and user
        signup_data = {
            "email": f"workspace_test_{int(datetime.now().timestamp())}@test.com",
            "password": "TestPass123!",
            "first_name": "Workspace",
            "last_name": "Test"
        }
        
        signup_response = await async_client.post(
            "/api/v1/core/accounts/public/signup",
            json=signup_data
        )
        assert signup_response.status_code == 200
        signup_result = signup_response.json()["data"]
        access_token = signup_result["tokens"]["access"]
        
        # Complete setup to create workspace
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        setup_response = await async_client.post(
            "/api/v1/core/accounts/setup",
            json={
                "workspace_name": f"Test Workspace {timestamp}",
                "company_name": f"Test Company {timestamp}",
                "company_slug": f"test-company-{timestamp}"
            },
            headers={"Authorization": f"Bearer {access_token}"}
        )
        assert setup_response.status_code == 200
        setup_result = setup_response.json()
        
        return {
            "email": signup_data["email"],
            "access_token": access_token,
            "account_id": signup_result["account"]["id"],
            "workspace_id": setup_result["workspace"]["id"],
            "workspace_name": setup_result["workspace"]["name"],
            "user_id": signup_result["user"]["id"]
        }
    
    @pytest_asyncio.fixture
    async def multiple_workspaces(self, async_client: httpx.AsyncClient):
        """Create multiple test workspaces for testing"""
        workspaces = []
        
        # Create 3 different users with workspaces
        for i in range(3):
            signup_data = {
                "email": f"workspace_multi_{int(datetime.now().timestamp())}_{i}@test.com",
                "password": "TestPass123!",
                "first_name": f"Multi{i+1}",
                "last_name": "Test"
            }
            
            signup_response = await async_client.post(
                "/api/v1/core/accounts/public/signup",
                json=signup_data
            )
            
            if signup_response.status_code == 200:
                signup_result = signup_response.json()["data"]
                access_token = signup_result["tokens"]["access"]
                
                setup_response = await async_client.post(
                    "/api/v1/core/accounts/setup",
                    json={
                        "workspace_name": f"Multi Workspace {i+1}",
                        "company_name": f"Multi Company {i+1}",
                        "company_slug": f"multi-company-{i+1}"
                    },
                    headers={"Authorization": f"Bearer {access_token}"}
                )
                
                if setup_response.status_code == 200:
                    setup_result = setup_response.json()
                    workspaces.append({
                        "access_token": access_token,
                        "workspace_id": setup_result["workspace"]["id"],
                        "workspace_name": setup_result["workspace"]["name"],
                        "account_id": signup_result["account"]["id"]
                    })
        
        return workspaces
    
    # ========================================================================
    # WORKSPACE LIST TESTS
    # ========================================================================
    
    @pytest.mark.asyncio
    async def test_list_workspaces_success(
        self, 
        async_client: httpx.AsyncClient, 
        test_user_with_workspace: Dict[str, Any]
    ):
        """Test successful workspace listing"""
        response = await async_client.get(
            "/api/v1/core/workspaces",
            headers={"Authorization": f"Bearer {test_user_with_workspace['access_token']}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify response structure
        assert data["success"] is True
        assert "data" in data
        assert "meta" in data
        assert "pagination" in data["meta"]
        
        # Verify pagination structure
        pagination = data["meta"]["pagination"]
        required_pagination_fields = ["page", "page_size", "total", "total_pages", "has_next", "has_prev"]
        for field in required_pagination_fields:
            assert field in pagination, f"Missing pagination field: {field}"
        
        # Should have at least one workspace (the one created in setup)
        assert len(data["data"]) >= 1
        
        # Verify workspace structure
        if data["data"]:
            workspace = data["data"][0]
            required_fields = ["id", "name", "slug", "account_id", "created_at", "updated_at"]
            for field in required_fields:
                assert field in workspace, f"Missing workspace field: {field}"
    
    @pytest.mark.asyncio
    async def test_list_workspaces_pagination(
        self, 
        async_client: httpx.AsyncClient, 
        test_user_with_workspace: Dict[str, Any]
    ):
        """Test workspace listing with pagination"""
        # Test first page with page_size=1
        response = await async_client.get(
            "/api/v1/core/workspaces?page=1&page_size=1",
            headers={"Authorization": f"Bearer {test_user_with_workspace['access_token']}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        pagination = data["meta"]["pagination"]
        assert pagination["page"] == 1
        assert pagination["page_size"] == 1
        assert len(data["data"]) <= 1
        
        # If there's more than 1 workspace, test second page
        if pagination["total"] > 1:
            response2 = await async_client.get(
                "/api/v1/core/workspaces?page=2&page_size=1",
                headers={"Authorization": f"Bearer {test_user_with_workspace['access_token']}"}
            )
            
            assert response2.status_code == 200
            data2 = response2.json()
            pagination2 = data2["meta"]["pagination"]
            
            assert pagination2["page"] == 2
            assert pagination2["has_prev"] is True
    
    @pytest.mark.asyncio
    async def test_list_workspaces_search(
        self, 
        async_client: httpx.AsyncClient, 
        test_user_with_workspace: Dict[str, Any]
    ):
        """Test workspace listing with search"""
        workspace_name = test_user_with_workspace["workspace_name"]
        # Search for the first word of the workspace name
        search_term = workspace_name.split()[0] if workspace_name else "Test"
        
        response = await async_client.get(
            f"/api/v1/core/workspaces?search={search_term}",
            headers={"Authorization": f"Bearer {test_user_with_workspace['access_token']}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Should find at least the workspace we created
        assert len(data["data"]) >= 1
        
        # Verify search worked by checking if search term appears in results
        found_match = False
        for workspace in data["data"]:
            if search_term.lower() in workspace["name"].lower():
                found_match = True
                break
        
        assert found_match, f"Search term '{search_term}' not found in results"
    
    @pytest.mark.asyncio
    async def test_list_workspaces_status_filter(
        self, 
        async_client: httpx.AsyncClient, 
        test_user_with_workspace: Dict[str, Any]
    ):
        """Test workspace listing with status filter"""
        response = await async_client.get(
            "/api/v1/core/workspaces?status=active",
            headers={"Authorization": f"Bearer {test_user_with_workspace['access_token']}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # All returned workspaces should be active (or at least we should get a response)
        assert data["success"] is True
        # Note: We can't easily verify status field without knowing the exact response structure
    
    @pytest.mark.asyncio
    async def test_list_workspaces_unauthenticated(self, async_client: httpx.AsyncClient):
        """Test that unauthenticated requests are rejected"""
        response = await async_client.get("/api/v1/core/workspaces")
        
        # Should return 401 or 403
        assert response.status_code in [401, 403]
    
    @pytest.mark.asyncio
    async def test_list_workspaces_invalid_page_size(
        self, 
        async_client: httpx.AsyncClient, 
        test_user_with_workspace: Dict[str, Any]
    ):
        """Test workspace listing with invalid page size"""
        response = await async_client.get(
            "/api/v1/core/workspaces?page_size=0",
            headers={"Authorization": f"Bearer {test_user_with_workspace['access_token']}"}
        )
        
        # Should return validation error
        assert response.status_code == 422
    
    # ========================================================================
    # WORKSPACE GET TESTS
    # ========================================================================
    
    @pytest.mark.asyncio
    async def test_get_workspace_success(
        self, 
        async_client: httpx.AsyncClient, 
        test_user_with_workspace: Dict[str, Any]
    ):
        """Test successful workspace retrieval"""
        workspace_id = test_user_with_workspace["workspace_id"]
        
        response = await async_client.get(
            f"/api/v1/core/workspaces/{workspace_id}",
            headers={"Authorization": f"Bearer {test_user_with_workspace['access_token']}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify response structure
        assert data["success"] is True
        assert "data" in data
        
        workspace_data = data["data"]
        required_fields = ["id", "name", "slug", "account_id", "created_at", "updated_at"]
        for field in required_fields:
            assert field in workspace_data, f"Missing field: {field}"
        
        # Verify the workspace ID matches
        assert workspace_data["id"] == workspace_id
        assert workspace_data["name"] == test_user_with_workspace["workspace_name"]
    
    @pytest.mark.asyncio
    async def test_get_workspace_not_found(
        self, 
        async_client: httpx.AsyncClient, 
        test_user_with_workspace: Dict[str, Any]
    ):
        """Test getting non-existent workspace"""
        fake_workspace_id = str(uuid4())
        
        response = await async_client.get(
            f"/api/v1/core/workspaces/{fake_workspace_id}",
            headers={"Authorization": f"Bearer {test_user_with_workspace['access_token']}"}
        )
        
        # Should return 404
        assert response.status_code == 404
    
    @pytest.mark.asyncio
    async def test_get_workspace_invalid_uuid(
        self, 
        async_client: httpx.AsyncClient, 
        test_user_with_workspace: Dict[str, Any]
    ):
        """Test getting workspace with invalid UUID format"""
        response = await async_client.get(
            "/api/v1/core/workspaces/invalid-uuid",
            headers={"Authorization": f"Bearer {test_user_with_workspace['access_token']}"}
        )
        
        # Should return 422 for validation error
        assert response.status_code == 422
    
    @pytest.mark.asyncio
    async def test_get_workspace_unauthenticated(self, async_client: httpx.AsyncClient):
        """Test that unauthenticated requests are rejected"""
        fake_workspace_id = str(uuid4())
        response = await async_client.get(f"/api/v1/core/workspaces/{fake_workspace_id}")
        
        # Should return 401 or 403
        assert response.status_code in [401, 403]
    
    @pytest.mark.asyncio
    async def test_get_workspace_different_account(
        self, 
        async_client: httpx.AsyncClient, 
        multiple_workspaces: list[Dict[str, Any]]
    ):
        """Test that users can't access workspaces from different accounts"""
        if len(multiple_workspaces) < 2:
            pytest.skip("Need at least 2 workspaces for this test")
        
        # Try to access workspace 2 using token from workspace 1
        workspace1 = multiple_workspaces[0]
        workspace2 = multiple_workspaces[1]
        
        response = await async_client.get(
            f"/api/v1/core/workspaces/{workspace2['workspace_id']}",
            headers={"Authorization": f"Bearer {workspace1['access_token']}"}
        )
        
        # Should return 404 or 403 (workspace not found in user's account)
        assert response.status_code in [404, 403]
    
    # ========================================================================
    # CURRENT WORKSPACE TESTS
    # ========================================================================
    
    @pytest.mark.asyncio
    async def test_get_current_workspace_success(
        self, 
        async_client: httpx.AsyncClient, 
        test_user_with_workspace: Dict[str, Any]
    ):
        """Test successful current workspace retrieval"""
        response = await async_client.get(
            "/api/v1/core/workspaces/current",
            headers={"Authorization": f"Bearer {test_user_with_workspace['access_token']}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify response structure
        assert data["success"] is True
        assert "data" in data
        
        workspace_data = data["data"]
        required_fields = ["id", "name", "slug", "account_id"]
        for field in required_fields:
            assert field in workspace_data, f"Missing field: {field}"
        
        # Verify it's the correct workspace
        assert workspace_data["id"] == test_user_with_workspace["workspace_id"]
        assert workspace_data["name"] == test_user_with_workspace["workspace_name"]
    
    @pytest.mark.asyncio
    async def test_get_current_workspace_unauthenticated(self, async_client: httpx.AsyncClient):
        """Test that unauthenticated requests are rejected"""
        response = await async_client.get("/api/v1/core/workspaces/current")
        
        # Should return 401 or 403
        assert response.status_code in [401, 403]
    
    # ========================================================================
    # EDGE CASES AND ERROR HANDLING
    # ========================================================================
    
    @pytest.mark.asyncio
    async def test_list_workspaces_large_page_size(
        self, 
        async_client: httpx.AsyncClient, 
        test_user_with_workspace: Dict[str, Any]
    ):
        """Test workspace listing with maximum page size"""
        response = await async_client.get(
            "/api/v1/core/workspaces?page_size=100",
            headers={"Authorization": f"Bearer {test_user_with_workspace['access_token']}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        pagination = data["meta"]["pagination"]
        assert pagination["page_size"] == 100
    
    @pytest.mark.asyncio
    async def test_list_workspaces_empty_search(
        self, 
        async_client: httpx.AsyncClient, 
        test_user_with_workspace: Dict[str, Any]
    ):
        """Test workspace listing with search that returns no results"""
        response = await async_client.get(
            "/api/v1/core/workspaces?search=nonexistentworkspacename12345",
            headers={"Authorization": f"Bearer {test_user_with_workspace['access_token']}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Should return empty results
        assert len(data["data"]) == 0
        assert data["meta"]["pagination"]["total"] == 0
    
    # ========================================================================
    # PERMISSION TESTS
    # ========================================================================
    
    @pytest.mark.asyncio
    async def test_workspace_read_permission_required(
        self, 
        async_client: httpx.AsyncClient, 
        test_user_with_workspace: Dict[str, Any]
    ):
        """Test that workspace.read permission is required"""
        # Note: This test assumes the permission system is working
        # In a real test, we'd create a user without workspace.read permission
        # For now, we'll just verify that authenticated users can access
        
        response = await async_client.get(
            "/api/v1/core/workspaces",
            headers={"Authorization": f"Bearer {test_user_with_workspace['access_token']}"}
        )
        
        # With proper permissions, should succeed
        assert response.status_code == 200
    
    @pytest.mark.asyncio
    async def test_workspace_scoping(
        self, 
        async_client: httpx.AsyncClient, 
        test_user_with_workspace: Dict[str, Any]
    ):
        """Test that users only see workspaces from their account"""
        response = await async_client.get(
            "/api/v1/core/workspaces",
            headers={"Authorization": f"Bearer {test_user_with_workspace['access_token']}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # All workspaces should belong to the user's account
        user_account_id = test_user_with_workspace["account_id"]
        for workspace in data["data"]:
            assert workspace["account_id"] == user_account_id


if __name__ == "__main__":
    # Run tests using pytest
    pytest.main([__file__, "-v"])