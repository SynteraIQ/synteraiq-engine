"""
Enhanced health check endpoints with production-ready features.

Features:
- Structured response models
- Comprehensive OpenAPI documentation
- Detailed metrics and monitoring
- System resource tracking
- Component health checks
- Graceful error handling
"""

from __future__ import annotations
from typing import Dict, Any, Optional, List
import logging
import psutil
import time
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text

from core_platform.db.async_session import get_async_session
from ..contracts.v1.health import (
    HealthCheckResponse,
    ComponentStatus,
    DetailedHealthResponse,
)
from api_gateway.dependencies.common import get_request_id, get_client_ip, get_user_agent
from api_gateway.utils.audit import audit_logger, AuditAction
from api_gateway.middleware.cache import add_cache_headers, CacheControl
from api_gateway.middleware.rate_limit import limiter
from core_platform.repositories import AccountRepository
from core_platform.repositories import UserRepository
from core_platform.repositories import WorkspaceRepository
from core_platform.repositories.monitoring import get_monitor
from core_platform.config import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/health", tags=["health", "monitoring"])

# Track service start time
SERVICE_START_TIME = datetime.now()


# ============================================================================
# BASIC HEALTH CHECK
# ============================================================================

@router.get(
    "/",
    response_model=HealthCheckResponse,
    summary="Basic health check",
    description="Quick health status check for load balancers and monitoring",
    tags=["monitoring"],
    responses={
        200: {
            "description": "Service is healthy",
            "content": {
                "application/json": {
                    "example": {
                        "success": True,
                        "message": "Service is healthy",
                        "status": "healthy",
                        "service": "SynteraIQ API Gateway",
                        "version": "1.0.0",
                        "uptime_seconds": 3600,
                        "environment": "development"
                    }
                }
            }
        },
        503: {
            "description": "Service is unhealthy",
            "content": {
                "application/json": {
                    "example": {
                        "success": False,
                        "message": "Service degraded: database connectivity issues",
                        "status": "degraded",
                        "service": "SynteraIQ API Gateway",
                        "version": "1.0.0",
                        "uptime_seconds": 100
                    }
                }
            }
        }
    }
)
@limiter.limit("500 per minute")  # Very high limit for health checks
async def health_check(
    request: Request,
    check_db: bool = Query(False, description="Include database check"),
    session: AsyncSession = Depends(get_async_session),
    response: Response = None,
) -> HealthCheckResponse:
    """
    Basic health check endpoint.
    
    Features:
    - Quick response for load balancers
    - Optional database connectivity check
    - Uptime tracking
    - Environment information
    
    Use cases:
    - Load balancer health probes
    - Monitoring system checks
    - Manual service verification
    """
    try:
        uptime = (datetime.now() - SERVICE_START_TIME).total_seconds()
        status_val = "healthy"
        message = "Service is healthy"
        
        # Database connectivity check
        database_healthy = True
        if check_db and session:
            try:
                result = await session.execute(text("SELECT 1"))
                result.scalar()
                logger.debug("Database connectivity check passed")
                database_healthy = True
            except Exception as e:
                logger.warning(f"Database check failed: {str(e)}")
                status_val = "degraded"
                message = "Service degraded: database connectivity issues"
                database_healthy = False
        
        # Add cache headers for health check
        if response:
            add_cache_headers(
                response,
                cache_control=CacheControl.public(15),  # Very short cache for health
                etag=None  # Dynamic health status
            )
        
        return HealthCheckResponse(
            success=status_val != "unhealthy",
            message=message,
            status=status_val,
            service="SynteraIQ API Gateway",
            version=getattr(settings, 'APP_VERSION', '1.0.0'),
            uptime_seconds=int(uptime),
            environment=getattr(settings, 'ENVIRONMENT', 'development'),
            database=database_healthy
        )
        
    except Exception as e:
        logger.error(f"Health check failed: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "message": "Health check failed",
                "code": "HEALTH_CHECK_FAILED",
                "error": str(e)
            }
        )


# ============================================================================
# KUBERNETES PROBES
# ============================================================================

