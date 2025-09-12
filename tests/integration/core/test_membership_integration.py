"""
Membership Integration Tests

Tests the complete membership system including:
- Account membership management
- Workspace membership management
- User invitations
- Role assignments
- Cross-workspace access
"""

import pytest
from uuid import UUID, uuid4
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, timedelta
from typing import List, Optional

from core_platform.services.core.membership_service import MembershipService
from core_platform.services.core.user_service import UserService
from core_platform.entities.core.user import User
from core_platform.entities.core.account import Account
from core_platform.entities.core.workspace import Workspace
from core_platform.entities.core.memberships import AccountMembership, WorkspaceMembership
# Invitation entity would be created if needed
# For now, using a mock invitation object


class TestMembershipIntegration:
    """Test complete membership management integration."""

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

    @pytest.fixture
    def sample_account(self):
        """Create sample account."""
        return Account(
            id=uuid4(),
            slug="techcorp",
            name="Tech Corporation",
            display_name="Tech Corporation",
            status="active",
            subscription_tier="active",
            max_users=50
        )

    @pytest.fixture
    def sample_workspaces(self, sample_account):
        """Create sample workspaces."""
        return [
            Workspace(
                id=uuid4(),
                slug="engineering",
                name="Engineering",
                account_id=sample_account.id,
                is_active=True
            ),
            Workspace(
                id=uuid4(),
                slug="marketing",
                name="Marketing",
                account_id=sample_account.id,
                is_active=True
            ),
            Workspace(
                id=uuid4(),
                slug="sales",
                name="Sales",
                account_id=sample_account.id,
                is_active=True
            )
        ]

    @pytest.fixture
    def sample_users(self, sample_account):
        """Create sample users."""
        users = []
        for i in range(3):
            user = User(
                id=uuid4(),
                email=f"user{i}@techcorp.com",
                first_name=f"User",
                last_name=f"{i}",
                username=f"user{i}",
                status="active",
                account_id=sample_account.id
            )
            users.append(user)
        return users

    @pytest.mark.asyncio
    async def test_user_invitation_flow(self, mock_session, sample_account, sample_workspaces):
        """Test complete user invitation flow."""
        membership_service = MembershipService(mock_session)
        
        inviter_id = uuid4()
        invited_email = "newuser@techcorp.com"
        
        # Create invitation (mock object)
        invitation = MagicMock(
            id=uuid4(),
            email=invited_email,
            account_id=sample_account.id,
            workspace_id=sample_workspaces[0].id,
            role="member",
            invited_by=inviter_id,
            token=uuid4().hex,
            expires_at=datetime.utcnow() + timedelta(days=7),
            status="pending"
        )
        
        # Mock queries
        mock_existing_user = MagicMock()
        mock_existing_user.scalar_one_or_none.return_value = None  # User doesn't exist
        
        mock_existing_invitation = MagicMock()
        mock_existing_invitation.scalar_one_or_none.return_value = None  # No existing invitation
        
        mock_session.execute.side_effect = [
            mock_existing_user,
            mock_existing_invitation
        ]
        
        # Send invitation
        result = await membership_service.invite_user(
            email=invited_email,
            account_id=sample_account.id,
            workspace_id=sample_workspaces[0].id,
            role="member",
            invited_by=inviter_id
        )
        
        assert result["success"] is True
        assert mock_session.add.called  # Invitation created

    @pytest.mark.asyncio
    async def test_invitation_acceptance(self, mock_session, sample_account, sample_workspaces):
        """Test accepting an invitation."""
        membership_service = MembershipService(mock_session)
        
        # Create invitation (mock object)
        invitation = MagicMock(
            id=uuid4(),
            email="newuser@techcorp.com",
            account_id=sample_account.id,
            workspace_id=sample_workspaces[0].id,
            role="member",
            token=uuid4().hex,
            expires_at=datetime.utcnow() + timedelta(days=7),
            status="pending"
        )
        
        # Create new user
        new_user = User(
            id=uuid4(),
            email="newuser@techcorp.com",
            first_name="New",
            last_name="User",
            username="newuser",
            status="active",
            account_id=sample_account.id
        )
        
        # Mock queries
        mock_invitation_result = MagicMock()
        mock_invitation_result.scalar_one_or_none.return_value = invitation
        
        mock_user_result = MagicMock()
        mock_user_result.scalar_one_or_none.return_value = new_user
        
        mock_session.execute.side_effect = [
            mock_invitation_result,
            mock_user_result
        ]
        
        # Accept invitation
        result = await membership_service.accept_invitation(
            token=invitation.token,
            user_id=new_user.id
        )
        
        assert result["success"] is True
        assert invitation.status == "accepted"
        assert mock_session.add.called  # Memberships created

    @pytest.mark.asyncio
    async def test_account_membership_creation(self, mock_session, sample_account, sample_users):
        """Test creating account membership."""
        membership_service = MembershipService(mock_session)
        
        user = sample_users[0]
        
        # Mock checking existing membership
        mock_existing = MagicMock()
        mock_existing.scalar_one_or_none.return_value = None  # No existing membership
        
        mock_session.execute.return_value = mock_existing
        
        # Create membership
        result = await membership_service.create_account_membership(
            user_id=user.id,
            account_id=sample_account.id,
            role="admin"
        )
        
        assert result["success"] is True
        assert mock_session.add.called

    @pytest.mark.asyncio
    async def test_workspace_membership_creation(self, mock_session, sample_users, sample_workspaces):
        """Test creating workspace membership."""
        membership_service = MembershipService(mock_session)
        
        user = sample_users[0]
        workspace = sample_workspaces[0]
        
        # Mock checking existing membership
        mock_existing = MagicMock()
        mock_existing.scalar_one_or_none.return_value = None
        
        mock_session.execute.return_value = mock_existing
        
        # Create membership
        result = await membership_service.create_workspace_membership(
            user_id=user.id,
            workspace_id=workspace.id,
            role="admin"
        )
        
        assert result["success"] is True
        assert mock_session.add.called

    @pytest.mark.asyncio
    async def test_cross_workspace_access(self, mock_session, sample_users, sample_workspaces):
        """Test user accessing multiple workspaces."""
        membership_service = MembershipService(mock_session)
        
        user = sample_users[0]
        
        # Create memberships for multiple workspaces
        memberships = [
            WorkspaceMembership(
                id=uuid4(),
                user_id=user.id,
                workspace_id=sample_workspaces[0].id,
                role="admin",
                status="active"
            ),
            WorkspaceMembership(
                id=uuid4(),
                user_id=user.id,
                workspace_id=sample_workspaces[1].id,
                role="member",
                status="active"
            )
        ]
        
        # Mock getting user's workspace memberships
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = memberships
        
        mock_session.execute.return_value = mock_result
        
        # Get user's workspaces
        result = await membership_service.get_user_workspace_memberships(user.id)
        
        assert result["success"] is True
        assert len(result["data"]["memberships"]) == 2
        assert result["data"]["memberships"][0]["role"] == "admin"
        assert result["data"]["memberships"][1]["role"] == "member"

    @pytest.mark.asyncio
    async def test_membership_role_update(self, mock_session, sample_users, sample_workspaces):
        """Test updating membership role."""
        membership_service = MembershipService(mock_session)
        
        membership = WorkspaceMembership(
            id=uuid4(),
            user_id=sample_users[0].id,
            workspace_id=sample_workspaces[0].id,
            role="member",
            status="active"
        )
        
        # Mock getting membership
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = membership
        
        mock_session.execute.return_value = mock_result
        
        # Update role
        result = await membership_service.update_membership_role(
            membership_id=membership.id,
            new_role="admin",
            updated_by=uuid4()
        )
        
        assert result["success"] is True
        assert membership.role == "admin"

    @pytest.mark.asyncio
    async def test_membership_suspension(self, mock_session, sample_users, sample_account):
        """Test suspending user membership."""
        membership_service = MembershipService(mock_session)
        
        membership = AccountMembership(
            id=uuid4(),
            user_id=sample_users[0].id,
            account_id=sample_account.id,
            role="member",
            status="active"
        )
        
        # Mock getting membership
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = membership
        
        mock_session.execute.return_value = mock_result
        
        # Suspend membership
        result = await membership_service.suspend_membership(
            membership_id=membership.id,
            reason="Policy violation",
            suspended_by=uuid4()
        )
        
        assert result["success"] is True
        assert membership.status == "suspended"

    @pytest.mark.asyncio
    async def test_membership_reactivation(self, mock_session, sample_users, sample_account):
        """Test reactivating suspended membership."""
        membership_service = MembershipService(mock_session)
        
        membership = AccountMembership(
            id=uuid4(),
            user_id=sample_users[0].id,
            account_id=sample_account.id,
            role="member",
            status="suspended"
        )
        
        # Mock getting membership
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = membership
        
        mock_session.execute.return_value = mock_result
        
        # Reactivate membership
        result = await membership_service.reactivate_membership(
            membership_id=membership.id,
            reactivated_by=uuid4()
        )
        
        assert result["success"] is True
        assert membership.status == "active"

    @pytest.mark.asyncio
    async def test_bulk_invitation(self, mock_session, sample_account, sample_workspaces):
        """Test inviting multiple users at once."""
        membership_service = MembershipService(mock_session)
        
        emails = ["user1@example.com", "user2@example.com", "user3@example.com"]
        
        # Mock checking existing users
        mock_session.execute.return_value = MagicMock(scalar_one_or_none=MagicMock(return_value=None))
        
        # Send bulk invitations
        result = await membership_service.bulk_invite(
            emails=emails,
            account_id=sample_account.id,
            workspace_id=sample_workspaces[0].id,
            role="member",
            invited_by=uuid4()
        )
        
        assert result["success"] is True
        assert result["data"]["invited_count"] == 3
        assert mock_session.add.call_count >= 3  # At least 3 invitations

    @pytest.mark.asyncio
    async def test_membership_transfer(self, mock_session, sample_users, sample_workspaces):
        """Test transferring membership between workspaces."""
        membership_service = MembershipService(mock_session)
        
        user = sample_users[0]
        old_workspace = sample_workspaces[0]
        new_workspace = sample_workspaces[1]
        
        # Existing membership
        old_membership = WorkspaceMembership(
            id=uuid4(),
            user_id=user.id,
            workspace_id=old_workspace.id,
            role="admin",
            status="active"
        )
        
        # Mock queries
        mock_old_membership = MagicMock()
        mock_old_membership.scalar_one_or_none.return_value = old_membership
        
        mock_new_existing = MagicMock()
        mock_new_existing.scalar_one_or_none.return_value = None  # No existing in new workspace
        
        mock_session.execute.side_effect = [
            mock_old_membership,
            mock_new_existing
        ]
        
        # Transfer membership
        result = await membership_service.transfer_membership(
            user_id=user.id,
            from_workspace_id=old_workspace.id,
            to_workspace_id=new_workspace.id,
            transferred_by=uuid4()
        )
        
        assert result["success"] is True
        assert old_membership.status == "inactive"  # Old deactivated
        assert mock_session.add.called  # New membership created

    @pytest.mark.asyncio
    async def test_membership_delegation(self, mock_session, sample_users, sample_workspaces):
        """Test delegating admin privileges."""
        membership_service = MembershipService(mock_session)
        
        admin_user = sample_users[0]
        target_user = sample_users[1]
        workspace = sample_workspaces[0]
        
        # Admin membership
        admin_membership = WorkspaceMembership(
            id=uuid4(),
            user_id=admin_user.id,
            workspace_id=workspace.id,
            role="owner",
            status="active"
        )
        
        # Target membership
        target_membership = WorkspaceMembership(
            id=uuid4(),
            user_id=target_user.id,
            workspace_id=workspace.id,
            role="member",
            status="active"
        )
        
        # Mock queries
        mock_admin_result = MagicMock()
        mock_admin_result.scalar_one_or_none.return_value = admin_membership
        
        mock_target_result = MagicMock()
        mock_target_result.scalar_one_or_none.return_value = target_membership
        
        mock_session.execute.side_effect = [
            mock_admin_result,
            mock_target_result
        ]
        
        # Delegate admin rights
        result = await membership_service.delegate_admin_rights(
            delegator_id=admin_user.id,
            target_user_id=target_user.id,
            workspace_id=workspace.id
        )
        
        assert result["success"] is True
        assert target_membership.role == "admin"

    @pytest.mark.asyncio
    async def test_membership_history_tracking(self, mock_session, sample_users, sample_workspaces):
        """Test tracking membership changes history."""
        membership_service = MembershipService(mock_session)
        
        user = sample_users[0]
        workspace = sample_workspaces[0]
        
        # Create membership with history
        membership = WorkspaceMembership(
            id=uuid4(),
            user_id=user.id,
            workspace_id=workspace.id,
            role="member",
            status="active"
        )
        
        # Mock membership history
        history_entries = [
            {"action": "created", "role": "member", "timestamp": datetime.utcnow() - timedelta(days=30)},
            {"action": "role_updated", "old_role": "member", "new_role": "admin", "timestamp": datetime.utcnow() - timedelta(days=15)},
            {"action": "suspended", "reason": "Temporary", "timestamp": datetime.utcnow() - timedelta(days=7)},
            {"action": "reactivated", "timestamp": datetime.utcnow() - timedelta(days=1)}
        ]
        
        # Mock queries
        mock_membership_result = MagicMock()
        mock_membership_result.scalar_one_or_none.return_value = membership
        
        mock_history_result = MagicMock()
        mock_history_result.scalars.return_value.all.return_value = history_entries
        
        mock_session.execute.side_effect = [
            mock_membership_result,
            mock_history_result
        ]
        
        # Get membership history
        result = await membership_service.get_membership_history(membership.id)
        
        assert result["success"] is True
        assert len(result["data"]["history"]) == 4
        assert result["data"]["history"][0]["action"] == "created"

    @pytest.mark.asyncio
    async def test_workspace_member_limit(self, mock_session, sample_workspaces):
        """Test workspace member limit enforcement."""
        membership_service = MembershipService(mock_session)
        
        workspace = sample_workspaces[0]
        workspace.max_members = 5  # Set limit
        
        # Mock current member count
        mock_count_result = MagicMock()
        mock_count_result.scalar.return_value = 5  # Already at limit
        
        mock_session.execute.return_value = mock_count_result
        
        # Try to add new member
        result = await membership_service.create_workspace_membership(
            user_id=uuid4(),
            workspace_id=workspace.id,
            role="member"
        )
        
        assert result["success"] is False
        assert "limit" in result["message"].lower()

    @pytest.mark.asyncio
    async def test_orphaned_membership_cleanup(self, mock_session):
        """Test cleaning up orphaned memberships."""
        membership_service = MembershipService(mock_session)
        
        # Mock orphaned memberships (user deleted but membership remains)
        orphaned_memberships = [
            WorkspaceMembership(
                id=uuid4(),
                user_id=uuid4(),  # User doesn't exist
                workspace_id=uuid4(),
                status="active"
            )
            for _ in range(3)
        ]
        
        # Mock query
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = orphaned_memberships
        
        mock_session.execute.return_value = mock_result
        
        # Clean up orphaned memberships
        result = await membership_service.cleanup_orphaned_memberships()
        
        assert result["success"] is True
        assert result["data"]["cleaned_count"] == 3
        assert mock_session.delete.call_count == 3

    @pytest.mark.asyncio
    async def test_external_user_invitation(self, mock_session, sample_account, sample_workspaces):
        """Test inviting users from outside the organization."""
        membership_service = MembershipService(mock_session)
        
        external_email = "external@otherdomain.com"
        
        # Mock checking if email domain is allowed
        mock_domain_check = MagicMock()
        mock_domain_check.return_value = True  # Domain allowed
        
        with patch.object(membership_service, '_is_domain_allowed', mock_domain_check):
            # Mock no existing user
            mock_user_result = MagicMock()
            mock_user_result.scalar_one_or_none.return_value = None
            
            mock_session.execute.return_value = mock_user_result
            
            # Send invitation
            result = await membership_service.invite_external_user(
                email=external_email,
                account_id=sample_account.id,
                workspace_id=sample_workspaces[0].id,
                role="guest",
                invited_by=uuid4()
            )
            
            assert result["success"] is True
            assert mock_session.add.called