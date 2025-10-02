"""
Local Asset Registry Loader (BREQ-5 basic).

Reads a cached JSON bundle of assets from `core_platform/configuration/assets.bundle.json`
into memory and exposes fast lookup by `asset_id`.

No external network access; suitable for offline usage.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Dict, Optional

from core_platform.services.base_service import BaseService
from .models import AssetRecord


class AssetRegistry(BaseService):
    """In-memory registry of assets loaded from a local bundle."""

    _instance: Optional["AssetRegistry"] = None
    _initialized: bool = False

    def __new__(cls, *args, **kwargs):
        if not cls._instance:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if not self.__class__._initialized:
            super().__init__(session=None)
            self._assets: Dict[str, AssetRecord] = {}
            self._load_bundle()
            self.__class__._initialized = True

    def get_service_name(self) -> str:
        return "AssetRegistry"

    def _bundle_path(self) -> Path:
        # Place bundle at core_platform/configuration/assets.bundle.json
        return Path(__file__).parent.parent.parent / "configuration" / "assets.bundle.json"

    def _load_bundle(self) -> None:
        path = self._bundle_path()
        if not path.exists():
            # Empty registry if bundle missing; endpoint will handle not found
            self._assets = {}
            return

        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)

        items = data if isinstance(data, list) else data.get("assets", [])
        self._assets = {}
        for raw in items:
            try:
                record = AssetRecord.model_validate(raw)
                self._assets[record.asset_id] = record
            except Exception:
                # Skip invalid entries to keep loader resilient
                continue

    def get_asset_by_id(self, asset_id: str) -> Optional[AssetRecord]:
        if not asset_id:
            return None
        return self._assets.get(asset_id)


