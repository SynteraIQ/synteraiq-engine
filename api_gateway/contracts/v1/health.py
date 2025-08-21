"""Health check and monitoring contracts for API v1"""

from __future__ import annotations
from typing import Dict, Any, List, Optional
from datetime import datetime
from enum import Enum
from pydantic import BaseModel, Field, ConfigDict

from .base import BaseResponse


# ---------- Enums ----------

class HealthStatus(str, Enum):
    """Health status enumeration"""
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"
    UNKNOWN = "unknown"


class ComponentStatus(str, Enum):
    """Component status enumeration"""
    UP = "up"
    DOWN = "down"
    DEGRADED = "degraded"
    UNKNOWN = "unknown"


# ---------- Response Models ----------

class ComponentHealth(BaseModel):
    """Individual component health status"""
    name: str = Field(..., description="Component name")
    status: ComponentStatus = Field(..., description="Component status")
    latency_ms: Optional[float] = Field(None, description="Response time in milliseconds")
    message: Optional[str] = Field(None, description="Status message")
    last_check: Optional[datetime] = Field(None, description="Last health check timestamp")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional metadata")


class HealthCheckResponse(BaseResponse):
    """Basic health check response"""
    status: HealthStatus = Field(..., description="Overall health status")
    service: str = Field(..., description="Service name")
    version: str = Field(..., description="Service version")
    uptime_seconds: int = Field(..., description="Service uptime in seconds")
    environment: Optional[str] = Field(None, description="Environment (dev/staging/prod)")


class LivenessResponse(BaseModel):
    """Kubernetes liveness probe response"""
    alive: bool = Field(..., description="Service is alive")
    timestamp: datetime = Field(default_factory=datetime.now, description="Check timestamp")


class ReadinessResponse(BaseModel):
    """Kubernetes readiness probe response"""
    ready: bool = Field(..., description="Service is ready to handle requests")
    components: Dict[str, ComponentHealth] = Field(
        default_factory=dict,
        description="Component status details"
    )
    timestamp: datetime = Field(default_factory=datetime.now, description="Check timestamp")


class CacheStats(BaseModel):
    """Cache statistics"""
    entries: int = Field(0, description="Number of cache entries")
    hit_rate: float = Field(0.0, description="Cache hit rate percentage")
    hits: int = Field(0, description="Total cache hits")
    misses: int = Field(0, description="Total cache misses")
    ttl_seconds: int = Field(0, description="Default TTL in seconds")
    size_bytes: Optional[int] = Field(None, description="Cache size in bytes")


class QueryMetrics(BaseModel):
    """Database query metrics"""
    total_queries: int = Field(0, description="Total queries executed")
    avg_query_time_ms: float = Field(0.0, description="Average query time")
    slow_queries_count: int = Field(0, description="Number of slow queries")
    slow_query_threshold_ms: float = Field(100.0, description="Slow query threshold")
    recent_slow_queries: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Recent slow query details"
    )


class RepositoryHealth(BaseModel):
    """Repository health metrics"""
    repository: str = Field(..., description="Repository name")
    total_records: int = Field(0, description="Total records")
    active_records: int = Field(0, description="Active records")
    cache: Optional[CacheStats] = Field(None, description="Cache statistics")
    performance: Optional[QueryMetrics] = Field(None, description="Query metrics")


class ErrorMetrics(BaseModel):
    """Error tracking metrics"""
    total_errors: int = Field(0, description="Total errors")
    error_rate: float = Field(0.0, description="Error rate percentage")
    recent_errors: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Recent error details"
    )
    error_types: Dict[str, int] = Field(
        default_factory=dict,
        description="Error count by type"
    )


class MetricsResponse(BaseResponse):
    """Comprehensive metrics response"""
    status: HealthStatus = Field(..., description="Overall health status")
    uptime_seconds: int = Field(..., description="Service uptime")
    
    # Performance metrics
    performance: QueryMetrics = Field(..., description="Query performance metrics")
    
    # Repository metrics
    repositories: Dict[str, RepositoryHealth] = Field(
        default_factory=dict,
        description="Repository health by name"
    )
    
    # Cache metrics
    cache: Dict[str, CacheStats] = Field(
        default_factory=dict,
        description="Cache statistics by repository"
    )
    
    # Error metrics
    errors: ErrorMetrics = Field(..., description="Error tracking metrics")
    
    # System metrics
    system: Dict[str, Any] = Field(
        default_factory=dict,
        description="System metrics (memory, CPU, etc.)"
    )


class CacheClearResponse(BaseResponse):
    """Cache clear operation response"""
    success: bool = True
    message: str = Field(..., description="Operation result message")
    cleared_entries: int = Field(0, description="Number of entries cleared")
    cleared_repositories: List[str] = Field(
        default_factory=list,
        description="Repositories with cleared caches"
    )
    timestamp: datetime = Field(default_factory=datetime.now, description="Operation timestamp")


class ServiceInfoResponse(BaseResponse):
    """Service information response"""
    service: str = Field(..., description="Service name")
    version: str = Field(..., description="Service version")
    environment: str = Field(..., description="Environment")
    api_version: str = Field(..., description="API version")
    
    # Documentation
    docs_url: str = Field(..., description="OpenAPI documentation URL")
    redoc_url: str = Field(..., description="ReDoc documentation URL")
    openapi_url: str = Field(..., description="OpenAPI schema URL")
    
    # Features
    features: Dict[str, bool] = Field(
        default_factory=dict,
        description="Enabled features"
    )
    
    # Configuration
    config: Dict[str, Any] = Field(
        default_factory=dict,
        description="Public configuration settings"
    )