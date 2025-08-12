"""
Analytics Router - Stub for handling analytics requests

This is a placeholder router to handle analytics calls that may be
coming from frontend applications or monitoring services.
"""

from fastapi import APIRouter, Request
from typing import Dict, Any
import logging

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Analytics"])


@router.post("/analytics")
async def analytics_endpoint(request: Request) -> Dict[str, Any]:
    """
    Stub endpoint for analytics calls.
    
    This endpoint receives analytics data but currently does nothing with it.
    Can be expanded to store analytics data or forward to analytics services.
    """
    # Log that we received an analytics call
    logger.info(f"Analytics call received from {request.client.host if request.client else 'Unknown'}")
    
    # You can access the request body if needed:
    # body = await request.json()
    # logger.info(f"Analytics data: {body}")
    
    return {
        "status": "ok",
        "message": "Analytics data received"
    }


@router.get("/analytics")
async def analytics_get_endpoint() -> Dict[str, Any]:
    """
    GET endpoint for analytics (some services use GET instead of POST).
    """
    return {
        "status": "ok",
        "message": "Analytics service is running"
    }