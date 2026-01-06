"""
Contracts for workspace-scoped apps (ChatGPT-style)
"""

from typing import Optional, List, Dict, Any
from uuid import UUID
from pydantic import BaseModel, Field


class WorkspaceAppItem(BaseModel):
    """Workspace app item"""
    id: str
    app_slug: str
    status: str  # enabled, disabled, error
    config: Dict[str, Any] = Field(default_factory=dict)


class ListWorkspaceAppsResponse(BaseModel):
    """Response for listing workspace apps"""
    apps: List[WorkspaceAppItem]
    available_apps: List[str] = Field(default_factory=lambda: ["highlevel"])  # List of available app slugs


class EnableAppRequest(BaseModel):
    """Request to enable an app"""
    api_token: Optional[str] = None  # Optional: for manual token mode (HighLevel)


class EnableAppResponse(BaseModel):
    """Response for enabling an app"""
    app: WorkspaceAppItem
    message: str


class DisableAppResponse(BaseModel):
    """Response for disabling an app"""
    message: str


class HighLevelStatusResponse(BaseModel):
    """HighLevel app status"""
    enabled: bool
    status: str  # enabled, disabled, error
    location_id: Optional[str] = None
    api_base: Optional[str] = None
    mode: Optional[str] = None  # agency_provisioned, manual_token


class HighLevelDeeplinkItem(BaseModel):
    """HighLevel deeplink item"""
    name: str
    url: str
    description: Optional[str] = None


class HighLevelDeeplinksResponse(BaseModel):
    """HighLevel deeplinks"""
    deeplinks: List[HighLevelDeeplinkItem]

