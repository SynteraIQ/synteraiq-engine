"""
Microsoft Cloud Platform (MCP) Wrapper

Microsoft 365 integration layer for Connect IQ:
- OAuth 2.0 authentication (delegated + application)
- Microsoft Graph API client
- Outlook, OneDrive, Teams, Calendar services
- Scope management and validation
"""

from .oauth_handler import MicrosoftOAuthHandler
from .scopes import (
    MICROSOFT_SCOPE_PROFILES,
    get_scopes_for_service,
    validate_scopes_for_operation,
)

__all__ = [
    "MicrosoftOAuthHandler",
    "MICROSOFT_SCOPE_PROFILES",
    "get_scopes_for_service",
    "validate_scopes_for_operation",
]

