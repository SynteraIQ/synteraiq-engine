"""
Account and Workspace Integration Tests

Tests the complete account and workspace management system including:
- Account creation and management
- Workspace operations
- Multi-tenant isolation
- Subscription management
- Default workspace handling
"""

import pytest
from uuid import UUID, uuid4
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, timedelta
from typing import Optional

from core_platform.services.core.account_service import AccountService
from core_platform.services.core.workspace_service import WorkspaceService
from core_platform.entities.core.account import Account
from core_platform.entities.core.workspace import Workspace
from core_platform.entities.core.user import User
from core_platform.entities.core.memberships import AccountMembership, WorkspaceMembership


class TestAccountWorkspaceIntegration:
    """Test complete account and workspace integration."""

    @pytest.fixture
    def mock_session(self):
        """Create mock database session."""
        session = AsyncMock()
        session.execute = AsyncMock()
        session.flush = AsyncMock()
        session.commit = AsyncMock()
        session.rollback = AsyncMock()
        session.add = MagicMock()
        return session

    @pytest.fixture
    def sample_account(self):
        """Create sample account."""
        return Account(
            id=uuid4(),
            slug="acme-corp",
            name="Acme Corporation",
            display_name="Acme Corporation",
            status="active",
            subscription_tier="enterprise",
            max_users=100,
            max_workspaces=10,
            created_by=uuid4(),
            updated_by=uuid4()
        )

    @pytest.fixture
    def sample_workspace(self, sample_account):
        """Create sample workspace."""
        return Workspace(
            id=uuid4(),
            slug="engineering",
            name="Engineering",
            account_id=sample_account.id,
            is_default=False,
            is_active=True,
            description="Engineering workspace",
            created_by=uuid4(),
            updated_by=uuid4()
        )

    @pytest.fixture
    def sample_user(self, sample_account):
        """Create sample user."""
        user = User(
            id=uuid4(),
            email="admin@acme.com",
            first_name="Admin",
            last_name="User",
            username="admin",
            status="active",
            account_id=sample_account.id
        )
        user.set_password("Test@123")
        return user

    @pytest.mark.asyncio
    async def test_create_account_with_default_workspace(self, mock_session):
        """Test creating account automatically creates default workspace."""
        account_service = AccountService(mock_session)
        
        # Mock account creation
        new_account = Account(
            id=uuid4(),
            slug="newco",
            name="New Company",
            display_name="New Company",
            status="active",
            subscription_tier="trial"
        )
        
        # Mock workspace creation
        default_workspace = Workspace(
            id=uuid4(),
            slug="default",
            name="Default Workspace",
            account_id=new_account.id,
            is_default=True,
            is_active=True
        )
        
        # Mock queries
        mock_account_result = MagicMock()
        mock_account_result.scalar_one_or_none.return_value = None  # No existing account
        
        mock_session.execute.side_effect = [
            mock_account_result,  # Check for existing
        ]
        
        # Create account
        result = await account_service.create_account(
            name="New Company",
            slug="newco",
            admin_email="admin@newco.com",
            subscription_tier="trial"
        )
        
        # Verify account created
        assert result["success"] is True
        assert mock_session.add.called
        assert mock_session.commit.called

    @pytest.mark.asyncio
    async def test_workspace_creation_within_limits(self, mock_session, sample_account):
        """Test workspace creation respects account limits."""
        workspace_service = WorkspaceService(mock_session)
        
        # Set account workspace limit
        sample_account.max_workspaces = 3
        
        # Mock existing workspaces count
        mock_count_result = MagicMock()
        mock_count_result.scalar.return_value = 2  # 2 existing workspaces
        
        # Mock account query
        mock_account_result = MagicMock()
        mock_account_result.scalar_one_or_none.return_value = sample_account
        
        mock_session.execute.side_effect = [
            mock_count_result,  # Count existing workspaces
            mock_account_result,  # Get account
        ]
        
        # Create workspace (should succeed - within limit)
        result = await workspace_service.create_workspace(
            account_id=sample_account.id,
            name="New Workspace",
            slug="new-workspace",
            created_by=uuid4()
        )
        
        assert result["success"] is True

    @pytest.mark.asyncio
    async def test_workspace_creation_exceeds_limits(self, mock_session, sample_account):
        """Test workspace creation fails when exceeding account limits."""
        workspace_service = WorkspaceService(mock_session)
        
        # Set account workspace limit
        sample_account.max_workspaces = 3
        
        # Mock existing workspaces count
        mock_count_result = MagicMock()
        mock_count_result.scalar.return_value = 3  # Already at limit
        
        # Mock account query
        mock_account_result = MagicMock()
        mock_account_result.scalar_one_or_none.return_value = sample_account
        
        mock_session.execute.side_effect = [
            mock_count_result,  # Count existing workspaces
            mock_account_result,  # Get account
        ]
        
        # Create workspace (should fail - exceeds limit)
        result = await workspace_service.create_workspace(
            account_id=sample_account.id,
            name="New Workspace",
            slug="new-workspace",
            created_by=uuid4()
        )
        
        assert result["success"] is False
        assert "limit" in result["message"].lower()

    @pytest.mark.asyncio
    async def test_account_suspension_affects_workspaces(self, mock_session, sample_account, sample_workspace):
        """Test suspending account affects all workspaces."""
        account_service = AccountService(mock_session)
        
        # Mock account with workspaces
        sample_account.workspaces = [sample_workspace]
        
        # Mock queries
        mock_account_result = MagicMock()
        mock_account_result.scalar_one_or_none.return_value = sample_account
        
        mock_session.execute.return_value = mock_account_result
        
        # Suspend account
        result = await account_service.suspend_account(
            account_id=sample_account.id,
            reason="Non-payment",
            suspended_by=uuid4()
        )
        
        # Verify account suspended
        assert result["success"] is True
        assert sample_account.status == "suspended"
        assert sample_account.suspension_reason == "Non-payment"

    @pytest.mark.asyncio
    async def test_workspace_switching_for_user(self, mock_session, sample_user, sample_account):
        """Test user switching between workspaces."""
        workspace_service = WorkspaceService(mock_session)
        
        # Create multiple workspaces
        workspace1 = Workspace(
            id=uuid4(),
            slug="workspace1",
            name="Workspace 1",
            account_id=sample_account.id,
            is_active=True
        )
        
        workspace2 = Workspace(
            id=uuid4(),
            slug="workspace2",
            name="Workspace 2",
            account_id=sample_account.id,
            is_active=True
        )
        
        # Create memberships
        membership1 = WorkspaceMembership(
            id=uuid4(),
            user_id=sample_user.id,
            workspace_id=workspace1.id,
            status="active",
            role="member"
        )
        
        membership2 = WorkspaceMembership(
            id=uuid4(),
            user_id=sample_user.id,
            workspace_id=workspace2.id,
            status="active",
            role="admin"
        )
        
        # Mock getting user's workspaces
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [workspace1, workspace2]
        
        mock_session.execute.return_value = mock_result
        
        # Get user's accessible workspaces
        result = await workspace_service.get_user_workspaces(
            user_id=sample_user.id,
            account_id=sample_account.id
        )
        
        assert result["success"] is True
        assert len(result["data"]["workspaces"]) == 2

    @pytest.mark.asyncio
    async def test_default_workspace_assignment(self, mock_session, sample_account):
        """Test default workspace is assigned when user joins account."""
        account_service = AccountService(mock_session)
        
        # Create default workspace
        default_workspace = Workspace(
            id=uuid4(),
            slug="default",
            name="Default",
            account_id=sample_account.id,
            is_default=True,
            is_active=True
        )
        
        # Mock finding default workspace
        mock_workspace_result = MagicMock()
        mock_workspace_result.scalar_one_or_none.return_value = default_workspace
        
        mock_session.execute.return_value = mock_workspace_result
        
        # Add user to account
        new_user_id = uuid4()
        result = await account_service.add_user_to_account(
            account_id=sample_account.id,
            user_id=new_user_id,
            role="member"
        )
        
        # Verify user added with default workspace
        assert result["success"] is True
        assert mock_session.add.called  # Membership created

    @pytest.mark.asyncio
    async def test_account_deletion_cascade(self, mock_session, sample_account):
        """Test account deletion cascades to workspaces and memberships."""
        account_service = AccountService(mock_session)
        
        # Mock account with relationships
        sample_account.workspaces = [
            Workspace(id=uuid4(), name="Workspace1", account_id=sample_account.id),
            Workspace(id=uuid4(), name="Workspace2", account_id=sample_account.id)
        ]
        
        # Mock queries
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = sample_account
        
        mock_session.execute.return_value = mock_result
        
        # Soft delete account
        result = await account_service.delete_account(
            account_id=sample_account.id,
            deleted_by=uuid4()
        )
        
        # Verify soft deletion
        assert result["success"] is True
        assert sample_account.deleted_at is not None

    @pytest.mark.asyncio
    async def test_workspace_isolation_between_accounts(self, mock_session):
        """Test workspaces are isolated between different accounts."""
        workspace_service = WorkspaceService(mock_session)
        
        account1_id = uuid4()
        account2_id = uuid4()
        
        # Create workspace for account1
        workspace1 = Workspace(
            id=uuid4(),
            slug="engineering",
            name="Engineering",
            account_id=account1_id,
            is_active=True
        )
        
        # Try to access workspace1 from account2 (should fail)
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None  # Not found
        
        mock_session.execute.return_value = mock_result
        
        result = await workspace_service.get_workspace(
            workspace_id=workspace1.id,
            account_id=account2_id  # Different account
        )
        
        assert result["success"] is False
        assert "not found" in result["message"].lower()

    @pytest.mark.asyncio
    async def test_subscription_downgrade_enforcement(self, mock_session, sample_account):
        """Test subscription downgrade enforces new limits."""
        account_service = AccountService(mock_session)
        
        # Start with enterprise plan
        sample_account.subscription_tier = "enterprise"
        sample_account.max_users = 100
        sample_account.max_workspaces = 10
        
        # Mock current usage
        mock_user_count = MagicMock()
        mock_user_count.scalar.return_value = 15  # 15 users
        
        mock_workspace_count = MagicMock()
        mock_workspace_count.scalar.return_value = 3  # 3 workspaces
        
        mock_account_result = MagicMock()
        mock_account_result.scalar_one_or_none.return_value = sample_account
        
        mock_session.execute.side_effect = [
            mock_account_result,
            mock_user_count,
            mock_workspace_count
        ]
        
        # Downgrade to starter plan (10 users, 2 workspaces)
        result = await account_service.change_subscription(
            account_id=sample_account.id,
            new_plan="starter",
            max_users=10,
            max_workspaces=2
        )
        
        # Should fail due to exceeding new limits
        assert result["success"] is False
        assert "exceeds" in result["message"].lower()

    @pytest.mark.asyncio
    async def test_workspace_deactivation(self, mock_session, sample_workspace):
        """Test workspace deactivation."""
        workspace_service = WorkspaceService(mock_session)
        
        # Mock queries
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = sample_workspace
        
        mock_session.execute.return_value = mock_result
        
        # Deactivate workspace
        result = await workspace_service.deactivate_workspace(
            workspace_id=sample_workspace.id,
            account_id=sample_workspace.account_id,
            deactivated_by=uuid4()
        )
        
        assert result["success"] is True
        assert sample_workspace.is_active is False

    @pytest.mark.asyncio
    async def test_workspace_reactivation(self, mock_session, sample_workspace):
        """Test workspace reactivation."""
        workspace_service = WorkspaceService(mock_session)
        
        # Start with inactive workspace
        sample_workspace.is_active = False
        
        # Mock queries
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = sample_workspace
        
        mock_session.execute.return_value = mock_result
        
        # Reactivate workspace
        result = await workspace_service.reactivate_workspace(
            workspace_id=sample_workspace.id,
            account_id=sample_workspace.account_id,
            reactivated_by=uuid4()
        )
        
        assert result["success"] is True
        assert sample_workspace.is_active is True

    @pytest.mark.asyncio
    async def test_account_statistics(self, mock_session, sample_account):
        """Test getting account statistics."""
        account_service = AccountService(mock_session)
        
        # Mock statistics queries
        mock_user_count = MagicMock()
        mock_user_count.scalar.return_value = 25
        
        mock_workspace_count = MagicMock()
        mock_workspace_count.scalar.return_value = 5
        
        mock_active_users = MagicMock()
        mock_active_users.scalar.return_value = 20
        
        mock_session.execute.side_effect = [
            mock_user_count,
            mock_workspace_count,
            mock_active_users
        ]
        
        # Get statistics
        result = await account_service.get_account_statistics(sample_account.id)
        
        assert result["success"] is True
        assert result["data"]["total_users"] == 25
        assert result["data"]["total_workspaces"] == 5
        assert result["data"]["active_users"] == 20

    @pytest.mark.asyncio
    async def test_workspace_clone(self, mock_session, sample_workspace):
        """Test cloning a workspace with settings."""
        workspace_service = WorkspaceService(mock_session)
        
        # Mock getting source workspace
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = sample_workspace
        
        mock_session.execute.return_value = mock_result
        
        # Clone workspace
        result = await workspace_service.clone_workspace(
            source_workspace_id=sample_workspace.id,
            new_name="Engineering Copy",
            new_slug="engineering-copy",
            account_id=sample_workspace.account_id,
            created_by=uuid4()
        )
        
        assert result["success"] is True
        assert mock_session.add.called
        assert mock_session.commit.called

    @pytest.mark.asyncio
    async def test_account_onboarding_flow(self, mock_session):
        """Test complete account onboarding flow."""
        account_service = AccountService(mock_session)
        
        # Step 1: Create account
        new_account = Account(
            id=uuid4(),
            slug="startup",
            name="Startup Inc",
            display_name="Startup Inc",
            status="active",
            subscription_tier="trial"
        )
        
        # Step 2: Create admin user
        admin_user = User(
            id=uuid4(),
            email="founder@startup.com",
            first_name="Founder",
            last_name="Admin",
            username="founder",
            status="active",
            account_id=new_account.id
        )
        
        # Step 3: Create default workspace
        default_workspace = Workspace(
            id=uuid4(),
            slug="default",
            name="Default Workspace",
            account_id=new_account.id,
            is_default=True,
            is_active=True
        )
        
        # Mock onboarding steps
        mock_session.execute.side_effect = [
            MagicMock(scalar_one_or_none=MagicMock(return_value=None)),  # No existing account
        ]
        
        # Execute onboarding
        result = await account_service.onboard_new_account(
            company_name="Startup Inc",
            company_slug="startup",
            admin_email="founder@startup.com",
            admin_first_name="Founder",
            admin_last_name="Admin"
        )
        
        assert result["success"] is True
        assert "account" in result["data"]
        assert "admin_user" in result["data"]
        assert "default_workspace" in result["data"]