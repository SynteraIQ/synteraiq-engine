"""
Google OAuth 2.0 Handler

Handles OAuth 2.0 authentication flows for Google authentication:
- Authorization code flow for user login/signup
- Token exchange and management
- State parameter validation for security
"""

from typing import Optional, Dict, Any, List
from datetime import datetime, timezone, timedelta
import secrets

import httpx
from urllib.parse import urlencode

from core_platform.config import settings
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class GoogleOAuthError(Exception):
    """Base exception for Google OAuth errors"""
    pass


class GoogleOAuthStateError(Exception):
    """Raised when OAuth state validation fails"""
    pass


class GoogleOAuthTokenError(Exception):
    """Raised when token exchange fails"""
    pass


class GoogleOAuthHandler:
    """
    Google OAuth 2.0 handler for authentication flow.

    Supports:
    - Authorization code flow for user login/signup
    - Token exchange (authorization code for tokens)
    - State parameter generation and validation

    Features:
    - State parameter generation and validation
    - Token exchange (authorization code for tokens)
    """

    def __init__(self):
        """Initialize OAuth handler with Google configuration"""
        self.client_id = settings.GOOGLE_CLIENT_ID
        self.client_secret = settings.GOOGLE_CLIENT_SECRET
        self.redirect_uri = settings.GOOGLE_REDIRECT_URI

        # Google OAuth endpoints
        self.authorize_endpoint = "https://accounts.google.com/o/oauth2/v2/auth"
        self.token_endpoint = "https://oauth2.googleapis.com/token"
        self.userinfo_endpoint = "https://www.googleapis.com/oauth2/v2/userinfo"

        # Default scopes for authentication
        self.default_scopes = ["openid", "profile", "email"]

        # Validate configuration
        if not all([self.client_id, self.client_secret]):
            logger.warning(
                "Google OAuth not fully configured. "
                "Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET."
            )

    def is_configured(self) -> bool:
        """Check if OAuth handler is properly configured"""
        return bool(self.client_id and self.client_secret)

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
            GoogleOAuthStateError: If state is invalid or expired
        """
        try:
            import json
            import base64

            state_bytes = base64.urlsafe_b64decode(state.encode('utf-8'))
            state_json = state_bytes.decode('utf-8')
            state_data = json.loads(state_json)

            # Validate it's an auth state
            if state_data.get("type") != "auth":
                raise GoogleOAuthStateError("Invalid state type - expected auth state")

            # Validate timestamp (state expires after 10 minutes)
            timestamp_str = state_data.get("timestamp")
            if timestamp_str:
                timestamp = datetime.fromisoformat(timestamp_str)
                age = datetime.now(timezone.utc) - timestamp
                if age > timedelta(minutes=10):
                    raise GoogleOAuthStateError("State parameter expired")

            return state_data

        except Exception as e:
            logger.error(f"Failed to decode state parameter: {e}")
            raise GoogleOAuthStateError(f"Invalid state parameter: {e}")

    def initiate_auth_flow(self, redirect_to: str, scopes: Optional[List[str]] = None) -> Dict[str, str]:
        """
        Initiate OAuth 2.0 authentication flow.

        Generates authorization URL for user to authenticate.

        Args:
            redirect_to: Frontend URL to redirect to after authentication
            scopes: List of Google scopes to request (defaults to openid, profile, email)

        Returns:
            Dict with authorization_url and state

        Example:
            >>> result = handler.initiate_auth_flow(
            ...     redirect_to="http://localhost:3002/apps"
            ... )
            >>> print(result["authorization_url"])
        """
        # Generate state parameter
        state = self.generate_auth_state(redirect_to)

        # Use provided scopes or defaults
        requested_scopes = scopes or self.default_scopes

        # Build authorization URL
        params = {
            "client_id": self.client_id,
            "response_type": "code",
            "redirect_uri": self.redirect_uri,
            "scope": " ".join(requested_scopes),
            "state": state,
            "access_type": "offline",  # Request refresh token
            "prompt": "consent",  # Force consent screen to get refresh token
        }

        authorization_url = f"{self.authorize_endpoint}?{urlencode(params)}"

        logger.info(f"Initiated Google OAuth authentication flow (redirect_to: {redirect_to})")

        return {
            "authorization_url": authorization_url,
            "state": state
        }

    async def exchange_code_for_tokens(self, code: str) -> Dict[str, Any]:
        """
        Exchange authorization code for tokens.

        Args:
            code: Authorization code from OAuth callback

        Returns:
            Dict with tokens:
            {
                "access_token": str,
                "refresh_token": str (optional),
                "expires_in": int,
                "token_type": str,
                "scope": str,
                "id_token": str (optional)
            }

        Raises:
            GoogleOAuthTokenError: If token exchange fails
        """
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
                    logger.error(f"Google token exchange failed: {error_msg}")
                    raise GoogleOAuthTokenError(f"Token exchange failed: {error_msg}")

                token_response = response.json()

                logger.info("Successfully exchanged Google authorization code for tokens")

                return {
                    "access_token": token_response["access_token"],
                    "refresh_token": token_response.get("refresh_token"),
                    "expires_in": token_response.get("expires_in", 3600),
                    "token_type": token_response.get("token_type", "Bearer"),
                    "scope": token_response.get("scope", ""),
                    "id_token": token_response.get("id_token"),  # Optional ID token
                }

        except httpx.HTTPError as e:
            logger.error(f"HTTP error during Google token exchange: {e}")
            raise GoogleOAuthTokenError(f"Token exchange failed: {e}")
        except Exception as e:
            logger.error(f"Unexpected error during Google token exchange: {e}")
            raise GoogleOAuthTokenError(f"Token exchange failed: {e}")

    async def get_user_info(self, access_token: str) -> Dict[str, Any]:
        """
        Get user information from Google using access token.

        Args:
            access_token: Google OAuth access token

        Returns:
            Dict with user information (email, name, picture, etc.)

        Raises:
            GoogleOAuthTokenError: If API call fails
        """
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.get(
                    self.userinfo_endpoint,
                    headers={"Authorization": f"Bearer {access_token}"}
                )

                if response.status_code != 200:
                    error_msg = response.text
                    logger.error(f"Failed to get Google user info: {error_msg}")
                    raise GoogleOAuthTokenError(f"Failed to get user info: {error_msg}")

                user_info = response.json()
                logger.info(f"Retrieved Google user info for: {user_info.get('email')}")

                return user_info

        except httpx.HTTPError as e:
            logger.error(f"HTTP error getting Google user info: {e}")
            raise GoogleOAuthTokenError(f"Failed to get user info: {e}")
        except Exception as e:
            logger.error(f"Unexpected error getting Google user info: {e}")
            raise GoogleOAuthTokenError(f"Failed to get user info: {e}")

