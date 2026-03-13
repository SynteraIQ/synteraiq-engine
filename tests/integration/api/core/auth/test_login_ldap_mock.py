"""
Integration tests for login with mocked LDAP external API.

Tests the flow: user id + password -> AuthService.authenticate -> ldap_service.verify_credentials
with verify_credentials mocked (success returns user attributes, failure returns None).
Regression-safe for the "user id + password -> API validate" path.
"""

import pytest
from unittest.mock import patch, AsyncMock, MagicMock
from uuid import uuid4

from core_platform.services.auth_service import AuthService
from core_platform.entities.core.user import User
from core_platform.entities.core.account import Account
from core_platform.entities.core.workspace import Workspace
from core_platform.entities.core.memberships import AccountMembership
from sqlalchemy.ext.asyncio import AsyncSession


LDAP_USER_EMAIL = "ldapmock@example.com"


@pytest.mark.integration
class TestLoginWithMockedLdapExternalApi:
    """Login flow with LDAP external API mocked (success and 401)."""

    @pytest.mark.asyncio
    async def test_login_success_when_ldap_external_api_returns_user_attrs(
        self, async_session: AsyncSession
    ):
        """When LDAP (mocked) returns user attributes and user exists in DB, login succeeds.
        Uses real async_session when test DB is available; otherwise skipped.
        """
        try:
            # Create minimal account, workspace, user, membership so authenticate can resolve context
            account = Account(
                id=uuid4(),
                name="Ldap Test Corp",
                slug="ldap-test-corp",
                display_name="Ldap Test Corp",
                type="business",
                status="active",
                country="USA",
                currency="USD",
                timezone="America/New_York",
                language="en",
                primary_email="admin@ldapcorp.com",
            )
            async_session.add(account)
            await async_session.flush()

            workspace = Workspace(
                id=uuid4(),
                slug="default",
                name="Default",
                account_id=account.id,
                is_default=True,
                is_active=True,
            )
            async_session.add(workspace)
            await async_session.flush()

            user = User(
                id=uuid4(),
                email=LDAP_USER_EMAIL,
                first_name="Ldap",
                last_name="Mock",
                username="ldapmock",
                status="active",
                account_id=account.id,
            )
            user.set_password("ignored")
            async_session.add(user)
            await async_session.flush()

            membership = AccountMembership(
                id=uuid4(),
                user_id=user.id,
                account_id=account.id,
                status="active",
                role="admin",
            )
            async_session.add(membership)
            await async_session.flush()
        except Exception as e:
            if "does not exist" in str(e) or "Connection" in type(e).__name__:
                pytest.skip(f"Test database not available: {e}")
            raise

        with patch("core_platform.services.auth_service.settings") as mock_settings:
            mock_settings.LDAP_AUTH_ENABLED = True
            mock_settings.LDAP_USE_EXTERNAL_API = True
            with patch(
                "core_platform.services.auth_service.ldap_service.verify_credentials"
            ) as mock_verify:
                mock_verify.return_value = {
                    "email": LDAP_USER_EMAIL,
                    "first_name": "Ldap",
                    "last_name": "Mock",
                }
                auth_service = AuthService(async_session)
                result = await auth_service.authenticate(
                    session=async_session,
                    email=LDAP_USER_EMAIL,
                    password="any-password",
                    account_slug=None,
                )
        assert result.get("success") is True
        assert "access_token" in result
        assert result.get("user", {}).get("email") == LDAP_USER_EMAIL
        mock_verify.assert_called_once_with(LDAP_USER_EMAIL, "any-password")

    @pytest.mark.asyncio
    async def test_login_401_when_ldap_external_api_returns_none(
        self, async_session: AsyncSession
    ):
        """When LDAP (mocked) returns None, login fails with success=False and message."""
        with patch("core_platform.services.auth_service.settings") as mock_settings:
            mock_settings.LDAP_AUTH_ENABLED = True
            mock_settings.LDAP_USE_EXTERNAL_API = True
            with patch(
                "core_platform.services.auth_service.ldap_service.verify_credentials"
            ) as mock_verify:
                mock_verify.return_value = None
                auth_service = AuthService(async_session)
                result = await auth_service.authenticate(
                    session=async_session,
                    email="unknown@example.com",
                    password="wrong",
                    account_slug=None,
                )
        assert result.get("success") is False
        assert "Invalid" in (result.get("message") or "")
        mock_verify.assert_called_once_with("unknown@example.com", "wrong")
