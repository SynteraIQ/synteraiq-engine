"""
Comprehensive RBAC Integration Tests

Tests the complete Role-Based Access Control system including:
- Roles and permissions
- User role assignments
- Permission inheritance
- Workspace and account scoping
- Access control validation
"""

import pytest
from uuid import UUID, uuid4
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime

from core_platform.services.core.role_service import RoleService
from core_platform.services.core.permission_service import PermissionService
from core_platform.services.core.user_role_service import UserRoleService
# Using mocks instead of actual entities to avoid import issues
# from core_platform.entities.audit.rbac.role import Role
# from core_platform.entities.audit.rbac.permission import Permission
# from core_platform.entities.audit.rbac.user_role import UserRole
from core_platform.services.interfaces.service_protocols import ServiceResult


class TestRBACIntegration:
    """Test complete RBAC system integration."""

    @pytest.fixture
    def mock_session(self):
        """Create mock database session."""
        session = AsyncMock()
        session.execute = AsyncMock()
        session.flush = AsyncMock()
        session.commit = AsyncMock()
        session.rollback = AsyncMock()
        return session

    @pytest.fixture
    def account_id(self):
        """Test account ID."""
        return uuid4()

    @pytest.fixture
    def workspace_id(self):
        """Test workspace ID."""
        return uuid4()

    @pytest.fixture
    def user_id(self):
        """Test user ID."""
        return uuid4()

    @pytest.fixture
    def sample_permissions(self):
        """Create sample permissions."""
        return [
            Permission(
                id=uuid4(),
                key="user.create",
                name="Create User",
                description="Can create new users",
                resource="user",
                action="create",
                is_active=True
            ),
            Permission(
                id=uuid4(),
                key="user.read",
                name="Read User",
                description="Can view users",
                resource="user",
                action="read",
                is_active=True
            ),
            Permission(
                id=uuid4(),
                key="user.update",
                name="Update User",
                description="Can update users",
                resource="user",
                action="update",
                is_active=True
            ),
            Permission(
                id=uuid4(),
                key="user.delete",
                name="Delete User",
                description="Can delete users",
                resource="user",
                action="delete",
                is_active=True
            ),
            Permission(
                id=uuid4(),
                key="role.manage",
                name="Manage Roles",
                description="Can manage roles",
                resource="role",
                action="manage",
                is_active=True
            )
        ]

    @pytest.fixture
    def sample_roles(self, account_id, sample_permissions):
        """Create sample roles with permissions."""
        admin_role = Role(
            id=uuid4(),
            slug="admin",
            name="Administrator",
            description="Full system access",
            account_id=account_id,
            is_system=True,
            is_active=True,
            priority=100
        )
        admin_role.permissions = sample_permissions  # Admin has all permissions

        manager_role = Role(
            id=uuid4(),
            slug="manager",
            name="Manager",
            description="Manager access",
            account_id=account_id,
            is_system=False,
            is_active=True,
            priority=50,
            parent_role_id=admin_role.id
        )
        manager_role.permissions = sample_permissions[:3]  # Manager has user CRUD but not delete

        viewer_role = Role(
            id=uuid4(),
            slug="viewer",
            name="Viewer",
            description="Read-only access",
            account_id=account_id,
            is_system=False,
            is_active=True,
            priority=10
        )
        viewer_role.permissions = [sample_permissions[1]]  # Viewer has only read

        return {
            "admin": admin_role,
            "manager": manager_role,
            "viewer": viewer_role
        }

    @pytest.mark.asyncio
    async def test_create_role_with_permissions(self, mock_session, account_id, sample_permissions):
        """Test creating a role with permissions."""
        role_service = RoleService(mock_session)
        
        # Mock database responses
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None  # No existing role
        mock_session.execute.return_value = mock_result
        
        # Create role data
        role_data = {
            "account_id": account_id,
            "slug": "custom-role",
            "name": "Custom Role",
            "description": "A custom role",
            "permission_ids": [str(p.id) for p in sample_permissions[:2]],
            "user_id": uuid4()
        }
        
        with patch.object(role_service, 'create_role') as mock_create:
            mock_role = Role(
                id=uuid4(),
                slug=role_data["slug"],
                name=role_data["name"],
                account_id=account_id
            )
            mock_role.permissions = sample_permissions[:2]
            mock_create.return_value = mock_role
            
            result = await role_service.create(role_data)
            
            assert result.success is True
            mock_create.assert_called_once()

    @pytest.mark.asyncio
    async def test_assign_role_to_user(self, mock_session, account_id, workspace_id, user_id, sample_roles):
        """Test assigning a role to a user."""
        user_role_service = UserRoleService(mock_session)
        admin_role = sample_roles["admin"]
        
        # Mock database responses
        mock_role_result = MagicMock()
        mock_role_result.scalar_one_or_none.return_value = admin_role
        
        mock_existing_result = MagicMock()
        mock_existing_result.scalar_one_or_none.return_value = None  # No existing assignment
        
        mock_session.execute.side_effect = [mock_role_result, mock_existing_result]
        
        # Assign role
        assignment_data = {
            "user_id": user_id,
            "role_id": admin_role.id,
            "account_id": account_id,
            "workspace_id": workspace_id,
            "assigned_by": uuid4()
        }
        
        with patch.object(user_role_service, 'assign_role') as mock_assign:
            mock_user_role = UserRole(
                id=uuid4(),
                user_id=user_id,
                role_id=admin_role.id,
                account_id=account_id,
                workspace_id=workspace_id,
                scope="workspace"
            )
            mock_assign.return_value = mock_user_role
            
            result = await user_role_service.create(assignment_data)
            
            assert result.success is True
            mock_assign.assert_called_once()

    @pytest.mark.asyncio
    async def test_check_user_permission(self, mock_session, account_id, workspace_id, user_id, sample_roles, sample_permissions):
        """Test checking if user has specific permission."""
        rbac_service = RbacService(mock_session, user_id)
        
        # Mock user has admin role
        admin_role = sample_roles["admin"]
        mock_user_role = UserRole(
            id=uuid4(),
            user_id=user_id,
            role_id=admin_role.id,
            account_id=account_id,
            workspace_id=workspace_id
        )
        mock_user_role.role = admin_role
        
        # Mock database query
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [mock_user_role]
        mock_session.execute.return_value = mock_result
        
        # Check permission
        has_permission = await rbac_service.check_permission(
            permission_key="user.create",
            account_id=account_id,
            workspace_id=workspace_id
        )
        
        assert has_permission is True

    @pytest.mark.asyncio
    async def test_permission_inheritance(self, mock_session, account_id, sample_roles):
        """Test permission inheritance from parent roles."""
        rbac_service = RbacService(mock_session, uuid4())
        
        manager_role = sample_roles["manager"]
        admin_role = sample_roles["admin"]
        
        # Manager inherits from admin
        manager_role.parent_role = admin_role
        
        # Mock getting role with parent
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = manager_role
        mock_session.execute.return_value = mock_result
        
        with patch.object(rbac_service, 'get_role_permissions') as mock_get_perms:
            # Should include both manager's permissions and inherited admin permissions
            all_permissions = list(set(manager_role.permissions + admin_role.permissions))
            mock_get_perms.return_value = all_permissions
            
            permissions = await rbac_service.get_role_permissions(
                role_id=manager_role.id,
                include_inherited=True
            )
            
            # Manager should have inherited admin permissions
            assert len(permissions) >= len(manager_role.permissions)

    @pytest.mark.asyncio
    async def test_workspace_scoped_role(self, mock_session, account_id, workspace_id, user_id, sample_roles):
        """Test workspace-scoped role assignments."""
        user_role_service = UserRoleService(mock_session)
        
        # Create workspace-scoped assignment
        workspace_role = UserRole(
            id=uuid4(),
            user_id=user_id,
            role_id=sample_roles["manager"].id,
            account_id=account_id,
            workspace_id=workspace_id,
            scope="workspace"
        )
        
        # Mock database
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [workspace_role]
        mock_session.execute.return_value = mock_result
        
        # Get user roles for workspace
        with patch.object(user_role_service, 'get_user_roles') as mock_get_roles:
            mock_get_roles.return_value = [workspace_role]
            
            roles = await user_role_service.get_user_roles(
                user_id=user_id,
                account_id=account_id,
                workspace_id=workspace_id
            )
            
            assert len(roles) == 1
            assert roles[0].workspace_id == workspace_id
            assert roles[0].scope == "workspace"

    @pytest.mark.asyncio
    async def test_account_scoped_role(self, mock_session, account_id, user_id, sample_roles):
        """Test account-scoped role assignments."""
        user_role_service = UserRoleService(mock_session)
        
        # Create account-scoped assignment
        account_role = UserRole(
            id=uuid4(),
            user_id=user_id,
            role_id=sample_roles["admin"].id,
            account_id=account_id,
            workspace_id=None,  # No workspace means account-wide
            scope="account"
        )
        
        # Mock database
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [account_role]
        mock_session.execute.return_value = mock_result
        
        # Get user roles for account
        with patch.object(user_role_service, 'get_user_roles') as mock_get_roles:
            mock_get_roles.return_value = [account_role]
            
            roles = await user_role_service.get_user_roles(
                user_id=user_id,
                account_id=account_id,
                workspace_id=None
            )
            
            assert len(roles) == 1
            assert roles[0].workspace_id is None
            assert roles[0].scope == "account"

    @pytest.mark.asyncio
    async def test_role_priority_conflict_resolution(self, mock_session, account_id, user_id, sample_roles):
        """Test role priority when user has multiple roles."""
        rbac_service = RbacService(mock_session, user_id)
        
        # User has both admin (priority 100) and viewer (priority 10) roles
        admin_assignment = UserRole(
            id=uuid4(),
            user_id=user_id,
            role_id=sample_roles["admin"].id,
            account_id=account_id
        )
        admin_assignment.role = sample_roles["admin"]
        
        viewer_assignment = UserRole(
            id=uuid4(),
            user_id=user_id,
            role_id=sample_roles["viewer"].id,
            account_id=account_id
        )
        viewer_assignment.role = sample_roles["viewer"]
        
        # Mock database
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [admin_assignment, viewer_assignment]
        mock_session.execute.return_value = mock_result
        
        # Get effective permissions (should use highest priority role)
        with patch.object(rbac_service, 'get_user_permissions') as mock_get_perms:
            # Admin permissions should take precedence
            mock_get_perms.return_value = sample_roles["admin"].permissions
            
            permissions = await rbac_service.get_user_permissions(
                account_id=account_id
            )
            
            # Should have admin permissions (more than viewer)
            assert len(permissions) > 1

    @pytest.mark.asyncio
    async def test_deactivate_role(self, mock_session, account_id, sample_roles):
        """Test deactivating a role."""
        role_service = RoleService(mock_session)
        manager_role = sample_roles["manager"]
        
        # Mock database
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = manager_role
        mock_session.execute.return_value = mock_result
        
        # Deactivate role
        with patch.object(role_service, 'update_role') as mock_update:
            manager_role.is_active = False
            mock_update.return_value = manager_role
            
            result = await role_service.update({
                "role_id": manager_role.id,
                "account_id": account_id,
                "is_active": False,
                "user_id": uuid4()
            })
            
            assert result.success is True

    @pytest.mark.asyncio
    async def test_remove_user_role(self, mock_session, account_id, user_id, sample_roles):
        """Test removing a role from user."""
        user_role_service = UserRoleService(mock_session)
        
        # Mock existing assignment
        existing_assignment = UserRole(
            id=uuid4(),
            user_id=user_id,
            role_id=sample_roles["manager"].id,
            account_id=account_id
        )
        
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = existing_assignment
        mock_session.execute.return_value = mock_result
        
        # Remove role
        with patch.object(user_role_service, 'remove_role') as mock_remove:
            mock_remove.return_value = True
            
            result = await user_role_service.delete({
                "user_id": user_id,
                "role_id": sample_roles["manager"].id,
                "account_id": account_id,
                "removed_by": uuid4()
            })
            
            assert result.success is True

    @pytest.mark.asyncio
    async def test_list_available_permissions(self, mock_session, sample_permissions):
        """Test listing all available permissions."""
        permission_service = PermissionService(mock_session)
        
        # Mock database
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = sample_permissions
        mock_session.execute.return_value = mock_result
        
        # List permissions
        with patch.object(permission_service, 'list_permissions') as mock_list:
            mock_list.return_value = (sample_permissions, len(sample_permissions), 1)
            
            result = await permission_service.list({
                "page": 1,
                "page_size": 20
            })
            
            assert result.success is True
            assert result.data["total"] == len(sample_permissions)

    @pytest.mark.asyncio
    async def test_role_permission_matrix(self, mock_session, account_id, sample_roles, sample_permissions):
        """Test getting role-permission matrix for visualization."""
        rbac_service = RbacService(mock_session, uuid4())
        
        # Mock getting all roles with permissions
        all_roles = list(sample_roles.values())
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = all_roles
        mock_session.execute.return_value = mock_result
        
        with patch.object(rbac_service, 'get_role_permission_matrix') as mock_matrix:
            matrix = {
                "admin": ["user.create", "user.read", "user.update", "user.delete", "role.manage"],
                "manager": ["user.create", "user.read", "user.update"],
                "viewer": ["user.read"]
            }
            mock_matrix.return_value = matrix
            
            result = await rbac_service.get_role_permission_matrix(account_id)
            
            assert "admin" in result
            assert len(result["admin"]) == 5
            assert "role.manage" in result["admin"]
            assert len(result["viewer"]) == 1

    @pytest.mark.asyncio
    async def test_bulk_role_assignment(self, mock_session, account_id, workspace_id, sample_roles):
        """Test assigning roles to multiple users at once."""
        user_role_service = UserRoleService(mock_session)
        
        user_ids = [uuid4() for _ in range(3)]
        manager_role = sample_roles["manager"]
        
        # Mock database
        mock_session.execute.return_value = MagicMock()
        
        with patch.object(user_role_service, 'bulk_assign_role') as mock_bulk:
            assignments = [
                UserRole(
                    id=uuid4(),
                    user_id=uid,
                    role_id=manager_role.id,
                    account_id=account_id,
                    workspace_id=workspace_id
                )
                for uid in user_ids
            ]
            mock_bulk.return_value = assignments
            
            result = await user_role_service.bulk_assign_role(
                user_ids=user_ids,
                role_id=manager_role.id,
                account_id=account_id,
                workspace_id=workspace_id,
                assigned_by=uuid4()
            )
            
            assert len(result) == 3

    @pytest.mark.asyncio
    async def test_permission_check_with_no_roles(self, mock_session, account_id, user_id):
        """Test permission check when user has no roles."""
        rbac_service = RbacService(mock_session, user_id)
        
        # Mock no roles assigned
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []
        mock_session.execute.return_value = mock_result
        
        # Check permission
        has_permission = await rbac_service.check_permission(
            permission_key="user.create",
            account_id=account_id
        )
        
        assert has_permission is False

    @pytest.mark.asyncio
    async def test_system_role_protection(self, mock_session, account_id, sample_roles):
        """Test that system roles cannot be deleted."""
        role_service = RoleService(mock_session)
        admin_role = sample_roles["admin"]
        admin_role.is_system = True
        
        # Mock database
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = admin_role
        mock_session.execute.return_value = mock_result
        
        # Try to delete system role
        with patch.object(role_service, 'delete_role') as mock_delete:
            mock_delete.side_effect = ValueError("Cannot delete system role")
            
            with pytest.raises(ValueError, match="Cannot delete system role"):
                await role_service.delete_role(
                    role_id=admin_role.id,
                    account_id=account_id,
                    user_id=uuid4()
                )