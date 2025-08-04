import os
from typing import Any, Dict, List

# Google OAuth Configuration
GOOGLE_OAUTH_CONFIG = {
    "client_id": os.getenv("GOOGLE_CLIENT_ID", ""),
    "client_secret": os.getenv("GOOGLE_CLIENT_SECRET", ""),
    "authorization_endpoint": "https://accounts.google.com/o/oauth2/v2/auth",
    "token_endpoint": "https://oauth2.googleapis.com/token",
    "userinfo_endpoint": "https://www.googleapis.com/oauth2/v2/userinfo",
    "scope": "openid email profile",
}

# Microsoft OAuth Configuration
MICROSOFT_OAUTH_CONFIG = {
    "client_id": os.getenv("MICROSOFT_CLIENT_ID", ""),
    "client_secret": os.getenv("MICROSOFT_CLIENT_SECRET", ""),
    "tenant_id": os.getenv("MICROSOFT_TENANT_ID", "common"),
    "authorization_endpoint": "https://login.microsoftonline.com/common/oauth2/v2.0/authorize",
    "token_endpoint": "https://login.microsoftonline.com/common/oauth2/v2.0/token",
    "userinfo_endpoint": "https://graph.microsoft.com/v1.0/me",
    "scope": "openid email profile",
}

# OAuth callback URLs
OAUTH_CALLBACK_URLS = {
    "development": os.getenv(
        "OAUTH_CALLBACK_URL", "http://localhost:3001/auth/callback"
    ),
    "production": os.getenv(
        "OAUTH_CALLBACK_URL", "https://your-domain.com/auth/callback"
    ),
}

# OAuth state configuration
OAUTH_STATE_CONFIG = {"state_length": 32, "state_expiry": 600}  # 10 minutes


def get_oauth_config(provider: str, environment: str = "development") -> Dict[str, Any]:
    """Get OAuth configuration for the specified provider and environment."""
    if provider == "google":
        config = GOOGLE_OAUTH_CONFIG.copy()
    elif provider == "microsoft":
        config = MICROSOFT_OAUTH_CONFIG.copy()
    else:
        raise ValueError(f"Unsupported OAuth provider: {provider}")

    config["redirect_uri"] = f"{OAUTH_CALLBACK_URLS[environment]}/{provider}"
    return config


def validate_oauth_config(provider: str) -> List[str]:
    """Validate OAuth configuration and return any missing required values."""
    missing = []
    config = get_oauth_config(provider)

    required_fields = ["client_id", "client_secret"]
    for field in required_fields:
        if not config.get(field):
            missing.append(f"{provider.upper()}_{field.upper()}")

    return missing
