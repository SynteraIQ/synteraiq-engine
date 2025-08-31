"""
Simple health check endpoints.

Basic health monitoring for the API Gateway.
"""

from datetime import datetime
from typing import Dict, Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text

from core_platform.db.async_session import get_async_session

router = APIRouter(prefix="/health", tags=["health"])

# Track service start time
SERVICE_START_TIME = datetime.now()


@router.get("")
async def health_check() -> Dict[str, Any]:
    """
    Basic health check endpoint.
    
    Returns simple status indicating the service is running.
    """
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "uptime_seconds": int((datetime.now() - SERVICE_START_TIME).total_seconds())
    }


@router.get("/ready")
async def readiness_check(
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Readiness check with database connectivity.
    
    Returns healthy status if database is accessible.
    """
    try:
        # Simple database connectivity check
        await session.execute(text("SELECT 1"))
        
        return {
            "status": "ready",
            "timestamp": datetime.now().isoformat(),
            "database": "connected",
            "uptime_seconds": int((datetime.now() - SERVICE_START_TIME).total_seconds())
        }
        
    except Exception as e:
        return {
            "status": "not_ready", 
            "timestamp": datetime.now().isoformat(),
            "database": "disconnected",
            "error": str(e),
            "uptime_seconds": int((datetime.now() - SERVICE_START_TIME).total_seconds())
        }


@router.get("/live")
async def liveness_check() -> Dict[str, Any]:
    """
    Liveness check endpoint.
    
    Always returns healthy unless the application is completely down.
    """
    return {
        "status": "alive",
        "timestamp": datetime.now().isoformat()
    }