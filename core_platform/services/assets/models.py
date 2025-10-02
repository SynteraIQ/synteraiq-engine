"""
Pydantic models for asset bundle parsing (BREQ-5).
"""

from __future__ import annotations

from typing import Optional, List
from pydantic import BaseModel, Field


class AssetRecord(BaseModel):
    """One asset entry from the cached bundle."""

    asset_id: str = Field(..., description="Unique asset identifier")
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
        "extra": "ignore",
    }


