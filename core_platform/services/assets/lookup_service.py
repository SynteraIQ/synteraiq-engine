"""
Asset lookup service (BREQ-5 basic): exact match by asset_id.
"""

from __future__ import annotations

from typing import Optional

from .models import AssetRecord
from .registry_loader import AssetRegistry


class AssetLookupService:
    """Thin service over the in-memory registry for fast exact lookups."""

    def __init__(self):
        self._registry = AssetRegistry()

    def get_by_id(self, asset_id: str) -> Optional[AssetRecord]:
        return self._registry.get_asset_by_id(asset_id)


