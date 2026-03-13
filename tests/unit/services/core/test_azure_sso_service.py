"""
Unit tests for Azure SSO service token verification.

Tests validate_azure_token error handling (issuer/audience, malformed tokens)
and verify_azure_token_and_get_user flow with mocked token validation.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from core_platform.services.azure_sso_service import AzureSSOService, AzureSSOConfig
from core_platform.exceptions.business import AuthenticationException


class TestAzureSSOServiceValidateToken:
    """Test Azure JWT validation and error handling."""

    @pytest.fixture
    def azure_config_mock(self):
        """Azure config with test tenant/client."""
        config = MagicMock(spec=AzureSSOConfig)
        config.tenant_id = "test-tenant-id"
        config.client_id = "test-client-id"
        config.client_secret = "secret"
        config.v2_issuer = "https://login.microsoftonline.com/test-tenant-id/v2.0"
        config.v1_issuer = "https://sts.windows.net/test-tenant-id/"
        return config

    @pytest.fixture
    def service_with_mock_config(self, azure_config_mock):
        """AzureSSOService with mocked config and no session (validation only)."""
        svc = AzureSSOService(session=None)
        svc.azure_config = azure_config_mock
        return svc

    @pytest.mark.asyncio
    async def test_validate_azure_token_invalid_format_raises(self, service_with_mock_config):
        """Malformed or invalid token raises AuthenticationException."""
        invalid_token = "only.two"
        with pytest.raises(AuthenticationException) as exc_info:
            await service_with_mock_config.validate_azure_token(invalid_token)
        msg = str(exc_info.value).lower()
        assert "invalid" in msg or "token" in msg or "format" in msg or "decoding" in msg

    @pytest.mark.asyncio
    async def test_validate_azure_token_missing_kid_in_header(self, service_with_mock_config):
        """Token with header missing 'kid' raises AuthenticationException."""
        # Build a token with valid 3-part structure but header without kid (jose accepts this)
        import base64
        import json
        # No spaces in JSON so jose base64url decode works
        header = json.dumps({"alg": "RS256"}, separators=(",", ":")).encode()
        payload = json.dumps({"sub": "user-id", "email": "u@example.com"}, separators=(",", ":")).encode()
        def b64url(b):
            return base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii").replace("+", "-").replace("/", "_")
        no_kid_token = f"{b64url(header)}.{b64url(payload)}.sig"
        with pytest.raises(AuthenticationException) as exc_info:
            await service_with_mock_config.validate_azure_token(no_kid_token)
        msg = str(exc_info.value).lower()
        assert "missing key id" in msg or "kid" in msg or "invalid" in msg or "key" in msg

    @pytest.mark.asyncio
    async def test_validate_azure_token_key_not_in_jwks_raises(self, service_with_mock_config):
        """When JWKS does not contain the token's kid, raise AuthenticationException."""
        import base64
        import json
        v2_issuer = "https://login.microsoftonline.com/test-tenant-id/v2.0"
        header = json.dumps({"alg": "RS256", "kid": "unknown-kid"}).encode()
        payload = json.dumps({"sub": "user-id", "email": "u@example.com", "iss": v2_issuer}).encode()
        def b64url(b):
            return base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")
        token = f"{b64url(header)}.{b64url(payload)}.sig"
        # JWKS returns empty keys so kid won't be found
        service_with_mock_config.azure_config.get_jwks_keys = AsyncMock(return_value={"keys": []})
        with pytest.raises(AuthenticationException) as exc_info:
            await service_with_mock_config.validate_azure_token(token)
        assert "not found" in str(exc_info.value).lower() or "key" in str(exc_info.value).lower()


class TestAzureSSOServiceVerifyAndGetUser:
    """Test verify_azure_token_and_get_user with mocked token validation."""

    @pytest.fixture
    def mock_session(self):
        return AsyncMock()

    @pytest.mark.asyncio
    async def test_verify_raises_when_token_validation_fails(self, mock_session):
        """When validate_azure_token raises, verify_azure_token_and_get_user re-raises AuthenticationException."""
        service = AzureSSOService(session=mock_session)
        if not service.azure_config.is_configured():
            pytest.skip("Azure SSO not configured (missing env)")
        with patch.object(service, "validate_azure_token", AsyncMock(side_effect=AuthenticationException("Invalid token"))):
            with pytest.raises(AuthenticationException) as exc_info:
                await service.verify_azure_token_and_get_user(
                    session=mock_session,
                    azure_token="bad-token",
                    user_info={"email": "user@example.com", "name": "User Name"}
                )
        assert "Invalid" in str(exc_info.value) or "token" in str(exc_info.value).lower()

    @pytest.mark.asyncio
    async def test_verify_raises_when_no_email_in_token_or_user_info(self, mock_session):
        """When validated claims and user_info have no email, raise AuthenticationException."""
        service = AzureSSOService(session=mock_session)
        if not service.azure_config.is_configured():
            pytest.skip("Azure SSO not configured (missing env)")
        with patch.object(service, "validate_azure_token", AsyncMock(return_value={"sub": "oid-123"})):
            with pytest.raises(AuthenticationException) as exc_info:
                await service.verify_azure_token_and_get_user(
                    session=mock_session,
                    azure_token="any",
                    user_info={}
                )
        assert "email" in str(exc_info.value).lower()
