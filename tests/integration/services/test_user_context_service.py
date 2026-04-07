"""
Integration tests for UserContextService

Tests the user context service with actual database interactions.
"""

import pytest
from uuid import uuid4
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.core.user_context_service import UserContextService
from core_platform.entities.core.user import User
from core_platform.entities.core.rbac import Role, Permission, RolePermission, UserRole
from core_platform.entities.core.memberships import WorkspaceMembership, DepartmentMembership
from core_platform.entities.core.workspace import Workspace
from core_platform.entities.core.department import Department


@pytest.fixture
async def admin_user(async_session: AsyncSession, test_account):
    """Create an admin user for testing"""
    # Create admin permission
    admin_permission = Permission(
        id=uuid4(),
        account_id=test_account.id,
        key="system.admin",
        description="System Admin - Full system access"
    )
    async_session.add(admin_permission)

    # Create admin role
    admin_role = Role(
        id=uuid4(),
        account_id=test_account.id,
        name="System Administrator",
        key="system.admin",
        description="System administrator role"
    )
    async_session.add(admin_role)

    # Link permission to role
    role_permission = RolePermission(
        id=uuid4(),
        account_id=test_account.id,
        role_id=admin_role.id,
        permission_id=admin_permission.id
    )
    async_session.add(role_permission)

    # Create admin user
    admin_user = User(
        id=uuid4(),
        account_id=test_account.id,
        email="admin@test.com",
        username="admin",
        first_name="Admin",
        last_name="User",
        is_active=True
    )
    async_session.add(admin_user)

    # Assign admin role to user
    user_role = UserRole(
        id=uuid4(),
        account_id=test_account.id,
        user_id=admin_user.id,
        role_id=admin_role.id
    )
    async_session.add(user_role)

    await async_session.commit()
    await async_session.refresh(admin_user)

    return admin_user


@pytest.fixture
async def account_admin_user(async_session: AsyncSession, test_account):
    """Create a user with account.admin (unrestricted departments, same as system admin for context service)."""
    account_admin_perm = Permission(
        id=uuid4(),
        account_id=test_account.id,
        key="account.admin",
        description="Account Admin",
    )
    async_session.add(account_admin_perm)

    account_admin_role = Role(
        id=uuid4(),
        account_id=test_account.id,
        name="Account Administrator",
        key="account.admin",
        description="Account administrator role",
    )
    async_session.add(account_admin_role)

    role_permission = RolePermission(
        id=uuid4(),
        account_id=test_account.id,
        role_id=account_admin_role.id,
        permission_id=account_admin_perm.id,
    )
    async_session.add(role_permission)

    user = User(
        id=uuid4(),
        account_id=test_account.id,
        email="accountadmin@test.com",
        username="account_admin",
        first_name="Account",
        last_name="Admin",
        is_active=True,
    )
    async_session.add(user)

    user_role = UserRole(
        id=uuid4(),
        account_id=test_account.id,
        user_id=user.id,
        role_id=account_admin_role.id,
    )
    async_session.add(user_role)

    await async_session.commit()
    await async_session.refresh(user)

    return user


@pytest.fixture
async def regular_user(async_session: AsyncSession, test_account):
    """Create a regular user for testing"""
    # Create regular permission
    regular_permission = Permission(
        id=uuid4(),
        account_id=test_account.id,
        key="capex.proposals.read",
        description="Can read CapEx proposals"
    )
    async_session.add(regular_permission)

    # Create regular role
    regular_role = Role(
        id=uuid4(),
        account_id=test_account.id,
        name="CapEx User",
        key="capex.user",
        description="Regular CapEx user"
    )
    async_session.add(regular_role)

    # Link permission to role
    role_permission = RolePermission(
        id=uuid4(),
        account_id=test_account.id,
        role_id=regular_role.id,
        permission_id=regular_permission.id
    )
    async_session.add(role_permission)

    # Create regular user
    regular_user = User(
        id=uuid4(),
        account_id=test_account.id,
        email="user@test.com",
        username="regular_user",
        first_name="Regular",
        last_name="User",
        is_active=True
    )
    async_session.add(regular_user)

    # Assign regular role to user
    user_role = UserRole(
        id=uuid4(),
        account_id=test_account.id,
        user_id=regular_user.id,
        role_id=regular_role.id
    )
    async_session.add(user_role)

    await async_session.commit()
    await async_session.refresh(regular_user)

    return regular_user


@pytest.fixture
async def test_workspaces(async_session: AsyncSession, test_account):
    """Create test workspaces"""
    workspace1 = Workspace(
        id=uuid4(),
        account_id=test_account.id,
        name="Workspace 1",
        slug="workspace-1",
        description="Test workspace 1"
    )
    workspace2 = Workspace(
        id=uuid4(),
        account_id=test_account.id,
        name="Workspace 2",
        slug="workspace-2",
        description="Test workspace 2"
    )
    async_session.add(workspace1)
    async_session.add(workspace2)
    await async_session.commit()

    return [workspace1, workspace2]


@pytest.fixture
async def test_departments(async_session: AsyncSession, test_account, test_workspaces):
    """Create test departments"""
    workspace1, workspace2 = test_workspaces

    dept1 = Department(
        id=uuid4(),
        account_id=test_account.id,
        workspace_id=workspace1.id,
        name="Engineering",
        code="ENG",
        description="Engineering department"
    )
    dept2 = Department(
        id=uuid4(),
        account_id=test_account.id,
        workspace_id=workspace2.id,
        name="Finance",
        code="FIN",
        description="Finance department"
    )
    async_session.add(dept1)
    async_session.add(dept2)
    await async_session.commit()

    return [dept1, dept2]


