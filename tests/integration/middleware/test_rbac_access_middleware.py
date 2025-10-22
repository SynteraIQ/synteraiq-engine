"""
Integration tests for RBACAccessMiddleware

Tests the RBAC middleware with actual database interactions.
"""

import pytest
from uuid import uuid4
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.middleware.rbac_access_middleware import RBACAccessMiddleware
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
        description="Full system access"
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
    workspace3 = Workspace(
        id=uuid4(),
        account_id=test_account.id,
        name="Workspace 3",
        slug="workspace-3",
        description="Test workspace 3"
    )
    async_session.add(workspace1)
    async_session.add(workspace2)
    async_session.add(workspace3)
    await async_session.commit()

    return [workspace1, workspace2, workspace3]


@pytest.fixture
async def test_departments(async_session: AsyncSession, test_account, test_workspaces):
    """Create test departments"""
    workspace1, workspace2, workspace3 = test_workspaces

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


class TestRBACAccessMiddleware:
    """Test suite for RBACAccessMiddleware"""

    @pytest.mark.asyncio
    async def test_admin_workspace_context_no_specific_workspace(
        self,
        async_session: AsyncSession,
        admin_user: User
    ):
        """Test admin gets full access without specific workspace"""
        middleware = RBACAccessMiddleware(async_session)

        context = await middleware.get_workspace_context(
            user_id=admin_user.id,
            requested_workspace_id=None
        )

        assert context["is_admin"] == True, "Admin user should be identified"
        assert context["effective_workspace_id"] is None, "Admin should see all workspaces"
        assert context["access_denied"] == False, "Admin should have access"
        assert context["accessible_workspaces"] == [], "Admin has empty list (meaning all)"

    @pytest.mark.asyncio
    async def test_admin_workspace_context_with_specific_workspace(
        self,
        async_session: AsyncSession,
        admin_user: User,
        test_workspaces
    ):
        """Test admin can access any specific workspace"""
        workspace1, _, _ = test_workspaces
        middleware = RBACAccessMiddleware(async_session)

        context = await middleware.get_workspace_context(
            user_id=admin_user.id,
            requested_workspace_id=workspace1.id
        )

        assert context["is_admin"] == True, "Admin user should be identified"
        assert context["effective_workspace_id"] == workspace1.id, "Admin should access requested workspace"
        assert context["access_denied"] == False, "Admin should have access"

    @pytest.mark.asyncio
    async def test_regular_user_no_memberships_no_workspace_requested(
        self,
        async_session: AsyncSession,
        regular_user: User
    ):
        """Test regular user with no memberships and no workspace requested"""
        middleware = RBACAccessMiddleware(async_session)

        context = await middleware.get_workspace_context(
            user_id=regular_user.id,
            requested_workspace_id=None
        )

        assert context["is_admin"] == False, "Regular user should not be admin"
        assert context["effective_workspace_id"] is None, "No workspace available"
        assert context["access_denied"] == False, "Not denied, just no workspace"
        assert context["accessible_workspaces"] == [], "User has no workspace access"

    @pytest.mark.asyncio
    async def test_regular_user_single_workspace_no_specific_requested(
        self,
        async_session: AsyncSession,
        regular_user: User,
        test_workspaces,
        test_account
    ):
        """Test regular user with one workspace membership, no specific workspace requested"""
        workspace1, _, _ = test_workspaces

        # Add user to workspace1
        membership = WorkspaceMembership(
            id=uuid4(),
            account_id=test_account.id,
            user_id=regular_user.id,
            workspace_id=workspace1.id,
            is_active=True
        )
        async_session.add(membership)
        await async_session.commit()

        middleware = RBACAccessMiddleware(async_session)

        context = await middleware.get_workspace_context(
            user_id=regular_user.id,
            requested_workspace_id=None
        )

        assert context["is_admin"] == False, "Regular user should not be admin"
        assert context["effective_workspace_id"] == workspace1.id, "Should default to only workspace"
        assert context["access_denied"] == False, "User should have access"
        assert len(context["accessible_workspaces"]) == 1, "User has 1 workspace"

    @pytest.mark.asyncio
    async def test_regular_user_multiple_workspaces_no_specific_requested(
        self,
        async_session: AsyncSession,
        regular_user: User,
        test_workspaces,
        test_account
    ):
        """Test regular user with multiple workspace memberships, no specific workspace requested"""
        workspace1, workspace2, _ = test_workspaces

        # Add user to workspace1 and workspace2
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

        middleware = RBACAccessMiddleware(async_session)

        context = await middleware.get_workspace_context(
            user_id=regular_user.id,
            requested_workspace_id=None
        )

        assert context["is_admin"] == False, "Regular user should not be admin"
        assert context["effective_workspace_id"] is None, "Multiple workspaces, none specified"
        assert context["access_denied"] == False, "User has access, just needs to specify workspace"
        assert len(context["accessible_workspaces"]) == 2, "User has 2 workspaces"

    @pytest.mark.asyncio
    async def test_regular_user_access_allowed_workspace(
        self,
        async_session: AsyncSession,
        regular_user: User,
        test_workspaces,
        test_account
    ):
        """Test regular user can access workspace they're a member of"""
        workspace1, _, _ = test_workspaces

        # Add user to workspace1
        membership = WorkspaceMembership(
            id=uuid4(),
            account_id=test_account.id,
            user_id=regular_user.id,
            workspace_id=workspace1.id,
            is_active=True
        )
        async_session.add(membership)
        await async_session.commit()

        middleware = RBACAccessMiddleware(async_session)

        context = await middleware.get_workspace_context(
            user_id=regular_user.id,
            requested_workspace_id=workspace1.id
        )

        assert context["is_admin"] == False, "Regular user should not be admin"
        assert context["effective_workspace_id"] == workspace1.id, "Should access requested workspace"
        assert context["access_denied"] == False, "User should have access"

    @pytest.mark.asyncio
    async def test_regular_user_access_denied_workspace(
        self,
        async_session: AsyncSession,
        regular_user: User,
        test_workspaces,
        test_account
    ):
        """Test regular user is denied access to workspace they're not a member of"""
        workspace1, workspace2, _ = test_workspaces

        # Add user to workspace1 only
        membership = WorkspaceMembership(
            id=uuid4(),
            account_id=test_account.id,
            user_id=regular_user.id,
            workspace_id=workspace1.id,
            is_active=True
        )
        async_session.add(membership)
        await async_session.commit()

        middleware = RBACAccessMiddleware(async_session)

        context = await middleware.get_workspace_context(
            user_id=regular_user.id,
            requested_workspace_id=workspace2.id  # Requesting workspace2 which user doesn't have access to
        )

        assert context["is_admin"] == False, "Regular user should not be admin"
        assert context["effective_workspace_id"] is None, "No workspace should be set"
        assert context["access_denied"] == True, "User should be denied access"
        assert "Access denied" in context["message"], "Should have access denied message"

    @pytest.mark.asyncio
    async def test_department_context_admin_user(
        self,
        async_session: AsyncSession,
        admin_user: User
    ):
        """Test admin user gets full department access"""
        middleware = RBACAccessMiddleware(async_session)

        context = await middleware.get_department_context(
            user_id=admin_user.id,
            requested_department_id=None
        )

        assert context["is_admin"] == True, "Admin user should be identified"
        assert context["effective_department_id"] is None, "Admin should see all departments"
        assert context["access_denied"] == False, "Admin should have access"

    @pytest.mark.asyncio
    async def test_department_context_regular_user_with_membership(
        self,
        async_session: AsyncSession,
        regular_user: User,
        test_departments,
        test_account
    ):
        """Test regular user can access department they're a member of"""
        dept1, _ = test_departments

        # Add user to dept1
        membership = DepartmentMembership(
            id=uuid4(),
            account_id=test_account.id,
            user_id=regular_user.id,
            department_id=dept1.id,
            is_active=True
        )
        async_session.add(membership)
        await async_session.commit()

        middleware = RBACAccessMiddleware(async_session)

        context = await middleware.get_department_context(
            user_id=regular_user.id,
            requested_department_id=dept1.id
        )

        assert context["is_admin"] == False, "Regular user should not be admin"
        assert context["effective_department_id"] == dept1.id, "Should access requested department"
        assert context["access_denied"] == False, "User should have access"

    @pytest.mark.asyncio
    async def test_department_context_regular_user_access_denied(
        self,
        async_session: AsyncSession,
        regular_user: User,
        test_departments,
        test_account
    ):
        """Test regular user is denied access to department they're not a member of"""
        dept1, dept2 = test_departments

        # Add user to dept1 only
        membership = DepartmentMembership(
            id=uuid4(),
            account_id=test_account.id,
            user_id=regular_user.id,
            department_id=dept1.id,
            is_active=True
        )
        async_session.add(membership)
        await async_session.commit()

        middleware = RBACAccessMiddleware(async_session)

        context = await middleware.get_department_context(
            user_id=regular_user.id,
            requested_department_id=dept2.id  # Requesting dept2 which user doesn't have access to
        )

        assert context["is_admin"] == False, "Regular user should not be admin"
        assert context["effective_department_id"] is None, "No department should be set"
        assert context["access_denied"] == True, "User should be denied access"
        assert "Access denied" in context["message"], "Should have access denied message"

