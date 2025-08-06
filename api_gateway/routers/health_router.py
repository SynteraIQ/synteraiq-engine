"""
Health Check Router for API Gateway

Provides health and status endpoints.
"""

import logging
from datetime import datetime, timezone
from typing import Dict, Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text

from core_platform.db.async_session import get_async_session
from core_platform.config import settings

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Health"])


@router.get("/health")
async def health_check() -> Dict[str, Any]:
    """
    Basic health check endpoint.
    
    Returns:
        Health status of the API Gateway
    """
    return {
        "status": "healthy",
        "service": "api-gateway",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "version": "1.0.0"
    }


@router.get("/health/detailed")
async def detailed_health_check(
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Detailed health check with database connectivity.
    
    Returns:
        Detailed health status including database connectivity
    """
    health_status = {
        "status": "healthy",
        "service": "api-gateway",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "version": "1.0.0",
        "components": {
            "api": "healthy",
            "database": "unknown"
        }
    }
    
    # Check database connectivity
    try:
        result = await session.execute(text("SELECT 1"))
        if result.scalar() == 1:
            health_status["components"]["database"] = "healthy"
        else:
            health_status["components"]["database"] = "unhealthy"
            health_status["status"] = "degraded"
    except Exception as e:
        logger.error(f"Database health check failed: {str(e)}")
        health_status["components"]["database"] = "unhealthy"
        health_status["status"] = "degraded"
        health_status["error"] = str(e)
    
    return health_status


@router.get("/ready")
async def readiness_check(
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Readiness check for Kubernetes/orchestration.
    
    Returns:
        Readiness status
    """
    try:
        # Check database is accessible
        result = await session.execute(text("SELECT 1"))
        if result.scalar() == 1:
            return {
                "ready": True,
                "timestamp": datetime.now(timezone.utc).isoformat()
            }
    except Exception as e:
        logger.error(f"Readiness check failed: {str(e)}")
        return {
            "ready": False,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "error": str(e)
        }
    
    return {
        "ready": False,
        "timestamp": datetime.now(timezone.utc).isoformat()
    }


@router.get("/live")
async def liveness_check() -> Dict[str, Any]:
    """
    Liveness check for Kubernetes/orchestration.
    
    Simple check to verify the service is alive.
    
    Returns:
        Liveness status
    """
    return {
        "alive": True,
        "timestamp": datetime.now(timezone.utc).isoformat()
    }


@router.get("/info")
async def service_info() -> Dict[str, Any]:
    """
    Get service information.
    
    Returns:
        Service metadata and configuration info
    """
    return {
        "service": "SynteraIQ API Gateway",
        "version": "1.0.0",
        "environment": settings.ENVIRONMENT,
        "api_version": settings.API_V1_STR,
        "docs_url": "/docs",
        "redoc_url": "/redoc",
        "openapi_url": "/openapi.json",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "features": {
            "authentication": True,
            "oauth": True,
            "2fa": True,
            "rate_limiting": settings.ENVIRONMENT == "production",
            "cors_enabled": True
        }
    }