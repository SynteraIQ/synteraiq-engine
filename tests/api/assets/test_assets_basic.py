"""
Minimal tests for Asset lookup API (BREQ-5 basic): exact match and not found.
"""

import pytest
import httpx


BASE = "/api/v1"


@pytest.mark.asyncio
async def test_get_asset_exact_match(async_client: httpx.AsyncClient):
    resp = await async_client.get(f"{BASE}/assets/A12")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["asset_id"] == "A12"
    assert data["type"] == "breaker"
    # Coordinates may be present
    assert "latitude" in data
    assert "longitude" in data


@pytest.mark.asyncio
async def test_get_asset_not_found(async_client: httpx.AsyncClient):
    resp = await async_client.get(f"{BASE}/assets/UNKNOWN-123")
    assert resp.status_code == 404
    detail = resp.json().get("detail")
    assert isinstance(detail, dict)
    assert detail.get("message") == "Asset not found"

