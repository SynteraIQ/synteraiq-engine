"""
Settings Router

Handles application settings and configuration endpoints.

Note: Fiscal year endpoint removed - fiscal year logic has been deprecated.
"""

from fastapi import APIRouter

router = APIRouter(
    prefix="/settings",
    tags=["Settings"],
    responses={404: {"description": "Not found"}},
)

# Fiscal year endpoint removed - functionality deprecated