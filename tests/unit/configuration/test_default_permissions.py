"""
Unit Tests for Default Permissions Configuration

Tests the default permissions system and helper functions.
"""

import pytest
from core_platform.configuration.default_permissions import (
    DEFAULT_AUTHENTICATED_PERMISSIONS,
    RESTRICTED_READ_PERMISSIONS,
    is_default_permission,
    get_default_permissions,
    get_restricted_permissions,
    get_permission_category,
    get_permission_description
)


class TestDefaultPermissions:
    """Test default permissions configuration."""

    def test_default_permissions_defined(self):
        """Test that default permissions are properly defined."""
        assert len(DEFAULT_AUTHENTICATED_PERMISSIONS) > 0
        assert 'account.read' in DEFAULT_AUTHENTICATED_PERMISSIONS
        assert 'workspace.read' in DEFAULT_AUTHENTICATED_PERMISSIONS
        assert 'user.read' in DEFAULT_AUTHENTICATED_PERMISSIONS

    def test_restricted_permissions_defined(self):
        """Test that restricted permissions are properly defined."""
        assert len(RESTRICTED_READ_PERMISSIONS) > 0
        assert 'user.salary.read' in RESTRICTED_READ_PERMISSIONS
        assert 'audit.read' in RESTRICTED_READ_PERMISSIONS

    def test_no_overlap_between_default_and_restricted(self):
        """Test that default and restricted permissions don't overlap."""
        overlap = set(DEFAULT_AUTHENTICATED_PERMISSIONS) & set(RESTRICTED_READ_PERMISSIONS)
        assert len(overlap) == 0, f"Overlap found: {overlap}"

    def test_no_write_permissions_in_defaults(self):
        """Test that default permissions don't include write operations."""
        for perm in DEFAULT_AUTHENTICATED_PERMISSIONS:
            assert '.create' not in perm, f"{perm} is a write permission"
            assert '.update' not in perm, f"{perm} is a write permission"
            assert '.delete' not in perm, f"{perm} is a write permission"
            assert '.manage' not in perm, f"{perm} is a write permission"

    def test_is_default_permission(self):
        """Test is_default_permission function."""
        # Default permissions
        assert is_default_permission('account.read') is True
        assert is_default_permission('workspace.read') is True
        assert is_default_permission('user.read') is True

        # Non-default permissions
        assert is_default_permission('user.create') is False
        assert is_default_permission('workspace.update') is False
        assert is_default_permission('user.salary.read') is False

    def test_get_default_permissions_returns_copy(self):
        """Test get_default_permissions returns a copy, not reference."""
        perms1 = get_default_permissions()
        perms2 = get_default_permissions()

        # Should be equal
        assert perms1 == perms2

        # But not the same object
        assert perms1 is not perms2

        # Modifying one doesn't affect the other
        perms1.append('test.permission')
        assert 'test.permission' not in perms2

    def test_get_restricted_permissions(self):
        """Test get_restricted_permissions function."""
        restricted = get_restricted_permissions()

        assert len(restricted) > 0
        assert 'user.salary.read' in restricted
        assert 'audit.read' in restricted

    def test_get_permission_category(self):
        """Test permission categorization."""
        # Default
        assert get_permission_category('account.read') == 'default'
        assert get_permission_category('workspace.read') == 'default'

        # Restricted read
        assert get_permission_category('user.salary.read') == 'restricted_read'

        # Write
        assert get_permission_category('user.create') == 'write'
        assert get_permission_category('workspace.update') == 'write'
        assert get_permission_category('department.delete') == 'write'

        # Approval
        assert get_permission_category('capex.approve') == 'approval'
        assert get_permission_category('proposal.reject') == 'approval'

        # Admin
        assert get_permission_category('workspace.admin') == 'admin'
        assert get_permission_category('system.manage') == 'admin'

        # Other read
        assert get_permission_category('custom.read') == 'read'

    def test_get_permission_description(self):
        """Test getting permission descriptions."""
        # Known permissions
        desc = get_permission_description('account.read')
        assert 'account' in desc.lower()

        # Unknown permissions get default format
        desc = get_permission_description('unknown.permission')
        assert 'unknown.permission' in desc

    def test_all_default_permissions_have_descriptions(self):
        """Test that all default permissions have descriptions."""
        for perm in DEFAULT_AUTHENTICATED_PERMISSIONS:
            desc = get_permission_description(perm)
            assert desc is not None
            assert len(desc) > 0
            assert 'Permission:' not in desc  # Should have actual description

    def test_default_permissions_are_read_only(self):
        """Test that all default permissions are read-only operations."""
        for perm in DEFAULT_AUTHENTICATED_PERMISSIONS:
            # Should end with .read or be specific read operations
            assert '.read' in perm or perm == 'knowledge.read', \
                f"{perm} doesn't appear to be a read-only permission"


@pytest.mark.asyncio
class TestDefaultPermissionsIntegration:
    """Test default permissions integration with auth system."""

    async def test_authenticated_user_has_default_permissions(
        self,
        async_client: AsyncClient,
        regular_user_token
    ):
        """Test that authenticated users automatically have default permissions."""
        # Login and check token claims
        response = await async_client.post(
            "/api/v1/auth/login",
            json={
                "email": "user@test.com",
                "password": "Test@123"
            }
        )

        assert response.status_code == 200
        data = response.json()

        # Token should include default permissions
        permissions = data.get('user', {}).get('permissions', [])

        # Check all default permissions are included
        for default_perm in DEFAULT_AUTHENTICATED_PERMISSIONS:
            assert default_perm in permissions, \
                f"Default permission {default_perm} missing from token"

    async def test_user_without_roles_can_read(
        self,
        async_client: AsyncClient,
        user_no_roles_headers
    ):
        """Test that users without roles can still access read endpoints."""
        # Try to list workspaces (requires workspace.read - default permission)
        response = await async_client.get(
            "/api/v1/core/workspaces",
            headers=user_no_roles_headers
        )

        # Should succeed because workspace.read is default
        assert response.status_code == 200

    async def test_user_without_roles_cannot_write(
        self,
        async_client: AsyncClient,
        user_no_roles_headers
    ):
        """Test that users without roles cannot perform write operations."""
        # Try to create workspace (requires workspace.create - NOT default)
        response = await async_client.post(
            "/api/v1/core/workspaces",
            headers=user_no_roles_headers,
            json={
                "name": "Test Workspace",
                "slug": "test-ws"
            }
        )

        # Should be denied (403 Forbidden)
        assert response.status_code == 403

    async def test_default_permission_fast_path(
        self,
        async_client: AsyncClient,
        auth_headers
    ):
        """Test that default permissions use fast path (no DB query)."""
        # Multiple requests with default permissions should be fast
        # This is a performance test - checks that system doesn't query DB for defaults

        import time
        start = time.time()

        for _ in range(10):
            response = await async_client.get(
                "/api/v1/core/workspaces",
                headers=auth_headers
            )
            assert response.status_code == 200

        elapsed = time.time() - start

        # 10 requests should complete quickly (under 2 seconds)
        # If querying DB each time, would be slower
        assert elapsed < 2.0, f"Default permission checks too slow: {elapsed}s"


# Test Fixtures

@pytest.fixture
def regular_user_token(async_session):
    """Create token for regular user with no roles."""
    # This would need proper implementation based on your auth setup
    pass

@pytest.fixture
def user_no_roles_headers(regular_user_token):
    """Headers for user with no assigned roles."""
    return {
        "Authorization": f"Bearer {regular_user_token}"
    }

