"""
Comprehensive Authentication Integration Tests

Tests the complete authentication system including:
- User login and logout
- Token generation and refresh
- Password reset flow
- Multi-tenant authentication
- Session management
"""

import pytest
from uuid import UUID, uuid4
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, timedelta
import jwt

from core_platform.services.auth_service import AuthService
from core_platform.services.core.user_service import UserService
from core_platform.entities.core.user import User
from core_platform.entities.core.account import Account
from core_platform.entities.core.workspace import Workspace
from core_platform.entities.core.memberships import AccountMembership
from core_platform.services.token_service import create_access_token, decode_token
from core_platform.auth.core.token_helpers import create_refresh_token, verify_refresh_token


class TestAuthIntegration:
    """Test complete authentication system integration."""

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
    def sample_user(self):
        """Create sample user."""
        user = User(
            id=uuid4(),
            email="test@example.com",
            first_name="Test",
            last_name="User",
            username="testuser",
            status="active",
            account_id=uuid4()
        )
        user.set_password("Test@123")
        return user

    @pytest.fixture
    def sample_account(self):
        """Create sample account."""
        return Account(
            id=uuid4(),
            slug="test-company",
            name="Test Company",
            display_name="Test Company",
            status="active",
            subscription_tier="active"
        )

    @pytest.fixture
    def sample_workspace(self, sample_account):
        """Create sample workspace."""
        return Workspace(
            id=uuid4(),
            slug="engineering",
            name="Engineering",
            account_id=sample_account.id,
            is_default=True,
            is_active=True
        )

    @pytest.fixture
    def sample_membership(self, sample_user, sample_account):
        """Create sample account membership."""
        return AccountMembership(
            id=uuid4(),
            user_id=sample_user.id,
            account_id=sample_account.id,
            status="active",
            role="admin"
        )

    @pytest.mark.asyncio
    async def test_successful_login(self, mock_session, sample_user, sample_account, sample_workspace, sample_membership):
        """Test successful user login with token generation."""
        auth_service = AuthService(mock_session)
        
        # Setup membership relationship
        sample_membership.account = sample_account
        
        # Mock database queries
        # 1. Find user by email
        mock_user_result = MagicMock()
        mock_user_result.scalar_one_or_none.return_value = sample_user
        
        # 2. Get account membership
        mock_membership_result = MagicMock()
        mock_membership_result.scalars.return_value.first.return_value = sample_membership
        
        # 3. Get workspace
        mock_workspace_result = MagicMock()
        mock_workspace_result.scalar_one_or_none.return_value = sample_workspace
        
        mock_session.execute.side_effect = [
            mock_user_result,
            mock_membership_result,
            mock_workspace_result
        ]
        
        # Perform login
        result = await auth_service.authenticate(
            session=mock_session,
            email="test@example.com",
            password="Test@123",
            account_slug=None
        )
        
        # Verify success
        assert result["success"] is True
        assert "access_token" in result
        assert "refresh_token" in result
        assert result["user"]["email"] == "test@example.com"
        assert result["account"]["slug"] == "test-company"
        assert result["workspace"]["slug"] == "engineering"

    @pytest.mark.asyncio
    async def test_login_with_invalid_password(self, mock_session, sample_user):
        """Test login failure with incorrect password."""
        auth_service = AuthService(mock_session)
        
        # Mock finding user
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = sample_user
        mock_session.execute.return_value = mock_result
        
        # Attempt login with wrong password
        result = await auth_service.authenticate(
            session=mock_session,
            email="test@example.com",
            password="WrongPassword",
            account_slug=None
        )
        
        # Verify failure
        assert result["success"] is False
        assert result["message"] == "Invalid email or password"

    @pytest.mark.asyncio
    async def test_login_with_nonexistent_user(self, mock_session):
        """Test login with non-existent user."""
        auth_service = AuthService(mock_session)
        
        # Mock user not found
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result
        
        # Attempt login
        result = await auth_service.authenticate(
            session=mock_session,
            email="nonexistent@example.com",
            password="Test@123",
            account_slug=None
        )
        
        # Verify failure
        assert result["success"] is False
        assert result["message"] == "Invalid email or password"

    @pytest.mark.asyncio
    async def test_login_with_inactive_user(self, mock_session, sample_user):
        """Test login with inactive user account."""
        auth_service = AuthService(mock_session)
        
        # Set user as inactive
        sample_user.status = "inactive"
        
        # Mock finding user
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = sample_user
        mock_session.execute.return_value = mock_result
        
        # Mock the auth context check
        with patch.object(auth_service, '_get_user_auth_context') as mock_context:
            mock_context.return_value = None  # No valid context for inactive user
            
            # Attempt login
            result = await auth_service.authenticate(
                session=mock_session,
                email="test@example.com",
                password="Test@123",
                account_slug=None
            )
            
            # Verify failure
            assert result["success"] is False
            assert "not active" in result["message"] or "invalid context" in result["message"]

    @pytest.mark.asyncio
    async def test_multi_tenant_login(self, mock_session, sample_user, sample_account, sample_workspace, sample_membership):
        """Test login with specific account slug (multi-tenant)."""
        auth_service = AuthService(mock_session)
        
        sample_membership.account = sample_account
        
        # Mock database queries
        mock_user_result = MagicMock()
        mock_user_result.scalar_one_or_none.return_value = sample_user
        
        mock_membership_result = MagicMock()
        mock_membership_result.scalars.return_value.first.return_value = sample_membership
        
        mock_workspace_result = MagicMock()
        mock_workspace_result.scalar_one_or_none.return_value = sample_workspace
        
        mock_session.execute.side_effect = [
            mock_user_result,
            mock_membership_result,
            mock_workspace_result
        ]
        
        # Login with account slug
        result = await auth_service.authenticate(
            session=mock_session,
            email="test@example.com",
            password="Test@123",
            account_slug="test-company"
        )
        
        assert result["success"] is True
        assert result["account"]["slug"] == "test-company"

    @pytest.mark.asyncio
    async def test_token_refresh(self, mock_session, sample_user, sample_account, sample_workspace, sample_membership):
        """Test refreshing access token with refresh token."""
        auth_service = AuthService(mock_session)
        
        sample_membership.account = sample_account
        
        # Create a refresh token
        refresh_token = create_refresh_token(
            user_id=str(sample_user.id),
            email=sample_user.email,
            username=sample_user.username,
            roles=["admin"]
        )
        
        # Mock database queries
        mock_user_result = MagicMock()
        mock_user_result.scalar_one_or_none.return_value = sample_user
        
        mock_membership_result = MagicMock()
        mock_membership_result.scalar_one_or_none.return_value = sample_membership
        
        mock_workspace_result = MagicMock()
        mock_workspace_result.scalar_one_or_none.return_value = sample_workspace
        
        mock_session.execute.side_effect = [
            mock_user_result,
            mock_membership_result,
            mock_workspace_result
        ]
        
        # Refresh token
        result = await auth_service.refresh_token_with_validation(refresh_token)
        
        assert result["success"] is True
        assert "access_token" in result
        assert result["expires_in"] == 3600

    @pytest.mark.asyncio
    async def test_token_refresh_with_expired_token(self, mock_session):
        """Test token refresh with expired refresh token."""
        auth_service = AuthService(mock_session)
        
        # Create an expired token (mock it)
        with patch('core_platform.auth.core.token_helpers.verify_refresh_token') as mock_verify:
            mock_verify.return_value = None  # Invalid/expired token
            
            result = await auth_service.refresh_token_with_validation("expired_token")
            
            assert result["success"] is False
            assert "Invalid or expired" in result["message"]

    @pytest.mark.asyncio
    async def test_logout(self, mock_session, sample_user):
        """Test user logout."""
        auth_service = AuthService(mock_session)
        
        # Perform logout
        result = await auth_service.logout(
            user_id=sample_user.id,
            refresh_token="some_refresh_token"
        )
        
        assert result["success"] is True
        assert result["message"] == "Logged out successfully"

    @pytest.mark.asyncio
    async def test_get_user_info(self, mock_session, sample_user, sample_account, sample_membership):
        """Test getting user information."""
        auth_service = AuthService(mock_session)
        
        sample_membership.account = sample_account
        
        # Mock getting memberships
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [sample_membership]
        mock_session.execute.return_value = mock_result
        
        # Get user info
        result = await auth_service.get_user_info(sample_user.id)
        
        assert "accounts" in result
        assert len(result["accounts"]) == 1
        assert result["accounts"][0]["slug"] == "test-company"

    @pytest.mark.asyncio
    async def test_password_reset_request(self, mock_session, sample_user):
        """Test requesting password reset."""
        user_service = UserService(mock_session)
        
        # Mock finding user
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = sample_user
        mock_session.execute.return_value = mock_result
        
        # Mock email sending
        with patch.object(user_service, '_send_reset_email') as mock_send:
            mock_send.return_value = True
            
            # Request reset
            result = await user_service.request_password_reset("test@example.com")
            
            assert result["success"] is True
            assert "reset link has been sent" in result["message"]

    @pytest.mark.asyncio
    async def test_password_reset_confirm(self, mock_session, sample_user):
        """Test confirming password reset with token."""
        user_service = UserService(mock_session)
        
        # Generate reset token
        sample_user.password_reset_token = "valid_reset_token"
        sample_user.password_reset_expires = datetime.utcnow() + timedelta(hours=1)
        
        # Mock finding user by token
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = sample_user
        mock_session.execute.return_value = mock_result
        
        # Confirm reset
        result = await user_service.confirm_password_reset(
            token="valid_reset_token",
            new_password="NewPassword@123"
        )
        
        assert result["success"] is True
        assert "successfully" in result["message"]

    @pytest.mark.asyncio
    async def test_password_reset_with_expired_token(self, mock_session, sample_user):
        """Test password reset with expired token."""
        user_service = UserService(mock_session)
        
        # Set expired token
        sample_user.password_reset_token = "expired_token"
        sample_user.password_reset_expires = datetime.utcnow() - timedelta(hours=1)
        
        # Mock finding user
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = sample_user
        mock_session.execute.return_value = mock_result
        
        # Attempt reset
        result = await user_service.confirm_password_reset(
            token="expired_token",
            new_password="NewPassword@123"
        )
        
        assert result["success"] is False
        assert "expired" in result["message"].lower()

    @pytest.mark.asyncio
    async def test_token_decode_and_validation(self):
        """Test JWT token creation and decoding."""
        token_data = {
            "sub": str(uuid4()),
            "email": "test@example.com",
            "account_id": str(uuid4()),
            "workspace_id": str(uuid4()),
            "roles": ["admin"],
            "permissions": ["user.create", "user.read"]
        }
        
        # Create token
        access_token = create_access_token(token_data)
        
        # Decode token
        decoded = decode_token(access_token)
        
        assert decoded["email"] == "test@example.com"
        assert decoded["roles"] == ["admin"]
        assert "exp" in decoded  # Has expiration

    @pytest.mark.asyncio
    async def test_concurrent_login_sessions(self, mock_session, sample_user, sample_account, sample_workspace, sample_membership):
        """Test handling multiple concurrent login sessions."""
        auth_service = AuthService(mock_session)
        
        sample_membership.account = sample_account
        
        # Mock for two concurrent logins
        mock_user_result = MagicMock()
        mock_user_result.scalar_one_or_none.return_value = sample_user
        
        mock_membership_result = MagicMock()
        mock_membership_result.scalars.return_value.first.return_value = sample_membership
        
        mock_workspace_result = MagicMock()
        mock_workspace_result.scalar_one_or_none.return_value = sample_workspace
        
        # Reset mock for each login
        mock_session.execute.side_effect = [
            mock_user_result,
            mock_membership_result,
            mock_workspace_result,
            mock_user_result,
            mock_membership_result,
            mock_workspace_result
        ]
        
        # First login
        result1 = await auth_service.authenticate(
            session=mock_session,
            email="test@example.com",
            password="Test@123",
            account_slug=None
        )
        
        # Second login (different device/browser)
        result2 = await auth_service.authenticate(
            session=mock_session,
            email="test@example.com",
            password="Test@123",
            account_slug=None
        )
        
        # Both should succeed with different tokens
        assert result1["success"] is True
        assert result2["success"] is True
        assert result1["access_token"] != result2["access_token"]

    @pytest.mark.asyncio
    async def test_login_updates_last_login_timestamp(self, mock_session, sample_user, sample_account, sample_workspace, sample_membership):
        """Test that successful login updates last_login_at timestamp."""
        auth_service = AuthService(mock_session)
        
        sample_membership.account = sample_account
        original_last_login = sample_user.last_login_at
        
        # Mock database
        mock_user_result = MagicMock()
        mock_user_result.scalar_one_or_none.return_value = sample_user
        
        mock_membership_result = MagicMock()
        mock_membership_result.scalars.return_value.first.return_value = sample_membership
        
        mock_workspace_result = MagicMock()
        mock_workspace_result.scalar_one_or_none.return_value = sample_workspace
        
        mock_session.execute.side_effect = [
            mock_user_result,
            mock_membership_result,
            mock_workspace_result
        ]
        
        # Login
        result = await auth_service.authenticate(
            session=mock_session,
            email="test@example.com",
            password="Test@123",
            account_slug=None
        )
        
        assert result["success"] is True
        # Check that last_login_at was updated
        assert sample_user.last_login_at is not None
        if original_last_login:
            assert sample_user.last_login_at > original_last_login