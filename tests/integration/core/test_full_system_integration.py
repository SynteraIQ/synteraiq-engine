"""
Full System Integration Tests

End-to-end tests covering complete user journeys across:
- Account creation and onboarding
- User authentication and authorization
- Department hierarchies with RBAC
- Workspace management
- Permission inheritance
"""

import pytest
from uuid import UUID, uuid4
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, timedelta

from core_platform.services.auth_service import AuthService
from core_platform.services.core.account_service import AccountService
from core_platform.services.core.workspace_service import WorkspaceService
from core_platform.services.core.user_service import UserService
from core_platform.services.core.department_service import DepartmentService
from core_platform.services.core.membership_service import MembershipService
from core_platform.services.core.role_service import RoleService
from core_platform.services.core.permission_service import PermissionService
from core_platform.services.core.user_role_service import UserRoleService
from core_platform.entities.core.user import User
from core_platform.entities.core.account import Account
from core_platform.entities.core.workspace import Workspace
from core_platform.entities.core.department import Department
from core_platform.entities.core.memberships import AccountMembership, WorkspaceMembership
# Using mocks instead of actual entities to avoid import issues
# from core_platform.entities.audit.rbac.user_role import UserRole
# from core_platform.entities.audit.rbac.permission import Permission


class TestFullSystemIntegration:
    """Test complete system integration with real-world scenarios."""

    @pytest.fixture
    def mock_session(self):
        """Create mock database session."""
        session = AsyncMock()
        session.execute = AsyncMock()
        session.flush = AsyncMock()
        session.commit = AsyncMock()
        session.rollback = AsyncMock()
        session.add = MagicMock()
        session.delete = MagicMock()
        return session

    @pytest.mark.asyncio
    async def test_complete_company_onboarding(self, mock_session):
        """Test complete company onboarding process."""
        # Initialize services
        account_service = AccountService(mock_session)
        auth_service = AuthService(mock_session)
        workspace_service = WorkspaceService(mock_session)
        department_service = DepartmentService(mock_session)
        permission_service = PermissionService(mock_session)
        
        # Step 1: Create account with admin
        admin_email = "ceo@newcompany.com"
        company_name = "New Company Inc"
        
        # Mock account creation
        new_account = Account(
            id=uuid4(),
            slug="new-company",
            name=company_name,
            display_name=company_name,
            status="active",
            subscription_tier="trial",
            max_users=50,
            max_workspaces=5
        )
        
        # Mock admin user creation
        admin_user = User(
            id=uuid4(),
            email=admin_email,
            first_name="John",
            last_name="CEO",
            username="ceo",
            status="active",
            account_id=new_account.id
        )
        admin_user.set_password("SecurePass@123")
        
        # Mock default workspace
        default_workspace = Workspace(
            id=uuid4(),
            slug="default",
            name="Default Workspace",
            account_id=new_account.id,
            is_default=True,
            is_active=True
        )
        
        # Mock admin role assignment
        admin_role = MagicMock(
            id=uuid4(),
            user_id=admin_user.id,
            account_id=new_account.id,
            workspace_id=default_workspace.id,
            role="account_owner",
            permissions=["*"]  # All permissions
        )
        
        # Setup mock responses
        mock_session.execute.side_effect = [
            MagicMock(scalar_one_or_none=MagicMock(return_value=None)),  # No existing account
            MagicMock(scalar_one_or_none=MagicMock(return_value=None)),  # No existing user
        ]
        
        # Execute onboarding
        onboarding_result = await account_service.complete_onboarding(
            company_name=company_name,
            company_slug="new-company",
            admin_email=admin_email,
            admin_first_name="John",
            admin_last_name="CEO",
            admin_password="SecurePass@123",
            subscription_tier="trial"
        )
        
        assert onboarding_result["success"] is True
        assert mock_session.add.called
        assert mock_session.commit.called
        
        # Step 2: Admin logs in
        mock_session.execute.side_effect = [
            MagicMock(scalar_one_or_none=MagicMock(return_value=admin_user)),
            MagicMock(scalars=MagicMock(return_value=MagicMock(first=MagicMock(return_value=MagicMock(account=new_account))))),
            MagicMock(scalar_one_or_none=MagicMock(return_value=default_workspace))
        ]
        
        login_result = await auth_service.authenticate(
            session=mock_session,
            email=admin_email,
            password="SecurePass@123",
            account_slug="new-company"
        )
        
        assert login_result["success"] is True
        assert "access_token" in login_result
        
        # Step 3: Create departments
        departments = []
        for dept_name in ["Engineering", "Sales", "Marketing"]:
            dept = Department(
                id=uuid4(),
                name=dept_name,
                code=dept_name[:3].upper(),
                account_id=new_account.id,
                created_by=admin_user.id
            )
            departments.append(dept)
        
        mock_session.execute.return_value = MagicMock(scalar_one_or_none=MagicMock(return_value=None))
        
        for dept in departments:
            dept_result = await department_service.create_department(
                account_id=new_account.id,
                name=dept.name,
                code=dept.code,
                created_by=admin_user.id
            )
            assert dept_result["success"] is True
        
        # Step 4: Create workspaces for departments
        for dept in departments:
            workspace_result = await workspace_service.create_workspace(
                account_id=new_account.id,
                name=f"{dept.name} Workspace",
                slug=dept.name.lower(),
                created_by=admin_user.id
            )
            assert workspace_result["success"] is True
        
        # Verify complete setup
        assert mock_session.add.call_count >= 7  # Account, user, workspaces, departments, roles

    @pytest.mark.asyncio
    async def test_multi_workspace_user_journey(self, mock_session):
        """Test user journey across multiple workspaces."""
        # Initialize services
        auth_service = AuthService(mock_session)
        workspace_service = WorkspaceService(mock_session)
        membership_service = MembershipService(mock_session)
        permission_service = PermissionService(mock_session)
        
        # Setup test data
        account = Account(
            id=uuid4(),
            slug="multi-corp",
            name="Multi Corporation",
            display_name="Multi Corporation",
            status="active"
        )
        
        user = User(
            id=uuid4(),
            email="employee@multi-corp.com",
            first_name="Jane",
            last_name="Employee",
            username="jane",
            status="active",
            account_id=account.id
        )
        
        workspaces = [
            Workspace(id=uuid4(), slug="engineering", name="Engineering", account_id=account.id, is_active=True),
            Workspace(id=uuid4(), slug="research", name="Research", account_id=account.id, is_active=True),
            Workspace(id=uuid4(), slug="testing", name="Testing", account_id=account.id, is_active=True)
        ]
        
        # User has different roles in different workspaces
        memberships = [
            WorkspaceMembership(
                id=uuid4(),
                user_id=user.id,
                workspace_id=workspaces[0].id,
                role="admin",
                status="active"
            ),
            WorkspaceMembership(
                id=uuid4(),
                user_id=user.id,
                workspace_id=workspaces[1].id,
                role="member",
                status="active"
            ),
            WorkspaceMembership(
                id=uuid4(),
                user_id=user.id,
                workspace_id=workspaces[2].id,
                role="viewer",
                status="active"
            )
        ]
        
        # Test switching workspaces
        for i, workspace in enumerate(workspaces):
            # Mock workspace context
            mock_session.execute.side_effect = [
                MagicMock(scalar_one_or_none=MagicMock(return_value=workspace)),
                MagicMock(scalar_one_or_none=MagicMock(return_value=memberships[i]))
            ]
            
            # Switch to workspace
            switch_result = await workspace_service.switch_workspace(
                user_id=user.id,
                workspace_id=workspace.id
            )
            
            assert switch_result["success"] is True
            
            # Verify permissions based on role
            permissions = await permission_service.get_user_permissions_in_workspace(
                user_id=user.id,
                workspace_id=workspace.id
            )
            
            if memberships[i].role == "admin":
                assert len(permissions["permissions"]) > 10  # Admin has many permissions
            elif memberships[i].role == "member":
                assert len(permissions["permissions"]) > 5  # Member has moderate permissions
            else:  # viewer
                assert len(permissions["permissions"]) < 5  # Viewer has limited permissions

    @pytest.mark.asyncio
    async def test_department_hierarchy_with_permissions(self, mock_session):
        """Test department hierarchy with permission inheritance."""
        department_service = DepartmentService(mock_session)
        permission_service = PermissionService(mock_session)
        
        account_id = uuid4()
        
        # Create department hierarchy
        corp_dept = Department(
            id=uuid4(),
            name="Corporate",
            code="CORP",
            account_id=account_id,
            parent_id=None,
            level=0
        )
        
        eng_dept = Department(
            id=uuid4(),
            name="Engineering",
            code="ENG",
            account_id=account_id,
            parent_id=corp_dept.id,
            level=1
        )
        
        backend_dept = Department(
            id=uuid4(),
            name="Backend",
            code="BACK",
            account_id=account_id,
            parent_id=eng_dept.id,
            level=2
        )
        
        frontend_dept = Department(
            id=uuid4(),
            name="Frontend",
            code="FRONT",
            account_id=account_id,
            parent_id=eng_dept.id,
            level=2
        )
        
        # Create users with department roles
        corp_manager = User(
            id=uuid4(),
            email="corp.manager@company.com",
            department_id=corp_dept.id,
            account_id=account_id
        )
        
        eng_manager = User(
            id=uuid4(),
            email="eng.manager@company.com",
            department_id=eng_dept.id,
            account_id=account_id
        )
        
        backend_dev = User(
            id=uuid4(),
            email="backend.dev@company.com",
            department_id=backend_dept.id,
            account_id=account_id
        )
        
        # Test permission inheritance
        # Corp manager should have access to all departments
        mock_session.execute.side_effect = [
            MagicMock(scalars=MagicMock(return_value=MagicMock(all=MagicMock(return_value=[corp_dept, eng_dept, backend_dept, frontend_dept]))))
        ]
        
        corp_access = await department_service.get_accessible_departments(
            user_id=corp_manager.id,
            account_id=account_id
        )
        
        assert len(corp_access["departments"]) == 4
        
        # Eng manager should have access to engineering and sub-departments
        mock_session.execute.side_effect = [
            MagicMock(scalars=MagicMock(return_value=MagicMock(all=MagicMock(return_value=[eng_dept, backend_dept, frontend_dept]))))
        ]
        
        eng_access = await department_service.get_accessible_departments(
            user_id=eng_manager.id,
            account_id=account_id
        )
        
        assert len(eng_access["departments"]) == 3
        
        # Backend dev should only have access to backend department
        mock_session.execute.side_effect = [
            MagicMock(scalars=MagicMock(return_value=MagicMock(all=MagicMock(return_value=[backend_dept]))))
        ]
        
        backend_access = await department_service.get_accessible_departments(
            user_id=backend_dev.id,
            account_id=account_id
        )
        
        assert len(backend_access["departments"]) == 1

    @pytest.mark.asyncio
    async def test_user_invitation_and_onboarding(self, mock_session):
        """Test complete user invitation and onboarding flow."""
        membership_service = MembershipService(mock_session)
        user_service = UserService(mock_session)
        auth_service = AuthService(mock_session)
        
        account = Account(
            id=uuid4(),
            slug="invite-corp",
            name="Invite Corporation",
            display_name="Invite Corporation",
            status="active"
        )
        
        workspace = Workspace(
            id=uuid4(),
            slug="main",
            name="Main Workspace",
            account_id=account.id,
            is_active=True
        )
        
        inviter = User(
            id=uuid4(),
            email="admin@invite-corp.com",
            account_id=account.id
        )
        
        # Step 1: Send invitation
        invited_email = "newuser@external.com"
        invitation_token = uuid4().hex
        
        mock_session.execute.side_effect = [
            MagicMock(scalar_one_or_none=MagicMock(return_value=None)),  # No existing user
            MagicMock(scalar_one_or_none=MagicMock(return_value=None))   # No existing invitation
        ]
        
        invite_result = await membership_service.send_invitation(
            email=invited_email,
            account_id=account.id,
            workspace_id=workspace.id,
            role="member",
            invited_by=inviter.id
        )
        
        assert invite_result["success"] is True
        
        # Step 2: User accepts invitation and creates account
        new_user_data = {
            "email": invited_email,
            "first_name": "New",
            "last_name": "User",
            "password": "NewUser@123"
        }
        
        # Mock invitation lookup
        mock_invitation = MagicMock(
            token=invitation_token,
            email=invited_email,
            account_id=account.id,
            workspace_id=workspace.id,
            role="member",
            expires_at=datetime.utcnow() + timedelta(days=7),
            status="pending"
        )
        
        mock_session.execute.side_effect = [
            MagicMock(scalar_one_or_none=MagicMock(return_value=mock_invitation)),
            MagicMock(scalar_one_or_none=MagicMock(return_value=None))  # No existing user
        ]
        
        # Accept invitation and create user
        accept_result = await user_service.create_user_from_invitation(
            token=invitation_token,
            **new_user_data
        )
        
        assert accept_result["success"] is True
        
        # Step 3: New user logs in
        new_user = User(
            id=uuid4(),
            email=invited_email,
            first_name="New",
            last_name="User",
            username="newuser",
            status="active",
            account_id=account.id
        )
        new_user.set_password("NewUser@123")
        
        mock_session.execute.side_effect = [
            MagicMock(scalar_one_or_none=MagicMock(return_value=new_user)),
            MagicMock(scalars=MagicMock(return_value=MagicMock(first=MagicMock(return_value=MagicMock(account=account))))),
            MagicMock(scalar_one_or_none=MagicMock(return_value=workspace))
        ]
        
        login_result = await auth_service.authenticate(
            session=mock_session,
            email=invited_email,
            password="NewUser@123",
            account_slug="invite-corp"
        )
        
        assert login_result["success"] is True
        assert login_result["user"]["email"] == invited_email

    @pytest.mark.asyncio
    async def test_permission_based_data_access(self, mock_session):
        """Test data access based on permissions."""
        permission_service = PermissionService(mock_session)
        department_service = DepartmentService(mock_session)
        
        account_id = uuid4()
        workspace_id = uuid4()
        
        # Create users with different permission levels
        admin_user = User(
            id=uuid4(),
            email="admin@company.com",
            account_id=account_id
        )
        
        regular_user = User(
            id=uuid4(),
            email="user@company.com",
            account_id=account_id
        )
        
        viewer_user = User(
            id=uuid4(),
            email="viewer@company.com",
            account_id=account_id
        )
        
        # Define roles and permissions
        admin_permissions = [
            "department.create", "department.read", "department.update", "department.delete",
            "user.create", "user.read", "user.update", "user.delete",
            "workspace.manage"
        ]
        
        regular_permissions = [
            "department.read", "department.update",
            "user.read"
        ]
        
        viewer_permissions = [
            "department.read",
            "user.read"
        ]
        
        # Test admin access
        mock_session.execute.return_value = MagicMock(
            scalars=MagicMock(return_value=MagicMock(all=MagicMock(return_value=admin_permissions)))
        )
        
        admin_can_create = await permission_service.check_permission(
            user_id=admin_user.id,
            permission="department.create",
            workspace_id=workspace_id
        )
        assert admin_can_create is True
        
        # Test regular user access
        mock_session.execute.return_value = MagicMock(
            scalars=MagicMock(return_value=MagicMock(all=MagicMock(return_value=regular_permissions)))
        )
        
        regular_can_create = await permission_service.check_permission(
            user_id=regular_user.id,
            permission="department.create",
            workspace_id=workspace_id
        )
        assert regular_can_create is False
        
        regular_can_read = await permission_service.check_permission(
            user_id=regular_user.id,
            permission="department.read",
            workspace_id=workspace_id
        )
        assert regular_can_read is True
        
        # Test viewer access
        mock_session.execute.return_value = MagicMock(
            scalars=MagicMock(return_value=MagicMock(all=MagicMock(return_value=viewer_permissions)))
        )
        
        viewer_can_update = await permission_service.check_permission(
            user_id=viewer_user.id,
            permission="department.update",
            workspace_id=workspace_id
        )
        assert viewer_can_update is False
        
        viewer_can_read = await permission_service.check_permission(
            user_id=viewer_user.id,
            permission="department.read",
            workspace_id=workspace_id
        )
        assert viewer_can_read is True

    @pytest.mark.asyncio
    async def test_account_suspension_cascade(self, mock_session):
        """Test cascading effects of account suspension."""
        account_service = AccountService(mock_session)
        auth_service = AuthService(mock_session)
        
        # Setup active account with users
        account = Account(
            id=uuid4(),
            slug="suspend-corp",
            name="Suspend Corporation",
            display_name="Suspend Corporation",
            status="active",
            subscription_tier="active"
        )
        
        users = [
            User(id=uuid4(), email=f"user{i}@suspend-corp.com", account_id=account.id, status="active")
            for i in range(3)
        ]
        
        workspaces = [
            Workspace(id=uuid4(), slug=f"workspace{i}", account_id=account.id, is_active=True)
            for i in range(2)
        ]
        
        # Suspend account
        mock_session.execute.return_value = MagicMock(
            scalar_one_or_none=MagicMock(return_value=account)
        )
        
        suspend_result = await account_service.suspend_account(
            account_id=account.id,
            reason="Non-payment",
            suspended_by=uuid4()
        )
        
        assert suspend_result["success"] is True
        assert account.status == "suspended"
        
        # Test that users cannot login
        for user in users:
            user.set_password("Test@123")
            
            mock_session.execute.side_effect = [
                MagicMock(scalar_one_or_none=MagicMock(return_value=user)),
                MagicMock(scalar_one_or_none=MagicMock(return_value=account))  # Suspended account
            ]
            
            login_result = await auth_service.authenticate(
                session=mock_session,
                email=user.email,
                password="Test@123",
                account_slug="suspend-corp"
            )
            
            assert login_result["success"] is False
            assert "suspended" in login_result["message"].lower()

    @pytest.mark.asyncio
    async def test_workspace_data_isolation(self, mock_session):
        """Test data isolation between workspaces."""
        workspace_service = WorkspaceService(mock_session)
        department_service = DepartmentService(mock_session)
        
        account_id = uuid4()
        
        # Create two separate workspaces
        workspace1 = Workspace(
            id=uuid4(),
            slug="workspace1",
            name="Workspace 1",
            account_id=account_id,
            is_active=True
        )
        
        workspace2 = Workspace(
            id=uuid4(),
            slug="workspace2",
            name="Workspace 2",
            account_id=account_id,
            is_active=True
        )
        
        # Create departments in workspace1
        dept1 = Department(
            id=uuid4(),
            name="Dept1",
            code="D1",
            account_id=account_id,
            workspace_id=workspace1.id
        )
        
        # Try to access dept1 from workspace2 (should fail)
        mock_session.execute.return_value = MagicMock(
            scalar_one_or_none=MagicMock(return_value=None)  # Not found
        )
        
        access_result = await department_service.get_department(
            department_id=dept1.id,
            account_id=account_id,
            workspace_id=workspace2.id  # Different workspace
        )
        
        assert access_result["success"] is False
        assert "not found" in access_result["message"].lower() or "access denied" in access_result["message"].lower()