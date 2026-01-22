"""
Integration Management Contracts

Request/Response models for integration management endpoints.
"""

from typing import Optional, List, Dict, Any
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class IntegrationProviderResponse(BaseModel):
    """Response model for integration provider"""
    
    id: UUID
    name: str
    display_name: str
    provider_type: str
    status: str
    capabilities: List[str]
    
    class Config:
        from_attributes = True


class UserIntegrationResponse(BaseModel):
    """Response model for user integration (list view)"""
    
    id: UUID
    provider_id: UUID
    provider_name: str
    provider_display_name: str
    status: str
    consent_granted_at: Optional[datetime] = None
    last_sync_at: Optional[datetime] = None
    
    class Config:
        from_attributes = True


class UserIntegrationDetailResponse(BaseModel):
    """Response model for user integration (detail view)"""
    
    id: UUID
    provider_id: UUID
    provider_name: str
    provider_display_name: str
    status: str
    scopes: List[str]
    consent_granted_at: Optional[datetime] = None
    last_sync_at: Optional[datetime] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class ConnectIntegrationRequest(BaseModel):
    """Request model for connecting an integration"""
    
    scopes: List[str] = Field(
        ...,
        description="List of OAuth scopes to request",
        example=["Mail.Read", "Mail.Send", "offline_access"]
    )
    redirect_url: Optional[str] = Field(
        None,
        description="Optional custom redirect URL after OAuth completion"
    )


class IntegrationHealthResponse(BaseModel):
    """Response model for integration health check"""
    
    integration_id: UUID
    healthy: bool
    status: str
    has_access_token: bool
    has_refresh_token: bool
    last_sync: Optional[datetime] = None
    issues: List[str] = Field(default_factory=list)

