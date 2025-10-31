"""
OAuth Contracts

Request/Response models for OAuth flows.
"""

from typing import Optional, Dict, Any
from uuid import UUID

from pydantic import BaseModel, Field


class OAuthURLResponse(BaseModel):
    """Response model for OAuth URL generation"""
    
    authorization_url: str = Field(
        ...,
        description="OAuth authorization URL to redirect user to"
    )
    state: str = Field(
        ...,
        description="State parameter for CSRF protection"
    )
    provider_id: UUID
    provider_name: str


class OAuthState(BaseModel):
    """OAuth state parameter data"""
    
    user_id: UUID
    provider_id: UUID
    nonce: str
    timestamp: str
    data: Optional[Dict[str, Any]] = None


class OAuthCallbackResponse(BaseModel):
    """Response model for OAuth callback"""
    
    success: bool
    integration_id: UUID
    provider_name: str
    scopes: list[str]
    message: str = Field(
        default="Integration connected successfully",
        description="Status message"
    )

