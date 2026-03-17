"""
Integration tests for UserService.create_user with optional LDAP resolution.

When the identifier is not an email (e.g. employee ID), user creation should succeed
without requiring LDAP to be enabled or LDAP resolution to succeed. The identifier
is stored as the user's login id (email field).
"""

import pytest
from uuid import uuid4
from unittest.mock import patch

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.core.user_service import UserService
from core_platform.entities.core.account import Account
from core_platform.entities.core.workspace import Workspace


@pytest.mark.integration
class TestUserServiceCreateOptionalLdap:
    """Create user with non-email identifier without requiring LDAP."""

    @pytest.fixture
    async def test_account(self, async_session: AsyncSession) -> Account:
        """Create a test account."""
        account = Account(
            id=uuid4(),
            name="Optional LDAP Test Corp",
            slug="optional-ldap-test",
            display_name="Optional LDAP Test Corp",
            type="business",
            status="active",
            subscription_tier="trial",
            country="USA",
            currency="USD",
            timezone="America/New_York",
            language="en",
            primary_email="admin@optionalldap.com",
        )
        async_session.add(account)
        await async_session.flush()
        return account

    @pytest.fixture
    async def test_workspace(self, async_session: AsyncSession, test_account: Account) -> Workspace:
        """Create a test workspace."""
        workspace = Workspace(
            id=uuid4(),
            account_id=test_account.id,
            name="Default",
            slug="default",
            description="Default workspace",
            type="DEPARTMENT",
            is_default=True,
            is_active=True,
        )
        async_session.add(workspace)
        await async_session.flush()
        return workspace

    @pytest.mark.asyncio
    async def test_create_user_with_non_email_identifier_when_ldap_disabled(
        self,
        async_session: AsyncSession,
        test_account: Account,
        test_workspace: Workspace,
    ):
        """When LDAP_AUTH_ENABLED is False, create_user accepts a non-email identifier and stores it as-is."""
        from core_platform import config

        with patch.object(config.settings, "LDAP_AUTH_ENABLED", False):

            user_service = UserService(async_session)
            current_user_id = uuid4()

            user, temp_password = await user_service.create_user(
                session=async_session,
                email="emp123",
                first_name="Test",
                last_name="User",
                password="TestPass1!",
                account_id=test_account.id,
                workspace_ids=[test_workspace.id],
                role_ids=[],
                department_ids=[],
                send_welcome_email=False,
                current_user_id=current_user_id,
            )

            assert user is not None
            assert user.email == "emp123"
            assert user.first_name == "Test"
            assert user.last_name == "User"
            assert temp_password is None  # we provided password

    @pytest.mark.asyncio
    async def test_create_user_with_non_email_identifier_when_ldap_resolution_fails(
        self,
        async_session: AsyncSession,
        test_account: Account,
        test_workspace: Workspace,
    ):
        """When LDAP is enabled but resolve_identifier fails/returns no email, create_user still succeeds with identifier."""
        from core_platform import config

        with patch.object(config.settings, "LDAP_AUTH_ENABLED", True):
            with patch(
                "core_platform.services.core.user_service.asyncio.to_thread",
                side_effect=Exception("LDAP connection failed"),
            ):
                user_service = UserService(async_session)
                current_user_id = uuid4()

                user, temp_password = await user_service.create_user(
                    session=async_session,
                    email="emp456",
                    first_name="Fallback",
                    last_name="User",
                    password="TestPass1!",
                    account_id=test_account.id,
                    workspace_ids=[test_workspace.id],
                    role_ids=[],
                    department_ids=[],
                    send_welcome_email=False,
                    current_user_id=current_user_id,
                )

                assert user is not None
                assert user.email == "emp456"
                assert user.first_name == "Fallback"
                assert user.last_name == "User"
