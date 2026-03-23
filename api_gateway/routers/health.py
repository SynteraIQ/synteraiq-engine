"""
Simple health check endpoints.

Basic health monitoring for the API Gateway.
"""

import os
from datetime import datetime

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text

from core_platform.config import settings
from core_platform.db.async_session import get_async_session
from api_gateway.contracts.v1.health import (
    HealthResponse,
    ReadinessResponse,
    LivenessResponse
)

router = APIRouter(prefix="/health", tags=["Health"])

# Track service start time
SERVICE_START_TIME = datetime.now()


@router.get("", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """
    Basic health check endpoint.
    
    Returns simple status indicating the service is running.
    """
    return HealthResponse(
        status="healthy",
        timestamp=datetime.now().isoformat(),
        uptime_seconds=int((datetime.now() - SERVICE_START_TIME).total_seconds())
    )


@router.get("/ready", response_model=ReadinessResponse)
async def readiness_check(
    session: AsyncSession = Depends(get_async_session)
) -> ReadinessResponse:
    """
    Readiness check with database connectivity.
    
    Returns healthy status if database is accessible.
    """
    try:
        # Simple database connectivity check
        await session.execute(text("SELECT 1"))

        _mail_disable = os.getenv("MAIL_API_DISABLE", "").lower() in ("1", "true", "yes")
        if _mail_disable:
            mail_api = "disabled"
        elif (settings.MAIL_API_URL or "").strip():
            mail_api = "configured"
        else:
            mail_api = "not_configured"

        return ReadinessResponse(
            status="ready",
            timestamp=datetime.now().isoformat(),
            database="connected",
            uptime_seconds=int((datetime.now() - SERVICE_START_TIME).total_seconds()),
            mail_api=mail_api,
        )

    except Exception as e:
        return ReadinessResponse(
            status="not_ready",
            timestamp=datetime.now().isoformat(),
            database="disconnected",
            error=str(e),
            uptime_seconds=int((datetime.now() - SERVICE_START_TIME).total_seconds())
        )


@router.get("/live", response_model=LivenessResponse)
async def liveness_check() -> LivenessResponse:
    """
    Liveness check endpoint.
    
    Always returns healthy unless the application is completely down.
    """
    return LivenessResponse(
        status="alive",
        timestamp=datetime.now().isoformat()
    )