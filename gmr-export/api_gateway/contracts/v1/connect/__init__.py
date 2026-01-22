"""
Connect IQ API Contracts

Request/Response models for Connect IQ endpoints.
"""

from .integration_contracts import (
    IntegrationProviderResponse,
    UserIntegrationResponse,
    UserIntegrationDetailResponse,
    ConnectIntegrationRequest,
    IntegrationHealthResponse
)
from .oauth_contracts import (
    OAuthURLResponse,
    OAuthCallbackResponse,
    OAuthState
)
from .microsoft_contracts import (
    EmailAddress,
    EmailRecipient,
    EmailMessageSummary,
    SendEmailRequest,
    ListMessagesRequest,
    FileItem,
    TeamsMessage,
    SendTeamsMessageRequest,
    CalendarEvent,
    CreateEventRequest
)

__all__ = [
    "IntegrationProviderResponse",
    "UserIntegrationResponse",
    "UserIntegrationDetailResponse",
    "ConnectIntegrationRequest",
    "IntegrationHealthResponse",
    "OAuthURLResponse",
    "OAuthCallbackResponse",
    "OAuthState",
    "EmailAddress",
    "EmailRecipient",
    "EmailMessageSummary",
    "SendEmailRequest",
    "ListMessagesRequest",
    "FileItem",
    "TeamsMessage",
    "SendTeamsMessageRequest",
    "CalendarEvent",
    "CreateEventRequest",
]