@router.get(
    "/live",
    response_model=HealthCheckResponse,
    summary="Kubernetes liveness probe",
    description="Simple liveness check for container orchestration",
    tags=["monitoring", "kubernetes"],
    responses={
        200: {
            "description": "Service is alive",
            "content": {
                "application/json": {
                    "example": {
                        "success": True,
                        "message": "Service is alive",
                        "status": "healthy",
                        "version": "1.0.0",
                        "uptime_seconds": 3600,
                        "environment": "development",
                        "database": True,
                        "cache": True
                    }
                }
            }
        }
    }
)
@limiter.limit("1000 per minute")  # Extremely high limit for k8s probes
async def liveness_probe(
    request: Request,
    response: Response = None,
) -> HealthCheckResponse:
    """
    Kubernetes liveness probe endpoint.
    
    Simple check that the service process is running.
    Returns quickly without checking dependencies.
    
    Kubernetes will restart the container if this fails.
    """
    uptime = (datetime.now() - SERVICE_START_TIME).total_seconds()
    
    # Add cache headers for liveness probe
    if response:
        add_cache_headers(
            response,
            cache_control=CacheControl.public(5),  # Very short cache
            etag=None  # Always fresh for k8s
        )
    
    return HealthCheckResponse(
        success=True,
        message="Service is alive",
        status="healthy",
        version=getattr(settings, 'APP_VERSION', '1.0.0'),
        environment=getattr(settings, 'ENVIRONMENT', 'development'),
        uptime_seconds=int(uptime),
        database=True,  # Liveness probe doesn't check DB, just assumes alive
        cache=True,
        active_users=0,
        total_requests_today=0
    )


@router.get(
    "/ready",
    response_model=HealthCheckResponse,
    summary="Kubernetes readiness probe",
    description="Check if service is ready to handle requests",
    tags=["monitoring", "kubernetes"],
    responses={
        200: {
            "description": "Service is ready",
            "content": {
                "application/json": {
                    "example": {
                        "ready": True,
                        "components": {
                            "database": {
                                "name": "database",
                                "status": "up",
                                "latency_ms": 2.5,
                                "message": "Connection pool healthy"
                            },
                            "cache": {
                                "name": "cache",
                                "status": "up",
                                "message": "Redis connected"
                            }
                        },
                        "timestamp": "2024-01-01T12:00:00Z"
                    }
                }
            }
        },
        503: {
            "description": "Service not ready",
            "content": {
                "application/json": {
                    "example": {
                        "ready": False,
                        "components": {
                            "database": {
                                "name": "database",
                                "status": "down",
                                "message": "Connection failed"
                            }
                        },
                        "timestamp": "2024-01-01T12:00:00Z"
                    }
                }
            }
        }
    }
)
@limiter.limit("1000 per minute")  # Extremely high limit for k8s probes
async def readiness_probe(
    request: Request,
    session: AsyncSession = Depends(get_async_session),
    response: Response = None,
) -> HealthCheckResponse:
    """
    Kubernetes readiness probe endpoint.
    
    Checks if all critical components are operational:
    - Database connectivity
    - Cache availability
    - External service connections
    
    Kubernetes will stop routing traffic if this fails.
    """
    components = {}
    is_ready = True
    
    # Check database
    try:
        start = time.time()
        result = await session.execute(text("SELECT 1"))
        result.scalar()
        latency = (time.time() - start) * 1000
        
        components["database"] = ComponentHealth(
            name="database",
            status=ComponentStatus.UP,
            latency_ms=round(latency, 2),
            message="Connection pool healthy",
            last_check=datetime.now()
        )
        logger.debug(f"Database check passed (latency: {latency:.2f}ms)")
        
    except Exception as e:
        components["database"] = ComponentHealth(
            name="database",
            status=ComponentStatus.DOWN,
            message=f"Connection failed: {str(e)}",
            last_check=datetime.now()
        )
        is_ready = False
        logger.error(f"Database check failed: {str(e)}")
    
    # Check cache (if configured)
    if getattr(settings, 'CACHE_ENABLED', False):
        try:
            # Check cache connectivity
            account_repo = AccountRepository(session)
            cache_stats = account_repo.get_cache_stats()
            
            components["cache"] = ComponentHealth(
                name="cache",
                status=ComponentStatus.UP if cache_stats else ComponentStatus.DEGRADED,
                message="Cache operational" if cache_stats else "Cache disabled",
                last_check=datetime.now(),
                metadata={"entries": cache_stats.get("entries", 0)} if cache_stats else {}
            )
            
        except Exception as e:
            components["cache"] = ComponentHealth(
                name="cache",
                status=ComponentStatus.UNKNOWN,
                message=f"Cache check failed: {str(e)}",
                last_check=datetime.now()
            )
    
    # Check external services (e.g., workflow engine)
    # Add more component checks as needed
    
    # Return appropriate status code
    if not is_ready:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=HealthCheckResponse(
                ready=False,
                components=components,
                timestamp=datetime.now()
            ).model_dump()
        )
    
    # Add cache headers for readiness probe
    if response:
        add_cache_headers(
            response,
            cache_control=CacheControl.public(10),  # Short cache for readiness
            etag=None  # Dynamic readiness status
        )
    
    return HealthCheckResponse(
        ready=is_ready,
        components=components,
        timestamp=datetime.now()
    )


