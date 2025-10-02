"""
V1 contracts for Asset lookup (BREQ-5 basic scope).
"""

from __future__ import annotations

from typing import Optional, List
from pydantic import BaseModel, Field


class AssetResponse(BaseModel):
    """Structured asset metadata for UI card display."""

    asset_id: str = Field(..., description="Unique asset identifier decoded from scan or entered manually")
    model: Optional[str] = Field(None, description="Asset model or variant")
    type: str = Field(..., description="Asset type, e.g., breaker, pump")

    zone: Optional[str] = Field(None, description="Primary zone designation")
    sub_zone: Optional[str] = Field(None, description="Sub-zone designation")

    latitude: Optional[float] = Field(None, description="Latitude in WGS84")
    longitude: Optional[float] = Field(None, description="Longitude in WGS84")

    sop_refs: List[str] = Field(default_factory=list, description="References to relevant SOPs")

    model_config = {
        "str_strip_whitespace": True,
        "use_enum_values": True,
        "extra": "forbid",
    }


class AssetNotFoundResponse(BaseModel):
    """Error payload when an asset cannot be located."""

    success: bool = Field(default=False, description="Indicates unsuccessful lookup")
    message: str = Field(default="Asset not found", description="Human-readable error message")
    suggestion: str = Field(
        default="Try manual search or verify the scanned ID",
        description="Next steps to resolve lookup failures",
    )