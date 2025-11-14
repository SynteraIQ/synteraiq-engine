"""
Unit tests for CurrentUser dependency with account settings.

Tests the enhanced CurrentUser class that includes currency/timezone/locale
settings from the Account entity.
"""

import pytest
from uuid import UUID, uuid4
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from api_gateway.dependencies.auth import CurrentUser, get_current_user
from core_platform.entities.core.account import Account


class TestCurrentUserEnhancement:
    """Test CurrentUser with account settings (currency, timezone, locale)."""

    @pytest.fixture
    def sample_account(self):
        """Create sample account with different currency settings."""
        return Account(
            id=uuid4(),
            slug="test-company",
            name="Test Company",
            display_name="Test Company Inc.",
            status="active",
            subscription_tier="active",
            currency="USD",  # Non-default currency
            timezone="America/New_York",  # Non-default timezone
            language="en-US"  # Non-default locale
        )

    @pytest.fixture
    def sample_account_default_settings(self):
        """Create sample account with default (INR) settings."""
        return Account(
            id=uuid4(),
            slug="india-company",
            name="India Company",
            display_name="India Company Pvt Ltd",
            status="active",
            subscription_tier="active",
            currency="INR",  # Default currency
            timezone="Asia/Kolkata",  # Default timezone
            language="en-IN"  # Default locale
        )


    def test_current_user_has_account_settings_fields(self):
        """Test that CurrentUser model has new account settings fields."""
        # Create a CurrentUser instance
        user = CurrentUser(
            id=uuid4(),
            email="test@example.com",
            username="testuser",
            first_name="Test",
            last_name="User",
            account_id=uuid4()
        )

        # Verify default values
        assert hasattr(user, 'account_currency')
        assert hasattr(user, 'currency_symbol')
        assert hasattr(user, 'account_timezone')
        assert hasattr(user, 'locale')

        # Check defaults
        assert user.account_currency == "INR"
        assert user.currency_symbol == "₹"
        assert user.account_timezone == "Asia/Kolkata"
        assert user.locale == "en-IN"

    def test_current_user_with_custom_currency(self):
        """Test CurrentUser with custom currency (USD)."""
        user = CurrentUser(
            id=uuid4(),
            email="test@example.com",
            username="testuser",
            first_name="Test",
            last_name="User",
            account_id=uuid4(),
            account_currency="USD",
            currency_symbol="$",
            account_timezone="America/New_York",
            locale="en-US"
        )

        assert user.account_currency == "USD"
        assert user.currency_symbol == "$"
        assert user.account_timezone == "America/New_York"
        assert user.locale == "en-US"

    def test_current_user_with_eur_currency(self):
        """Test CurrentUser with EUR currency."""
        user = CurrentUser(
            id=uuid4(),
            email="test@example.com",
            username="testuser",
            first_name="Test",
            last_name="User",
            account_id=uuid4(),
            account_currency="EUR",
            currency_symbol="€",
            account_timezone="Europe/London",
            locale="en-EU"
        )

        assert user.account_currency == "EUR"
        assert user.currency_symbol == "€"

    @pytest.mark.asyncio
    async def test_get_current_user_fetches_account_settings(self, sample_account):
        """Test that get_current_user() fetches account settings from database."""
        # Mock dependencies
        mock_session = AsyncMock()
        mock_credentials = MagicMock(spec=HTTPAuthorizationCredentials)
        mock_credentials.credentials = "valid_token"

        # Mock token payload
        user_id = uuid4()
        account_id = sample_account.id

        with patch('api_gateway.dependencies.auth.decode_token') as mock_decode:
            mock_decode.return_value = {
                "sub": str(user_id),
                "user_id": str(user_id),
                "email": "test@example.com",
                "username": "testuser",
                "first_name": "Test",
                "last_name": "User",
                "account_id": str(account_id),
                "workspace_id": None,
                "role": "admin",
                "roles": ["admin"],
                "permissions": ["user.create"]
            }

            # Mock database queries
            # 1. Workspace lookup (returns None for simplicity)
            mock_workspace_result = MagicMock()
            mock_workspace_result.first.return_value = None

            # 2. Account lookup (returns sample account with USD)
            mock_account_result = MagicMock()
            mock_account_result.scalar_one_or_none.return_value = sample_account

            mock_session.execute.side_effect = [
                mock_workspace_result,  # Workspace query
                mock_account_result,  # Account query
            ]

            # Call get_current_user
            current_user = await get_current_user(
                credentials=mock_credentials,
                session=mock_session
            )

            # Verify account settings were fetched
            assert current_user.account_currency == "USD"
            assert current_user.currency_symbol == "$"
            assert current_user.account_timezone == "America/New_York"
            assert current_user.locale == "en-US"

    @pytest.mark.asyncio
    async def test_get_current_user_with_inr_account(self, sample_account_default_settings):
        """Test get_current_user() with INR account (default settings)."""
        mock_session = AsyncMock()
        mock_credentials = MagicMock(spec=HTTPAuthorizationCredentials)
        mock_credentials.credentials = "valid_token"

        user_id = uuid4()
        account_id = sample_account_default_settings.id

        with patch('api_gateway.dependencies.auth.decode_token') as mock_decode:
            mock_decode.return_value = {
                "sub": str(user_id),
                "user_id": str(user_id),
                "email": "test@example.com",
                "first_name": "Test",
                "last_name": "User",
                "account_id": str(account_id),
                "workspace_id": None,
                "roles": ["user"],
                "permissions": []
            }

            # Mock database queries
            mock_workspace_result = MagicMock()
            mock_workspace_result.first.return_value = None

            mock_account_result = MagicMock()
            mock_account_result.scalar_one_or_none.return_value = sample_account_default_settings

            mock_session.execute.side_effect = [
                mock_workspace_result,
                mock_account_result,
            ]

            current_user = await get_current_user(
                credentials=mock_credentials,
                session=mock_session
            )

            # Verify INR settings
            assert current_user.account_currency == "INR"
            assert current_user.currency_symbol == "₹"
            assert current_user.account_timezone == "Asia/Kolkata"
            assert current_user.locale == "en-IN"

    @pytest.mark.asyncio
    async def test_get_current_user_handles_account_fetch_failure(self):
        """Test that get_current_user() uses defaults when account fetch fails."""
        mock_session = AsyncMock()
        mock_credentials = MagicMock(spec=HTTPAuthorizationCredentials)
        mock_credentials.credentials = "valid_token"

        user_id = uuid4()
        account_id = uuid4()

        with patch('api_gateway.dependencies.auth.decode_token') as mock_decode:
            mock_decode.return_value = {
                "sub": str(user_id),
                "user_id": str(user_id),
                "email": "test@example.com",
                "first_name": "Test",
                "last_name": "User",
                "account_id": str(account_id),
                "workspace_id": None,
                "roles": ["user"],
                "permissions": []
            }

            # Mock database queries
            mock_workspace_result = MagicMock()
            mock_workspace_result.first.return_value = None

            # Account query raises exception
            mock_session.execute.side_effect = [
                mock_workspace_result,
                Exception("Database connection error")
            ]

            current_user = await get_current_user(
                credentials=mock_credentials,
                session=mock_session
            )

            # Should use defaults when account fetch fails
            assert current_user.account_currency == "INR"
            assert current_user.currency_symbol == "₹"
            assert current_user.account_timezone == "Asia/Kolkata"
            assert current_user.locale == "en-IN"

    def test_currency_symbol_for_all_supported_currencies(self):
        """Test that currency symbols are correctly set for all supported currencies."""
        from core_platform.constants import get_currency_symbol

        test_cases = [
            ("INR", "₹"),
            ("USD", "$"),
            ("EUR", "€"),
            ("GBP", "£"),
        ]

        for currency_code, expected_symbol in test_cases:
            symbol = get_currency_symbol(currency_code)
            assert symbol == expected_symbol, f"Expected {expected_symbol} for {currency_code}, got {symbol}"

    def test_currency_locale_for_all_supported_currencies(self):
        """Test that currency locales are correctly set for all supported currencies."""
        from core_platform.constants import get_currency_locale

        test_cases = [
            ("INR", "en-IN"),
            ("USD", "en-US"),
            ("EUR", "en-EU"),
            ("GBP", "en-GB"),
        ]

        for currency_code, expected_locale in test_cases:
            locale = get_currency_locale(currency_code)
            assert locale == expected_locale, f"Expected {expected_locale} for {currency_code}, got {locale}"