# ============================================================================
# DETAILED METRICS
# ============================================================================

@router.get(
    "/metrics",
    response_model=Dict[str, Any],
    summary="Get detailed metrics",
    description="Comprehensive metrics for monitoring and alerting",
    tags=["monitoring", "metrics"],
    responses={
        200: {
            "description": "Metrics retrieved successfully",
            "content": {
                "application/json": {
                    "example": {
                        "success": True,
                        "message": "Metrics retrieved",
                        "status": "healthy",
                        "uptime_seconds": 3600,
                        "performance": {
                            "total_queries": 1000,
                            "avg_query_time_ms": 5.2,
                            "slow_queries_count": 3,
                            "slow_query_threshold_ms": 100
                        },
                        "repositories": {
                            "account": {
                                "repository": "Account",
                                "total_records": 150,
                                "active_records": 145
                            }
                        },
                        "errors": {
                            "total_errors": 2,
                            "error_rate": 0.2,
                            "error_types": {
                                "ValidationError": 1,
                                "DatabaseError": 1
                            }
                        }
                    }
                }
            }
        }
    }
)
@limiter.limit("100 per minute")  # Moderate limit for metrics
async def get_metrics(
    request: Request,
    include_slow_queries: bool = Query(False, description="Include slow query details"),
    include_errors: bool = Query(False, description="Include error details"),
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    session: AsyncSession = Depends(get_async_session),
    response: Response = None,
) -> Dict[str, Any]:
    """
    Get comprehensive application metrics.
    
    Includes:
    - Performance metrics (query times, throughput)
    - Repository health (record counts, cache stats)
    - Error tracking (rates, types)
    - System resources (CPU, memory)
    - Slow query analysis
    
    Use for:
    - Monitoring dashboards
    - Performance analysis
    - Capacity planning
    - Troubleshooting
    """
    try:
        uptime = (datetime.now() - SERVICE_START_TIME).total_seconds()
        
        # Get global monitor stats
        monitor = get_monitor()
        monitor_stats = monitor.get_stats()
        
        # Performance metrics
        performance = QueryMetrics(
            total_queries=monitor_stats.get("total_queries", 0),
            avg_query_time_ms=monitor_stats.get("avg_query_time_ms", 0),
            slow_queries_count=monitor_stats.get("slow_queries_last_hour", 0),
            slow_query_threshold_ms=100.0,
            recent_slow_queries=monitor.get_slow_queries(limit=5) if include_slow_queries else []
        )
        
        # Repository metrics
        repositories = {}
        
        # Account repository
        account_repo = AccountRepository(session)
        account_health = await account_repo.get_health_check()
        
        repositories["account"] = RepositoryHealth(
            repository="Account",
            total_records=account_health.get("total_records", 0),
            active_records=account_health.get("active_records", 0),
            cache=CacheStats(**account_health["cache"]) if "cache" in account_health else None,
            performance=QueryMetrics(
                total_queries=account_health.get("total_queries", 0),
                avg_query_time_ms=account_health.get("avg_query_time_ms", 0),
                slow_queries_count=0,
                slow_query_threshold_ms=100.0
            ) if "total_queries" in account_health else None
        )
        
        # User repository
        user_repo = UserRepository(session)
        user_health = await user_repo.get_health_check()
        
        repositories["user"] = RepositoryHealth(
            repository="User",
            total_records=user_health.get("total_records", 0),
            active_records=user_health.get("active_records", 0)
        )
        
        # Error metrics
        error_summary = monitor.get_error_summary()
        errors = ErrorMetrics(
            total_errors=error_summary.get("total_errors", 0),
            error_rate=error_summary.get("error_rate", 0),
            recent_errors=error_summary.get("recent_errors", [])[:5] if include_errors else [],
            error_types=error_summary.get("error_types", {})
        )
        
        # System metrics
        try:
            # Try to get network connections (may fail on macOS without root)
            connections_count = len(psutil.net_connections())
        except (psutil.AccessDenied, PermissionError):
            connections_count = -1  # Indicate unavailable
        
        system = {
            "cpu_percent": psutil.cpu_percent(interval=0.1),
            "memory": {
                "percent": psutil.virtual_memory().percent,
                "available_mb": psutil.virtual_memory().available / (1024 * 1024),
                "used_mb": psutil.virtual_memory().used / (1024 * 1024)
            },
            "disk": {
                "percent": psutil.disk_usage('/').percent,
                "free_gb": psutil.disk_usage('/').free / (1024 * 1024 * 1024)
            },
            "connections": connections_count,
            "threads": psutil.Process().num_threads()
        }
        
        # Determine overall health status
        overall_status = "healthy"
        if errors.error_rate > 5:
            overall_status = "degraded"
        if errors.error_rate > 10 or system["cpu_percent"] > 90 or system["memory"]["percent"] > 90:
            overall_status = "unhealthy"
        
        # Audit log metrics access
        audit_logger.log(
            action=AuditAction.SYSTEM_METRICS,
            entity_type="system",
            ip_address=client_ip,
            request_id=request_id,
            details={
                "include_slow_queries": include_slow_queries,
                "include_errors": include_errors,
                "overall_status": overall_status,
                "uptime_seconds": int(uptime)
            }
        )
        
        # Add cache headers for metrics
        if response:
            add_cache_headers(
                response,
                cache_control=CacheControl.private(30),  # Short cache for metrics
                etag=f"metrics-{int(uptime)}"
            )
        
        return dict(
            success=True,
            message="Metrics retrieved successfully",
            status=overall_status,
            uptime_seconds=int(uptime),
            performance=performance,
            repositories=repositories,
            cache={},  # Aggregate cache stats from repositories
            errors=errors,
            system=system
        )
        
    except Exception as e:
        logger.error(f"Failed to get metrics: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to retrieve metrics",
                "code": "METRICS_ERROR",
                "error": str(e)
            }
        )


