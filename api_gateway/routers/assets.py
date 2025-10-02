"""
Assets Router (BREQ-5 basic): exact match lookup by asset_id.
"""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, HTTPException, status, Query

from core_platform.services.assets.lookup_service import AssetLookupService
from api_gateway.contracts.v1.assets import AssetResponse


router = APIRouter(prefix="/assets", tags=["Assets"])


def _to_response(record: Any) -> Dict[str, Any]:
    return AssetResponse(
        asset_id=record.asset_id,
        model=record.model,
        type=record.type,
        zone=record.zone,
        sub_zone=record.sub_zone,
        latitude=record.latitude,
        longitude=record.longitude,
        sop_refs=list(record.sop_refs or []),
    ).model_dump()


@router.get("/{asset_id}", summary="Get asset by ID")
async def get_asset(asset_id: str) -> Dict[str, Any]:
    service = AssetLookupService()
    rec = service.get_by_id(asset_id)
    if not rec:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "success": False,
                "message": "Asset not found",
                "suggestion": "Try manual search or verify the scanned ID",
            },
        )
    return _to_response(rec)


@router.get("/search", summary="Search assets (stub)")
async def search_assets(q: str = Query(..., min_length=1, description="Asset query for OCR/manual input")) -> Dict[str, Any]:
    # Stub for tomorrow's fuzzy search implementation
    return {
        "success": False,
        "message": "Search not implemented yet. Use exact asset ID today.",
        "candidates": [],
    }