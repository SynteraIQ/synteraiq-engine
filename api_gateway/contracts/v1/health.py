"""
Health Check MVP contracts - Phase 1 only.
Simple health monitoring.
"""

from __future__ import annotations
from typing import Optional, List
from datetime import datetime
from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Basic health check response."""
    status: str = Field(..., description="Service health status")
    timestamp: str = Field(..., description="Current timestamp in ISO format")
    uptime_seconds: int = Field(..., description="Service uptime in seconds")


class ReadinessResponse(BaseModel):
    """Readiness check response with database status."""
    status: str = Field(..., description="Readiness status (ready/not_ready)")
    timestamp: str = Field(..., description="Current timestamp in ISO format")
    database: str = Field(..., description="Database connection status")
    uptime_seconds: int = Field(..., description="Service uptime in seconds")
    error: Optional[str] = Field(None, description="Error message if not ready")
    mail_api: Optional[str] = Field(
        None,
        description="configured | not_configured | disabled (MAIL_API_DISABLE)",
    )


class LivenessResponse(BaseModel):
    """Liveness probe response."""
    status: str = Field(..., description="Liveness status (alive)")
    timestamp: str = Field(..., description="Current timestamp in ISO format")


class ComponentStatus(BaseModel):
    """Individual component status."""
    name: str
    healthy: bool
    response_time_ms: Optional[int] = None
    message: Optional[str] = None