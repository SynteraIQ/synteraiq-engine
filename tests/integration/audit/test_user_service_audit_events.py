"""
Integration tests for User Service audit events.

Tests verify that audit events are properly emitted for:
- suspend_user
- reactivate_user
- change_password
- soft_delete_user
- request_password_reset
- confirm_password_reset
- direct_password_reset
"""

import pytest
from uuid import uuid4, UUID
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from core_platform.services.core.user_service import UserService
from core_platform.repositories.audit.event_store_repository import EventStoreRepository
from core_platform.entities.core.user import User
from core_platform.entities.core.account import Account
from core_platform.entities.enums import UserStatus


@pytest.mark.integration
class TestUserServiceAuditEvents:
    """Integration tests for user service audit event emission."""

    @pytest.fixture
    async def test_account(self, async_session: AsyncSession):
        """Create a test account."""
        account = Account(
            id=uuid4(),
            name="Test Account",
            display_name="Test Account",
            slug="test-account",
            type="enterprise",
            status="active",
            subscription_tier="premium",
            primary_email="admin@test.com",
            country="US",
            currency="USD"
        )
        async_session.add(account)
        await async_session.flush()
        return account

    @pytest.fixture
    async def test_user(self, async_session: AsyncSession, test_account: Account):
        """Create a test user."""
        user = User(
            id=uuid4(),
            account_id=test_account.id,
            email="testuser@test.com",
            full_name="Test User",
            password_hash="hashed_password",
            status=UserStatus.ACTIVE,
            is_active=True
        )
        async_session.add(user)
        await async_session.flush()
        return user

    @pytest.fixture
    def user_service(self, async_session: AsyncSession):
        """Create UserService instance."""
        return UserService(async_session)

    @pytest.fixture
    def event_repo(self, async_session: AsyncSession):
        """Create EventStoreRepository instance."""
        return EventStoreRepository(async_session)

    # ========================================================================
    # Test: user.suspended
    # ========================================================================

    @pytest.mark.asyncio
    async def test_suspend_user_emits_audit_event(
        self,
        user_service: UserService,
        event_repo: EventStoreRepository,
        test_user: User,
        test_account: Account
    ):
        """Test that suspend_user emits 'user.suspended' audit event."""
        # Arrange
        reason = "Policy violation"
        current_user_id = uuid4()

        # Act
        result = await user_service.suspend_user(
            user_id=test_user.id,
            reason=reason,
            current_user_id=current_user_id,
            request_id="test-request-123"
        )

        # Assert - Operation succeeded
        assert result is not None

        # Assert - Audit event was created
        events = await event_repo.get_entity_events(
            entity_type="user",
            entity_id=test_user.id
        )

        assert len(events) >= 1

        # Find the suspended event
        suspended_event = next((e for e in events if e.event_type == "user.suspended"), None)
        assert suspended_event is not None
        assert suspended_event.entity_type == "user"
        assert suspended_event.entity_id == test_user.id
        assert suspended_event.account_id == test_account.id
        assert suspended_event.actor_id == current_user_id

        # Assert - Payload contains expected data
        payload = suspended_event.payload
        assert payload["user_id"] == str(test_user.id)
        assert payload["email"] == test_user.email
        assert payload["reason"] == reason
        assert payload["previous_status"] == UserStatus.ACTIVE.value
        assert payload["new_status"] == UserStatus.SUSPENDED.value

    # ========================================================================
    # Test: user.reactivated
    # ========================================================================

    @pytest.mark.asyncio
    async def test_reactivate_user_emits_audit_event(
        self,
        user_service: UserService,
        event_repo: EventStoreRepository,
        test_user: User,
        test_account: Account,
        async_session: AsyncSession
    ):
        """Test that reactivate_user emits 'user.reactivated' audit event."""
        # Arrange - First suspend the user
        test_user.status = UserStatus.SUSPENDED
        async_session.add(test_user)
        await async_session.commit()

        reason = "Reinstated after review"
        current_user_id = uuid4()

        # Act
        result = await user_service.reactivate_user(
            user_id=test_user.id,
            reason=reason,
            current_user_id=current_user_id,
            request_id="test-request-456"
        )

        # Assert - Operation succeeded
        assert result is not None

        # Assert - Audit event was created
        events = await event_repo.get_entity_events(
            entity_type="user",
            entity_id=test_user.id
        )

        reactivated_event = next((e for e in events if e.event_type == "user.reactivated"), None)
        assert reactivated_event is not None
        assert reactivated_event.entity_type == "user"
        assert reactivated_event.entity_id == test_user.id
        assert reactivated_event.account_id == test_account.id
        assert reactivated_event.actor_id == current_user_id

        # Assert - Payload
        payload = reactivated_event.payload
        assert payload["user_id"] == str(test_user.id)
        assert payload["email"] == test_user.email
        assert payload["reason"] == reason
        assert payload["previous_status"] == UserStatus.SUSPENDED.value
        assert payload["new_status"] == UserStatus.ACTIVE.value

    # ========================================================================
    # Test: user.password_changed
    # ========================================================================

    @pytest.mark.asyncio
    async def test_change_password_emits_audit_event(
        self,
        user_service: UserService,
        event_repo: EventStoreRepository,
        test_user: User,
        test_account: Account
    ):
        """Test that change_password emits 'user.password_changed' audit event."""
        # Arrange
        new_password = "new_secure_password_123"

        # Act
        result = await user_service.change_password(
            user_id=test_user.id,
            new_password=new_password,
            request_id="test-request-789"
        )

        # Assert - Operation succeeded
        assert result is not None

        # Assert - Audit event was created
        events = await event_repo.get_entity_events(
            entity_type="user",
            entity_id=test_user.id
        )

        password_changed_event = next(
            (e for e in events if e.event_type == "user.password_changed"),
            None
        )
        assert password_changed_event is not None
        assert password_changed_event.entity_type == "user"
        assert password_changed_event.entity_id == test_user.id
        assert password_changed_event.account_id == test_account.id
        assert password_changed_event.actor_id == test_user.id  # Self-change

        # Assert - Payload
        payload = password_changed_event.payload
        assert payload["user_id"] == str(test_user.id)
        assert payload["email"] == test_user.email
        assert payload["changed_by_self"] is True

    # ========================================================================
    # Test: user.deleted
    # ========================================================================

    @pytest.mark.asyncio
    async def test_soft_delete_user_emits_audit_event(
        self,
        user_service: UserService,
        event_repo: EventStoreRepository,
        test_user: User,
        test_account: Account
    ):
        """Test that soft_delete_user emits 'user.deleted' audit event."""
        # Arrange
        deleted_by = uuid4()

        # Act
        result = await user_service.soft_delete_user(
            user_id=test_user.id,
            deleted_by=deleted_by,
            request_id="test-request-delete"
        )

        # Assert - Operation succeeded
        assert result is not None

        # Assert - Audit event was created
        events = await event_repo.get_entity_events(
            entity_type="user",
            entity_id=test_user.id
        )

        deleted_event = next((e for e in events if e.event_type == "user.deleted"), None)
        assert deleted_event is not None
        assert deleted_event.entity_type == "user"
        assert deleted_event.entity_id == test_user.id
        assert deleted_event.account_id == test_account.id
        assert deleted_event.actor_id == deleted_by

        # Assert - Payload
        payload = deleted_event.payload
        assert payload["user_id"] == str(test_user.id)
        assert payload["email"] == test_user.email
        assert payload["deletion_type"] == "soft_delete"

    # ========================================================================
    # Test: auth.password_reset_requested
    # ========================================================================

    @pytest.mark.asyncio
    async def test_request_password_reset_emits_audit_event(
        self,
        user_service: UserService,
        event_repo: EventStoreRepository,
        test_user: User,
        test_account: Account
    ):
        """Test that request_password_reset emits 'auth.password_reset_requested' audit event."""
        # Act
        result = await user_service.request_password_reset(email=test_user.email)

        # Assert - Operation succeeded
        assert result is not None

        # Assert - Audit event was created
        events = await event_repo.get_entity_events(
            entity_type="user",
            entity_id=test_user.id
        )

        reset_requested_event = next(
            (e for e in events if e.event_type == "auth.password_reset_requested"),
            None
        )
        assert reset_requested_event is not None
        assert reset_requested_event.entity_type == "user"
        assert reset_requested_event.entity_id == test_user.id
        assert reset_requested_event.account_id == test_account.id
        assert reset_requested_event.actor_id == test_user.id  # Self-requested

        # Assert - Payload
        payload = reset_requested_event.payload
        assert payload["user_id"] == str(test_user.id)
        assert payload["email"] == test_user.email
        assert "token_expires" in payload

    # ========================================================================
    # Test: auth.password_reset_completed (confirm_password_reset)
    # ========================================================================

    @pytest.mark.asyncio
    async def test_confirm_password_reset_emits_audit_event(
        self,
        user_service: UserService,
        event_repo: EventStoreRepository,
        test_user: User,
        test_account: Account,
        async_session: AsyncSession
    ):
        """Test that confirm_password_reset emits 'auth.password_reset_completed' audit event."""
        # Arrange - Set reset token
        import secrets
        reset_token = secrets.token_urlsafe(32)
        test_user.password_reset_token = reset_token
        test_user.password_reset_expires = datetime.now(timezone.utc).replace(
            tzinfo=None
        ) + __import__('datetime').timedelta(hours=1)
        async_session.add(test_user)
        await async_session.commit()

        # Act
        result = await user_service.confirm_password_reset(
            token=reset_token,
            new_password="new_secure_password_456"
        )

        # Assert - Operation succeeded
        assert result is not None

        # Assert - Audit event was created
        events = await event_repo.get_entity_events(
            entity_type="user",
            entity_id=test_user.id
        )

        reset_completed_event = next(
            (e for e in events if e.event_type == "auth.password_reset_completed"),
            None
        )
        assert reset_completed_event is not None
        assert reset_completed_event.entity_type == "user"
        assert reset_completed_event.entity_id == test_user.id
        assert reset_completed_event.account_id == test_account.id
        assert reset_completed_event.actor_id == test_user.id

        # Assert - Payload
        payload = reset_completed_event.payload
        assert payload["user_id"] == str(test_user.id)
        assert payload["email"] == test_user.email
        assert payload["reset_method"] == "token"

    # ========================================================================
    # Test: auth.password_reset_completed (direct_password_reset)
    # ========================================================================

    @pytest.mark.asyncio
    async def test_direct_password_reset_emits_audit_event(
        self,
        user_service: UserService,
        event_repo: EventStoreRepository,
        test_user: User,
        test_account: Account
    ):
        """Test that direct_password_reset emits 'auth.password_reset_completed' audit event."""
        # Act
        result = await user_service.direct_password_reset(
            user_id=test_user.id,
            new_password="admin_reset_password_789"
        )

        # Assert - Operation succeeded
        assert result is not None

        # Assert - Audit event was created
        events = await event_repo.get_entity_events(
            entity_type="user",
            entity_id=test_user.id
        )

        reset_completed_event = next(
            (e for e in events if e.event_type == "auth.password_reset_completed"),
            None
        )
        assert reset_completed_event is not None
        assert reset_completed_event.entity_type == "user"
        assert reset_completed_event.entity_id == test_user.id
        assert reset_completed_event.account_id == test_account.id
        assert reset_completed_event.actor_id == test_user.id

        # Assert - Payload
        payload = reset_completed_event.payload
        assert payload["user_id"] == str(test_user.id)
        assert payload["email"] == test_user.email
        assert payload["reset_method"] == "direct"

    # ========================================================================
    # Test: Audit event isolation by account
    # ========================================================================

    @pytest.mark.asyncio
    async def test_audit_events_isolated_by_account(
        self,
        user_service: UserService,
        event_repo: EventStoreRepository,
        async_session: AsyncSession
    ):
        """Test that audit events are properly isolated by account."""
        # Arrange - Create two accounts and users
        account1 = Account(
            id=uuid4(),
            name="Account 1",
            display_name="Account 1",
            slug="account-1",
            type="enterprise",
            status="active",
            subscription_tier="premium",
            primary_email="admin1@test.com",
            country="US",
            currency="USD"
        )
        account2 = Account(
            id=uuid4(),
            name="Account 2",
            display_name="Account 2",
            slug="account-2",
            type="enterprise",
            status="active",
            subscription_tier="premium",
            primary_email="admin2@test.com",
            country="US",
            currency="USD"
        )
        async_session.add_all([account1, account2])
        await async_session.flush()

        user1 = User(
            id=uuid4(),
            account_id=account1.id,
            email="user1@test.com",
            full_name="User 1",
            password_hash="hashed",
            status=UserStatus.ACTIVE,
            is_active=True
        )
        user2 = User(
            id=uuid4(),
            account_id=account2.id,
            email="user2@test.com",
            full_name="User 2",
            password_hash="hashed",
            status=UserStatus.ACTIVE,
            is_active=True
        )
        async_session.add_all([user1, user2])
        await async_session.flush()

        # Act - Suspend both users
        await user_service.suspend_user(
            user_id=user1.id,
            reason="Test suspension 1",
            current_user_id=uuid4()
        )
        await user_service.suspend_user(
            user_id=user2.id,
            reason="Test suspension 2",
            current_user_id=uuid4()
        )

        # Assert - Get events for account 1 only
        account1_events = await event_repo.get_events_by_account(account_id=account1.id)
        account1_user_ids = {e.entity_id for e in account1_events}
        assert user1.id in account1_user_ids
        assert user2.id not in account1_user_ids

        # Assert - Get events for account 2 only
        account2_events = await event_repo.get_events_by_account(account_id=account2.id)
        account2_user_ids = {e.entity_id for e in account2_events}
        assert user2.id in account2_user_ids
        assert user1.id not in account2_user_ids
