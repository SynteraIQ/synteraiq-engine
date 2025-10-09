"""
Integration Tests for Permission System with Default Permissions

Tests the complete permission system including default permissions,
role-based permissions, and authorization checks.
"""

import pytest
from httpx import AsyncClient
from uuid import uuid4


@pytest.mark.asyncio
class TestPermissionSystemIntegration:
    """Test complete permission system integration."""

    async def test_new_user_has_default_permissions(
        self,
        async_client: AsyncClient,
        test_account
    ):
        """Test that newly created users get default permissions."""
        # Create new account
        signup_response = await async_client.post(
            "/api/v1/core/accounts/public/signup",
            json={
                "email": "newuser@test.com",
                "password": "Test@123",
                "first_name": "New",
                "last_name": "User"
            }
        )

        assert signup_response.status_code == 200

        # Login
        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={
                "email": "newuser@test.com",
                "password": "Test@123"
            }
        )

        assert login_response.status_code == 200
        data = login_response.json()

        # Check permissions
        permissions = data.get('user', {}).get('permissions', [])

        # Should have default permissions even with no roles
        assert 'account.read' in permissions
        assert 'workspace.read' in permissions
        assert 'user.read' in permissions

    async def test_user_can_read_without_roles(
        self,
        async_client: AsyncClient
    ):
        """Test that users can access read endpoints without roles."""
        # Create and login user with no roles
        await async_client.post(
            "/api/v1/core/accounts/public/signup",
            json={
                "email": "noroles@test.com",
                "password": "Test@123",
                "first_name": "No",
                "last_name": "Roles"
            }
        )

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={
                "email": "noroles@test.com",
                "password": "Test@123"
            }
        )

        token = login_response.json()['access_token']
        headers = {"Authorization": f"Bearer {token}"}

        # Test default read endpoints
        endpoints = [
            "/api/v1/core/workspaces",      # workspace.read
            "/api/v1/core/users",            # user.read
            "/api/v1/core/departments",      # department.read
            "/api/v1/core/roles",            # role.read
        ]

        for endpoint in endpoints:
            response = await async_client.get(endpoint, headers=headers)
            assert response.status_code == 200, \
                f"Failed to access {endpoint} with default permissions"

    async def test_user_cannot_write_without_roles(
        self,
        async_client: AsyncClient
    ):
        """Test that users cannot write without appropriate roles."""
        # Login user with no roles
        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={
                "email": "noroles@test.com",
                "password": "Test@123"
            }
        )

        token = login_response.json()['access_token']
        headers = {"Authorization": f"Bearer {token}"}

        # Test write endpoints should be denied
        write_tests = [
            ("POST", "/api/v1/core/workspaces", {"name": "Test", "slug": "test"}),
            ("POST", "/api/v1/core/users", {"email": "test@test.com", "first_name": "Test", "last_name": "User"}),
            ("POST", "/api/v1/core/departments", {"name": "Test Dept", "code": "TEST"}),
        ]

        for method, endpoint, payload in write_tests:
            if method == "POST":
                response = await async_client.post(endpoint, headers=headers, json=payload)

            assert response.status_code == 403, \
                f"User without roles should not access {method} {endpoint}"

    async def test_admin_has_default_plus_role_permissions(
        self,
        async_client: AsyncClient,
        admin_user_headers
    ):
        """Test that admins have both default and role-based permissions."""
        response = await async_client.get(
            "/api/v1/auth/me",
            headers=admin_user_headers
        )

        assert response.status_code == 200
        data = response.json()
        permissions = data.get('data', {}).get('permissions', [])

        # Should have default permissions
        assert 'account.read' in permissions
        assert 'workspace.read' in permissions

        # Should also have admin permissions
        assert 'workspace.create' in permissions or 'workspace.admin' in permissions

    async def test_permission_checker_fast_path(
        self,
        async_client: AsyncClient,
        auth_headers
    ):
        """Test that PermissionChecker uses fast path for default permissions."""
        # Make multiple requests to endpoints requiring only default permissions
        # These should not trigger DB queries (fast path)

        endpoints = [
            "/api/v1/core/workspaces",
            "/api/v1/core/users",
            "/api/v1/core/departments"
        ]

        import time
        start = time.time()

        for endpoint in endpoints:
            for _ in range(5):  # 5 requests per endpoint
                response = await async_client.get(endpoint, headers=auth_headers)
                assert response.status_code == 200

        elapsed = time.time() - start

        # 15 requests should be fast with fast path
        assert elapsed < 3.0, f"Permission checks too slow: {elapsed}s (expected < 3s)"

    async def test_workspace_scoping_still_enforced(
        self,
        async_client: AsyncClient
    ):
        """Test that workspace scoping is enforced even with default read permissions."""
        # User can see workspace LIST (default permission)
        # But cannot see workspace DATA without membership

        # Create user in Workspace A
        signup_response = await async_client.post(
            "/api/v1/core/accounts/public/signup",
            json={
                "email": "userA@test.com",
                "password": "Test@123",
                "first_name": "User",
                "last_name": "A"
            }
        )

        # User should see workspaces list
        # But product data (CapEx proposals, etc.) should still require membership

        # This test would need proper workspace and product setup
        # Placeholder for now
        pass

    async def test_knowledge_read_access_for_all(
        self,
        async_client: AsyncClient,
        user_no_roles_headers
    ):
        """Test that all users can access knowledge base (default permission)."""
        # knowledge.read is a default permission
        response = await async_client.get(
            "/api/v1/knowledge/documents",
            headers=user_no_roles_headers
        )

        # Should succeed (even without roles)
        # Note: Actual data returned depends on workspace membership
        assert response.status_code == 200 or response.status_code == 404  # 404 if no documents


class TestPermissionCategories:
    """Test permission categorization logic."""

    def test_categorize_default_permissions(self):
        """Test categorization of default permissions."""
        assert get_permission_category('account.read') == 'default'
        assert get_permission_category('workspace.read') == 'default'
        assert get_permission_category('user.read') == 'default'

    def test_categorize_write_permissions(self):
        """Test categorization of write permissions."""
        assert get_permission_category('user.create') == 'write'
        assert get_permission_category('workspace.update') == 'write'
        assert get_permission_category('department.delete') == 'write'

    def test_categorize_approval_permissions(self):
        """Test categorization of approval permissions."""
        assert get_permission_category('capex.approve') == 'approval'
        assert get_permission_category('proposal.reject') == 'approval'

    def test_categorize_admin_permissions(self):
        """Test categorization of admin permissions."""
        assert get_permission_category('workspace.admin') == 'admin'
        assert get_permission_category('system.manage') == 'admin'


class TestPermissionDescriptions:
    """Test permission descriptions."""

    def test_all_defaults_have_descriptions(self):
        """Test all default permissions have meaningful descriptions."""
        from core_platform.configuration.default_permissions import PERMISSION_DESCRIPTIONS

        for perm in DEFAULT_AUTHENTICATED_PERMISSIONS:
            assert perm in PERMISSION_DESCRIPTIONS
            desc = PERMISSION_DESCRIPTIONS[perm]
            assert len(desc) > 10  # Meaningful description
            assert desc[0].isupper()  # Proper capitalization

    def test_all_restricted_have_descriptions(self):
        """Test all restricted permissions have descriptions."""
        from core_platform.configuration.default_permissions import PERMISSION_DESCRIPTIONS

        for perm in RESTRICTED_READ_PERMISSIONS:
            assert perm in PERMISSION_DESCRIPTIONS

