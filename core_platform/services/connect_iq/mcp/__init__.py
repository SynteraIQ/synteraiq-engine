"""
Microsoft Cloud Platform (MCP) Wrapper

Microsoft 365 integration layer for Connect IQ:
- OAuth 2.0 authentication (delegated + application)
- Microsoft Graph API client
- Outlook, OneDrive, Teams, Calendar services
- Scope management and validation
"""

from .oauth_handler import (
    MicrosoftOAuthHandler,
    OAuthError,
    OAuthStateError,
    OAuthTokenError
)
from .scopes import (
    MICROSOFT_SCOPE_PROFILES,
    get_scopes_for_service,
    validate_scopes_for_operation,
)
from .graph_client import (
    GraphClient,
    GraphAPIError,
    GraphAPIUnauthorizedError,
    GraphAPIForbiddenError,
    GraphAPINotFoundError,
    GraphAPIRateLimitError,
    GraphAPIServerError
)
from .mcp_wrapper import MCPWrapper, MCPWrapperError

__all__ = [
    "MicrosoftOAuthHandler",
    "OAuthError",
    "OAuthStateError",
    "OAuthTokenError",
    "MICROSOFT_SCOPE_PROFILES",
    "get_scopes_for_service",
    "validate_scopes_for_operation",
    "GraphClient",
    "GraphAPIError",
    "GraphAPIUnauthorizedError",
    "GraphAPIForbiddenError",
    "GraphAPINotFoundError",
    "GraphAPIRateLimitError",
    "GraphAPIServerError",
    "MCPWrapper",
    "MCPWrapperError",
]