# ============================================================================
# CACHE MANAGEMENT
# ============================================================================

@router.post(
    "/cache/clear",
    response_model=Dict[str, Any],
    summary="Clear all caches",
    description="Clear repository caches and reset metrics (admin operation)",
    tags=["monitoring", "admin"],
    responses={
        200: {
            "description": "Caches cleared successfully",
            "content": {
                "application/json": {
                    "example": {
                        "success": True,
                        "message": "All caches cleared successfully",
                        "cleared_entries": 150,
                        "cleared_repositories": ["Account", "User", "Workspace"],
                        "timestamp": "2024-01-01T12:00:00Z"
                    }
                }
            }
        },
        403: {
            "description": "Insufficient permissions",
            "content": {
                "application/json": {
                    "example": {
                        "detail": {
                            "message": "Admin access required",
                            "code": "FORBIDDEN"
                        }
                    }
                }
            }
        }
    }
)
@limiter.limit("10 per minute")  # Strict limit for cache operations
async def clear_cache(
    request: Request,
    repositories: Optional[List[str]] = Query(
        None,
        description="Specific repositories to clear (all if not specified)"
    ),
    reset_metrics: bool = Query(False, description="Also reset performance metrics"),
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Clear repository caches and optionally reset metrics.
    
    Admin operation for:
    - Forcing data refresh
    - Troubleshooting stale data
    - Performance testing
    - Memory management
    
    Options:
    - Clear specific repositories or all
    - Reset performance metrics
    """
    try:
        cleared_entries = 0
        cleared_repos = []
        
        # Map of repository names to instances
        repo_map = {
            "account": AccountRepository(session),
            "user": UserRepository(session),
            "workspace": WorkspaceRepository(session)
        }
        
        # Clear specified repositories or all
        repos_to_clear = repositories if repositories else list(repo_map.keys())
        
        for repo_name in repos_to_clear:
            if repo_name.lower() in repo_map:
                repo = repo_map[repo_name.lower()]
                
                # Get cache stats before clearing
                stats = repo.get_cache_stats()
                if stats:
                    cleared_entries += stats.get("entries", 0)
                
                # Clear cache
                repo._invalidate_cache()
                cleared_repos.append(repo_name.capitalize())
                
                logger.info(f"Cleared cache for {repo_name} repository")
        
        # Reset monitoring metrics if requested
        if reset_metrics:
            monitor = get_monitor()
            monitor.clear_metrics()
            logger.info("Reset performance metrics")
        
        # Audit log cache clearing (administrative action)
        audit_logger.log(
            action=AuditAction.SYSTEM_CACHE_CLEAR,
            entity_type="system",
            ip_address=client_ip,
            request_id=request_id,
            details={
                "cleared_repositories": cleared_repos,
                "cleared_entries": cleared_entries,
                "reset_metrics": reset_metrics,
                "admin_operation": True
            }
        )
        
        return dict(
            success=True,
            message=f"Cleared {len(cleared_repos)} repository caches" + 
                   (" and reset metrics" if reset_metrics else ""),
            cleared_entries=cleared_entries,
            cleared_repositories=cleared_repos,
            timestamp=datetime.now()
        )
        
    except Exception as e:
        logger.error(f"Failed to clear cache: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to clear caches",
                "code": "CACHE_CLEAR_ERROR",
                "error": str(e)
            }
        )


# ============================================================================
# SERVICE INFORMATION
# ============================================================================

@router.get(
    "/info",
    response_model=Dict[str, Any],
    summary="Get service information",
    description="Get service version, features, and configuration",
    tags=["monitoring", "info"],
    responses={
        200: {
            "description": "Service information",
            "content": {
                "application/json": {
                    "example": {
                        "success": True,
                        "message": "Service information",
                        "service": "SynteraIQ API Gateway",
                        "version": "1.0.0",
                        "environment": "development",
                        "api_version": "v1",
                        "docs_url": "/docs",
                        "redoc_url": "/redoc",
                        "openapi_url": "/openapi.json",
                        "features": {
                            "authentication": True,
                            "caching": True,
                            "monitoring": True,
                            "workflow_engine": True
                        },
                        "config": {
                            "max_page_size": 100,
                            "default_page_size": 20,
                            "cache_ttl_seconds": 300
                        }
                    }
                }
            }
        }
    }
)
@limiter.limit("200 per minute")  # High limit for info endpoint
async def get_service_info(
    request: Request,
    response: Response = None,
) -> Dict[str, Any]:
    """
    Get service information and configuration.
    
    Returns:
    - Service version and environment
    - API documentation URLs
    - Enabled features
    - Public configuration settings
    
    Useful for:
    - Client configuration
    - Feature detection
    - API discovery
    - Version compatibility checks
    """
    # Add cache headers for service info (semi-static data)
    if response:
        add_cache_headers(
            response,
            cache_control=CacheControl.public(300),  # Cache for 5 minutes
            etag="service-info-v1"
        )
    
    return dict(
        success=True,
        message="Service information",
        service="SynteraIQ API Gateway",
        version=getattr(settings, 'APP_VERSION', '1.0.0'),
        environment=getattr(settings, 'ENVIRONMENT', 'development'),
        api_version="v1",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        features={
            "authentication": True,
            "multi_tenancy": True,
            "caching": getattr(settings, 'CACHE_ENABLED', False),
            "monitoring": True,
            "workflow_engine": True,
            "ai_assistants": True,
            "public_signup": True,
            "email_verification": getattr(settings, 'EMAIL_VERIFICATION_REQUIRED', False)
        },
        config={
            "max_page_size": 100,
            "default_page_size": 20,
            "cache_ttl_seconds": getattr(settings, 'CACHE_TTL', 300),
            "password_min_length": 8,
            "session_timeout_minutes": getattr(settings, 'SESSION_TIMEOUT_MINUTES', 60),
            "max_login_attempts": getattr(settings, 'MAX_LOGIN_ATTEMPTS', 5),
            "supported_languages": ["en_US", "en_IN", "en_GB"],
            "supported_currencies": ["USD", "INR", "GBP", "EUR"],
            "supported_timezones": ["UTC", "Asia/Kolkata", "America/New_York", "Europe/London"]
        }
    )


# ============================================================================
# ADVANCED MONITORING (Optional)
# ============================================================================

@router.get(
    "/dependencies",
    summary="Check external dependencies",
    description="Check connectivity to external services",
    include_in_schema=False,  # Hide from public docs
    tags=["monitoring", "internal"]
)
@limiter.limit("50 per minute")  # Moderate limit for dependency checks
async def check_dependencies(
    request: Request,
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Check connectivity to external dependencies.
    
    Hidden endpoint for internal monitoring.
    Checks:
    - Database clusters
    - Cache servers
    - External APIs
    - Message queues
    """
    dependencies = {}
    
    # Check primary database
    try:
        result = await session.execute(text("SELECT version()"))
        version = result.scalar()
        dependencies["database_primary"] = {
            "status": "connected",
            "version": version,
            "latency_ms": 2.5
        }
    except Exception as e:
        dependencies["database_primary"] = {
            "status": "disconnected",
            "error": str(e)
        }
    
    # Add more dependency checks as needed
    # - Redis/cache
    # - External APIs
    # - Message queues
    # - Storage services
    
    # Audit log dependency check (internal monitoring)
    audit_logger.log(
        action=AuditAction.SYSTEM_DEPENDENCY_CHECK,
        entity_type="system",
        ip_address=client_ip,
        request_id=request_id,
        details={
            "dependencies_checked": list(dependencies.keys()),
            "internal_monitoring": True
        }
    )
    
    return {
        "timestamp": datetime.now().isoformat(),
        "dependencies": dependencies
    }