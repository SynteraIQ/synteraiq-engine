"""
Asset entity definition for BREQ-5.

Captures minimal metadata required for lookup and display:
- asset_id / model
- type
- zone / sub_zone
- latitude / longitude
- sop_refs (list of SOP link identifiers or URLs)
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import Column, String, Index, Float, text
from sqlalchemy.dialects.postgresql import JSONB

from ..base import BaseEntity
from ..mixins import SoftDeleteMixin, AuditMixin


class Asset(BaseEntity, SoftDeleteMixin, AuditMixin):
    """Physical asset with location and classification metadata."""

    __tablename__ = "assets"

    # Identity
    asset_id = Column(String(100), nullable=False, index=True, unique=True)
    model = Column(String(100), nullable=True)

    # Classification
    type = Column(String(50), nullable=False, index=True)

    # Zoning
    zone = Column(String(100), nullable=True, index=True)
    sub_zone = Column(String(100), nullable=True, index=True)

    # Location (optional)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)

    # SOP references (opaque identifiers or URLs)
    sop_refs = Column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))

    __table_args__ = (
        Index("ix_assets_type_zone", "type", "zone"),
        Index("ix_assets_zone_sub_zone", "zone", "sub_zone"),
        {"comment": "Registered field assets with coordinates and SOP references"},
    )

    def __repr__(self) -> Any:  # pragma: no cover - debug helper
        return (
            f"<Asset id={self.id} asset_id={self.asset_id} type={self.type} "
            f"zone={self.zone} sub_zone={self.sub_zone}>"
        )
