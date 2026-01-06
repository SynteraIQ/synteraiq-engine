"""
Microsoft OAuth 2.0 Handler

Handles OAuth 2.0 authentication flows for Microsoft 365 integration:
- Delegated flow (user consent with authorization code)
- Application flow (client credentials for background jobs)
- Token exchange and management
- State parameter validation for security
"""

from typing import Optional, Dict, Any, List
from uuid import UUID, uuid4
from datetime import datetime, timezone, timedelta
import secrets
import hashlib

import httpx
from urllib.parse import urlencode

from core_platform.config import settings
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class OAuthError(Exception):
    """Base exception for OAuth errors"""
    pass


class OAuthStateError(Exception):
    """Raised when OAuth state validation fails"""
    pass


class OAuthTokenError(Exception):
    """Raised when token exchange fails"""
    pass


class MicrosoftOAuthHandler:
    """
    Microsoft OAuth 2.0 handler with dual flow support.

    Supports:
    - Delegated flow (user consent): Authorization code flow
    - Application flow (background jobs): Client credentials flow

    Features:
    - State parameter generation and validation
    - Token exchange (authorization code for tokens)
    - Application token acquisition (client credentials)
    - PKCE support (future enhancement)
    """

    def __init__(self):
        """Initialize OAuth handler with Microsoft configuration"""
        self.client_id = settings.MICROSOFT_CLIENT_ID
        self.client_secret = settings.MICROSOFT_CLIENT_SECRET
        self.tenant_id = settings.MICROSOFT_TENANT_ID
        self.redirect_uri = settings.MICROSOFT_REDIRECT_URI

        # Microsoft OAuth endpoints
        self.authority = f"https://login.microsoftonline.com/{self.tenant_id}"
        self.authorize_endpoint = f"{self.authority}/oauth2/v2.0/authorize"
        self.token_endpoint = f"{self.authority}/oauth2/v2.0/token"

        # Validate configuration
        if not all([self.client_id, self.client_secret, self.tenant_id]):
            logger.warning(
                "Microsoft OAuth not fully configured. "
                "Set MICROSOFT_CLIENT_ID, CLIENT_SECRET, and TENANT_ID."
            )

    def is_configured(self) -> bool:
        """Check if OAuth handler is properly configured"""
        return bool(
            self.client_id and
            self.client_secret and
            self.tenant_id
        )

    def generate_state(
        self,
        user_id: UUID,
        provider_id: UUID,
        additional_data: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Generate secure state parameter for OAuth flow.

        The state parameter:
        - Prevents CSRF attacks
        - Carries user context through OAuth redirect
        - Is cryptographically secure

        Args:
            user_id: User ID
            provider_id: Integration provider ID
            additional_data: Optional additional data to encode

        Returns:
            Base64-encoded state string
        """
        # Generate random nonce
        nonce = secrets.token_urlsafe(32)

        # Build state payload
        state_data = {
            "user_id": str(user_id),
            "provider_id": str(provider_id),
            "nonce": nonce,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

        if additional_data:
            state_data["data"] = additional_data

        # Encode state (in production, consider signing/encrypting)
        import json
        import base64
        state_json = json.dumps(state_data)
        state_bytes = state_json.encode('utf-8')
        state_b64 = base64.urlsafe_b64encode(state_bytes).decode('utf-8')

        return state_b64

    def decode_state(self, state: str) -> Dict[str, Any]:
        """
        Decode and validate state parameter.

        Args:
            state: Base64-encoded state string

        Returns:
            Decoded state data

        Raises:
            OAuthStateError: If state is invalid or expired
        """
        try:
            import json
            import base64

            state_bytes = base64.urlsafe_b64decode(state.encode('utf-8'))
            state_json = state_bytes.decode('utf-8')
            state_data = json.loads(state_json)

            # Validate timestamp (state expires after 10 minutes)
            timestamp_str = state_data.get("timestamp")
            if timestamp_str:
                timestamp = datetime.fromisoformat(timestamp_str)
                age = datetime.now(timezone.utc) - timestamp
                if age > timedelta(minutes=10):
                    raise OAuthStateError("State parameter expired")

            return state_data

        except Exception as e:
            logger.error(f"Failed to decode state parameter: {e}")
            raise OAuthStateError(f"Invalid state parameter: {e}")

    def generate_auth_state(self, redirect_to: str) -> str:
        """
        Generate secure state parameter for OAuth authentication flow.

        The state parameter:
        - Prevents CSRF attacks
        - Carries redirect_to through OAuth redirect
        - Is cryptographically secure

        Args:
            redirect_to: Frontend URL to redirect to after authentication

        Returns:
            Base64-encoded state string
        """
        # Generate random nonce
        nonce = secrets.token_urlsafe(32)

        # Build state payload
        state_data = {
            "redirect_to": redirect_to,
            "nonce": nonce,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "type": "auth"  # Distinguish from integration state
        }

        # Encode state
        import json
        import base64
        state_json = json.dumps(state_data)
        state_bytes = state_json.encode('utf-8')
        state_b64 = base64.urlsafe_b64encode(state_bytes).decode('utf-8')

        return state_b64

    def decode_auth_state(self, state: str) -> Dict[str, Any]:
        """
        Decode and validate state parameter for authentication flow.

        Args:
            state: Base64-encoded state string

        Returns:
            Decoded state data with redirect_to

        Raises:
            OAuthStateError: If state is invalid or expired
        """
        try:
            import json
            import base64

            state_bytes = base64.urlsafe_b64decode(state.encode('utf-8'))
            state_json = state_bytes.decode('utf-8')
            state_data = json.loads(state_json)

            # Validate it's an auth state
            if state_data.get("type") != "auth":
                raise OAuthStateError("Invalid state type - expected auth state")

            # Validate timestamp (state expires after 10 minutes)
            timestamp_str = state_data.get("timestamp")
            if timestamp_str:
                timestamp = datetime.fromisoformat(timestamp_str)
                age = datetime.now(timezone.utc) - timestamp
                if age > timedelta(minutes=10):
                    raise OAuthStateError("State parameter expired")

            return state_data

        except Exception as e:
            logger.error(f"Failed to decode auth state parameter: {e}")
            raise OAuthStateError(f"Invalid state parameter: {e}")

    async def initiate_delegated_flow(
        self,
        user_id: UUID,
        provider_id: UUID,
        scopes: List[str],
        prompt: str = "consent"
    ) -> Dict[str, str]:
        """
        Initiate OAuth 2.0 delegated flow (user consent).

        Generates authorization URL for user to grant consent.

        Args:
            user_id: User ID
            provider_id: Integration provider ID
            scopes: List of Microsoft Graph scopes to request
            prompt: OAuth prompt parameter (consent, login, select_account)

        Returns:
            Dict with authorization_url and state

        Example:
            >>> result = await handler.initiate_delegated_flow(
            ...     user_id=uuid.uuid4(),
            ...     provider_id=uuid.uuid4(),
            ...     scopes=["Mail.Read", "Mail.Send", "offline_access"]
            ... )
            >>> print(result["authorization_url"])
        """
        # Generate state parameter
        state = self.generate_state(user_id, provider_id)

        # Build authorization URL
        params = {
            "client_id": self.client_id,
            "response_type": "code",
            "redirect_uri": self.redirect_uri,
            "scope": " ".join(scopes),
            "state": state,
            "prompt": prompt,
            "response_mode": "query",
        }

        authorization_url = f"{self.authorize_endpoint}?{urlencode(params)}"

        logger.info(
            f"Initiated OAuth delegated flow for user {user_id} "
            f"with scopes: {scopes}"
        )

        return {
            "authorization_url": authorization_url,
            "state": state
        }

    async def handle_callback(
        self,
        code: str,
        state: str
    ) -> Dict[str, Any]:
        """
        Handle OAuth callback and exchange authorization code for tokens.

        Args:
            code: Authorization code from OAuth callback
            state: State parameter for validation

        Returns:
            Dict with tokens and state data:
            {
                "access_token": str,
                "refresh_token": str,
                "expires_in": int,
                "token_type": str,
                "scope": str,
                "state_data": Dict
            }

        Raises:
            OAuthStateError: If state validation fails
            OAuthTokenError: If token exchange fails
        """
        # Validate and decode state
        state_data = self.decode_state(state)

        # Exchange authorization code for tokens
        token_data = {
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "code": code,
            "redirect_uri": self.redirect_uri,
            "grant_type": "authorization_code",
        }

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    self.token_endpoint,
                    data=token_data,
                    headers={"Content-Type": "application/x-www-form-urlencoded"}
                )

                if response.status_code != 200:
                    error_data = response.json() if response.text else {}
                    error_msg = error_data.get("error_description", response.text)
                    logger.error(f"Token exchange failed: {error_msg}")
                    raise OAuthTokenError(f"Token exchange failed: {error_msg}")

                token_response = response.json()

                logger.info(
                    f"Successfully exchanged authorization code for tokens "
                    f"(user_id: {state_data.get('user_id')})"
                )

                # Return tokens and state data
                return {
                    "access_token": token_response["access_token"],
                    "refresh_token": token_response.get("refresh_token"),
                    "expires_in": token_response.get("expires_in", 3600),
                    "token_type": token_response.get("token_type", "Bearer"),
                    "scope": token_response.get("scope", ""),
                    "state_data": state_data,
                    "id_token": token_response.get("id_token"),  # Optional
                }

        except httpx.HTTPError as e:
            logger.error(f"HTTP error during token exchange: {e}")
            raise OAuthTokenError(f"Token exchange failed: {e}")
        except Exception as e:
            logger.error(f"Unexpected error during token exchange: {e}")
            raise OAuthTokenError(f"Token exchange failed: {e}")

    async def refresh_access_token(
        self,
        refresh_token: str
    ) -> Dict[str, Any]:
        """
        Refresh access token using refresh token.

        Args:
            refresh_token: Refresh token

        Returns:
            Dict with new tokens:
            {
                "access_token": str,
                "refresh_token": str (optional),
                "expires_in": int,
                "token_type": str,
                "scope": str
            }

        Raises:
            OAuthTokenError: If token refresh fails
        """
        token_data = {
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        }

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    self.token_endpoint,
                    data=token_data,
                    headers={"Content-Type": "application/x-www-form-urlencoded"}
                )

                if response.status_code != 200:
                    error_data = response.json() if response.text else {}
                    error_msg = error_data.get("error_description", response.text)
                    logger.error(f"Token refresh failed: {error_msg}")
                    raise OAuthTokenError(f"Token refresh failed: {error_msg}")

                token_response = response.json()

                logger.info("Successfully refreshed access token")

                return {
                    "access_token": token_response["access_token"],
                    "refresh_token": token_response.get("refresh_token", refresh_token),
                    "expires_in": token_response.get("expires_in", 3600),
                    "token_type": token_response.get("token_type", "Bearer"),
                    "scope": token_response.get("scope", ""),
                }

        except httpx.HTTPError as e:
            logger.error(f"HTTP error during token refresh: {e}")
            raise OAuthTokenError(f"Token refresh failed: {e}")
        except Exception as e:
            logger.error(f"Unexpected error during token refresh: {e}")
            raise OAuthTokenError(f"Token refresh failed: {e}")

    async def get_application_token(
        self,
        scopes: List[str]
    ) -> Dict[str, Any]:
        """
        Get application-only token (client credentials flow).

        Used for background jobs that don't require user context.

        Args:
            scopes: List of application scopes (e.g., ["https://graph.microsoft.com/.default"])

        Returns:
            Dict with application token:
            {
                "access_token": str,
                "expires_in": int,
                "token_type": str
            }

        Raises:
            OAuthTokenError: If token acquisition fails

        Note:
            Application scopes use the format "https://graph.microsoft.com/.default"
            and require admin consent for the application.
        """
        token_data = {
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "scope": " ".join(scopes),
            "grant_type": "client_credentials",
        }

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    self.token_endpoint,
                    data=token_data,
                    headers={"Content-Type": "application/x-www-form-urlencoded"}
                )

                if response.status_code != 200:
                    error_data = response.json() if response.text else {}
                    error_msg = error_data.get("error_description", response.text)
                    logger.error(f"Application token acquisition failed: {error_msg}")
                    raise OAuthTokenError(f"Application token acquisition failed: {error_msg}")

                token_response = response.json()

                logger.info("Successfully acquired application token")

                return {
                    "access_token": token_response["access_token"],
                    "expires_in": token_response.get("expires_in", 3600),
                    "token_type": token_response.get("token_type", "Bearer"),
                    "scope": token_response.get("scope", ""),
                }

        except httpx.HTTPError as e:
            logger.error(f"HTTP error during application token acquisition: {e}")
            raise OAuthTokenError(f"Application token acquisition failed: {e}")
        except Exception as e:
            logger.error(f"Unexpected error during application token acquisition: {e}")
            raise OAuthTokenError(f"Application token acquisition failed: {e}")

