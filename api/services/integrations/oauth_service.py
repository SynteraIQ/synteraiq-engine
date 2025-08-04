import secrets
import string
import httpx
import logging
from typing import Dict, Any, Optional
from urllib.parse import urlencode, parse_qs, urlparse

from config.oauth import (
    get_oauth_config,
    validate_oauth_config,
    OAUTH_STATE_CONFIG
)

logger = logging.getLogger(__name__)

class OAuthService:
    def __init__(self):
        self.config = {}
        logger.info("OAuth service initialized")

    def generate_state(self) -> str:
        """Generate a random state for OAuth flow."""
        alphabet = string.ascii_letters + string.digits
        return ''.join(secrets.choice(alphabet) for _ in range(OAUTH_STATE_CONFIG["state_length"]))

    def get_google_auth_url(self, state: str, email: str = None) -> str:
        """Generate Google OAuth authorization URL."""
        config = get_oauth_config("google")
        
        params = {
            "client_id": config["client_id"],
            "redirect_uri": config["redirect_uri"],
            "response_type": "code",
            "scope": config["scope"],
            "state": state,
            "access_type": "offline",
            "prompt": "consent"
        }
        
        # Add email hint if provided
        if email:
            params["login_hint"] = email
        
        return f"{config['authorization_endpoint']}?{urlencode(params)}"

    def get_microsoft_auth_url(self, state: str, email: str = None) -> str:
        """Generate Microsoft OAuth authorization URL."""
        config = get_oauth_config("microsoft")
        
        params = {
            "client_id": config["client_id"],
            "redirect_uri": config["redirect_uri"],
            "response_type": "code",
            "scope": config["scope"],
            "state": state,
            "response_mode": "query"
        }
        
        # Add email hint if provided
        if email:
            params["login_hint"] = email
        
        return f"{config['authorization_endpoint']}?{urlencode(params)}"

    async def exchange_code_for_token(self, provider: str, code: str) -> Dict[str, Any]:
        """Exchange authorization code for access token."""
        config = get_oauth_config(provider)
        
        token_data = {
            "client_id": config["client_id"],
            "client_secret": config["client_secret"],
            "code": code,
            "grant_type": "authorization_code",
            "redirect_uri": config["redirect_uri"]
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                config["token_endpoint"],
                data=token_data,
                headers={"Content-Type": "application/x-www-form-urlencoded"}
            )
            response.raise_for_status()
            return response.json()

    async def get_google_user_info(self, access_token: str) -> Dict[str, Any]:
        """Get user information from Google."""
        config = get_oauth_config("google")
        
        async with httpx.AsyncClient() as client:
            response = await client.get(
                config["userinfo_endpoint"],
                headers={"Authorization": f"Bearer {access_token}"}
            )
            response.raise_for_status()
            return response.json()

    async def get_microsoft_user_info(self, access_token: str) -> Dict[str, Any]:
        """Get user information from Microsoft."""
        config = get_oauth_config("microsoft")
        
        async with httpx.AsyncClient() as client:
            response = await client.get(
                config["userinfo_endpoint"],
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/json"
                }
            )
            response.raise_for_status()
            return response.json()

    async def refresh_access_token(self, provider: str, refresh_token: str) -> Dict[str, Any]:
        """Refresh access token using refresh token."""
        config = get_oauth_config(provider)
        
        token_data = {
            "client_id": config["client_id"],
            "client_secret": config["client_secret"],
            "refresh_token": refresh_token,
            "grant_type": "refresh_token"
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                config["token_endpoint"],
                data=token_data,
                headers={"Content-Type": "application/x-www-form-urlencoded"}
            )
            response.raise_for_status()
            return response.json()

    def validate_state(self, received_state: str, stored_state: str) -> bool:
        """Validate OAuth state to prevent CSRF attacks."""
        return received_state == stored_state

# Global OAuth service instance
oauth_service = OAuthService() 