class TestUserContextService:
    """Test suite for UserContextService"""

    @pytest.mark.asyncio
    async def test_admin_user_has_admin_permission(
        self,
        async_session: AsyncSession,
        admin_user: User
    ):
        """Test that admin user is correctly identified"""
        service = UserContextService(async_session, admin_user.id)

        # Get accessible workspaces (should be empty list for admin)
        accessible_workspaces = await service.get_user_accessible_workspaces(admin_user.id)

        assert accessible_workspaces == [], "Admin should have empty accessible_workspaces (meaning all)"

    @pytest.mark.asyncio
    async def test_account_admin_user_unrestricted_departments(
        self,
        async_session: AsyncSession,
        account_admin_user: User,
    ):
        """account.admin should resolve to unrestricted department access (None), like system.admin."""
        service = UserContextService(async_session, account_admin_user.id)
        accessible_departments = await service.get_user_accessible_departments(
            account_admin_user.id
        )
        assert accessible_departments is None, (
            "Account admin should have None (all departments), not an empty list"
        )

    @pytest.mark.asyncio
    async def test_regular_user_no_workspaces(
        self,
        async_session: AsyncSession,
        regular_user: User
    ):
        """Test regular user with no workspace memberships"""
        service = UserContextService(async_session, regular_user.id)

        # Get accessible workspaces (should be empty)
        accessible_workspaces = await service.get_user_accessible_workspaces(regular_user.id)

        assert accessible_workspaces == [], "User with no memberships should have empty list"

    @pytest.mark.asyncio
    async def test_regular_user_with_workspace_memberships(
        self,
        async_session: AsyncSession,
        regular_user: User,
        test_workspaces,
        test_account
    ):
        """Test regular user with workspace memberships"""
        workspace1, workspace2 = test_workspaces

        # Add user to workspace1
        membership1 = WorkspaceMembership(
            id=uuid4(),
            account_id=test_account.id,
            user_id=regular_user.id,
            workspace_id=workspace1.id,
            is_active=True
        )
        async_session.add(membership1)
        await async_session.commit()

        service = UserContextService(async_session, regular_user.id)

        # Get accessible workspaces
        accessible_workspaces = await service.get_user_accessible_workspaces(regular_user.id)

        assert len(accessible_workspaces) == 1, "User should have access to 1 workspace"
        assert workspace1.id in accessible_workspaces, "User should have access to workspace1"
        assert workspace2.id not in accessible_workspaces, "User should not have access to workspace2"

    @pytest.mark.asyncio
    async def test_regular_user_multiple_workspace_memberships(
        self,
        async_session: AsyncSession,
        regular_user: User,
        test_workspaces,
        test_account
    ):
        """Test regular user with multiple workspace memberships"""
        workspace1, workspace2 = test_workspaces

        # Add user to both workspaces
        membership1 = WorkspaceMembership(
            id=uuid4(),
            account_id=test_account.id,
            user_id=regular_user.id,
            workspace_id=workspace1.id,
            is_active=True
        )
        membership2 = WorkspaceMembership(
            id=uuid4(),
            account_id=test_account.id,
            user_id=regular_user.id,
            workspace_id=workspace2.id,
            is_active=True
        )
        async_session.add(membership1)
        async_session.add(membership2)
        await async_session.commit()

        service = UserContextService(async_session, regular_user.id)

        # Get accessible workspaces
        accessible_workspaces = await service.get_user_accessible_workspaces(regular_user.id)

        assert len(accessible_workspaces) == 2, "User should have access to 2 workspaces"
        assert workspace1.id in accessible_workspaces, "User should have access to workspace1"
        assert workspace2.id in accessible_workspaces, "User should have access to workspace2"

    @pytest.mark.asyncio
    async def test_regular_user_with_department_memberships(
        self,
        async_session: AsyncSession,
        regular_user: User,
        test_departments,
        test_account
    ):
        """Test regular user with department memberships"""
        dept1, dept2 = test_departments

        # Add user to dept1
        membership1 = DepartmentMembership(
            id=uuid4(),
            account_id=test_account.id,
            user_id=regular_user.id,
            department_id=dept1.id,
            is_active=True
        )
        async_session.add(membership1)
        await async_session.commit()

        service = UserContextService(async_session, regular_user.id)

        # Get accessible departments
        accessible_departments = await service.get_user_accessible_departments(regular_user.id)

        assert len(accessible_departments) == 1, "User should have access to 1 department"
        assert dept1.id in accessible_departments, "User should have access to dept1"
        assert dept2.id not in accessible_departments, "User should not have access to dept2"

    @pytest.mark.asyncio
    async def test_inactive_memberships_excluded(
        self,
        async_session: AsyncSession,
        regular_user: User,
        test_workspaces,
        test_account
    ):
        """Test that inactive memberships are excluded"""
        workspace1, workspace2 = test_workspaces

        # Add user to workspace1 (active)
        membership1 = WorkspaceMembership(
            id=uuid4(),
            account_id=test_account.id,
            user_id=regular_user.id,
            workspace_id=workspace1.id,
            is_active=True
        )
        # Add user to workspace2 (inactive)
        membership2 = WorkspaceMembership(
            id=uuid4(),
            account_id=test_account.id,
            user_id=regular_user.id,
            workspace_id=workspace2.id,
            is_active=False
        )
        async_session.add(membership1)
        async_session.add(membership2)
        await async_session.commit()

        service = UserContextService(async_session, regular_user.id)

        # Get accessible workspaces
        accessible_workspaces = await service.get_user_accessible_workspaces(regular_user.id)

        assert len(accessible_workspaces) == 1, "Only active memberships should be included"
        assert workspace1.id in accessible_workspaces, "User should have access to workspace1"
        assert workspace2.id not in accessible_workspaces, "Inactive membership should be excluded"

