"""
Health Check MVP contracts - Phase 1 only.
Simple health monitoring.
"""

from __future__ import annotations
from typing import Any, Dict, List
from datetime import datetime
from pydantic import BaseModel, Field

from .base import BaseResponse


class HealthCheckResponse(BaseResponse):
    """Simple health check response."""
    status: str = Field(..., description="healthy, degraded, or unhealthy")
    version: str
    environment: str = "development"
    uptime_seconds: int
    
    # Component status
    database: bool
    cache: bool = True  # Optional, default to true if not using cache
    
    # Basic metrics
    active_users: int = 0
    total_requests_today: int = 0


class ComponentStatus(BaseModel):
    """Individual component status."""
    name: str
    healthy: bool
    response_time_ms: Optional[int] = None
    message: Optional[str] = None


class DetailedHealthResponse(BaseResponse):
    """Detailed health check (admin only)."""
    status: str
    version: str
    environment: str
    uptime_seconds: int
    
    # Components
    components: List[ComponentStatus]
    
    # System info
    cpu_usage_percent: Optional[float] = None
    memory_usage_percent: Optional[float] = None
    disk_usage_percent: Optional[float] = None