"""
Simple health check endpoints.

Basic health monitoring for the API Gateway.
"""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
from pydantic import BaseModel

from core_platform.db.async_session import get_async_session

router = APIRouter(prefix="/health", tags=["health"])

# Track service start time
SERVICE_START_TIME = datetime.now()


# Response models for proper Swagger documentation
class HealthResponse(BaseModel):
    """Health check response model."""
    status: str
    timestamp: str
    uptime_seconds: int


class ReadinessResponse(BaseModel):
    """Readiness check response model."""
    status: str
    timestamp: str
    database: str
    uptime_seconds: int
    error: Optional[str] = None


class LivenessResponse(BaseModel):
    """Liveness check response model."""
    status: str
    timestamp: str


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
        
        return ReadinessResponse(
            status="ready",
            timestamp=datetime.now().isoformat(),
            database="connected",
            uptime_seconds=int((datetime.now() - SERVICE_START_TIME).total_seconds())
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