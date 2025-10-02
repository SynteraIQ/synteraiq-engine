"""
Health check and monitoring service.

Provides comprehensive health checks for all system components.
"""

from __future__ import annotations
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone, timedelta
from enum import Enum
import asyncio
import psutil
import time

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from .base_service import BaseService
from .interfaces.service_protocols import ServiceResult
from core_platform.utils.logging import get_logger
from core_platform.utils.transaction import transactional
from ..db.async_session import AsyncSessionLocal as async_session

logger = get_logger(__name__)


class HealthStatus(Enum):
    """Health check status levels."""
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"
    UNKNOWN = "unknown"


class ComponentHealth:
    """Health status for a component."""
    
    def __init__(
        self,
        name: str,
        status: HealthStatus,
        response_time_ms: Optional[float] = None,
        message: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ):
        self.name = name
        self.status = status
        self.response_time_ms = response_time_ms
        self.message = message
        self.metadata = metadata or {}
        self.checked_at = datetime.now(timezone.utc)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "name": self.name,
            "status": self.status.value,
            "response_time_ms": self.response_time_ms,
            "message": self.message,
            "metadata": self.metadata,
            "checked_at": self.checked_at.isoformat()
        }


class HealthCheckService(BaseService):
    """
    Comprehensive health monitoring service.
    
    Features:
    - Database health checks
    - Cache health checks
    - Service dependency checks
    - System resource monitoring
    - Performance metrics
    - Historical health tracking
    """
    
    # Thresholds for health status
    DB_RESPONSE_TIME_WARNING_MS = 100
    DB_RESPONSE_TIME_CRITICAL_MS = 500
    CACHE_RESPONSE_TIME_WARNING_MS = 50
    CACHE_RESPONSE_TIME_CRITICAL_MS = 200
    CPU_USAGE_WARNING_PERCENT = 70
    CPU_USAGE_CRITICAL_PERCENT = 90
    MEMORY_USAGE_WARNING_PERCENT = 80
    MEMORY_USAGE_CRITICAL_PERCENT = 95
    DISK_USAGE_WARNING_PERCENT = 80
    DISK_USAGE_CRITICAL_PERCENT = 90
    
    def __init__(self, session: Optional[AsyncSession] = None):
        """Initialize health check service."""
        super().__init__(session)
        self._health_history: List[Dict[str, Any]] = []
        self._last_check_time: Optional[datetime] = None
        self._check_interval_seconds = 60
    
    def get_service_name(self) -> str:
        """Get service name."""
        return "HealthCheckService"
    
    async def check_all(self) -> Dict[str, Any]:
        """
        Perform all health checks.
        
        Returns:
            Comprehensive health status
        """
        logger.info("Starting comprehensive health check")
        start_time = time.time()
        
        # Run all checks in parallel
        checks = await asyncio.gather(
            self.check_database(),
            self.check_cache(),
            self.check_system_resources(),
            self.check_disk_space(),
            self.check_service_dependencies(),
            return_exceptions=True
        )
        
        # Process results
        components = []
        overall_status = HealthStatus.HEALTHY
        
        for check in checks:
            if isinstance(check, Exception):
                logger.error(f"Health check failed: {check}")
                component = ComponentHealth(
                    name="unknown",
                    status=HealthStatus.UNKNOWN,
                    message=str(check)
                )
            else:
                component = check
            
            components.append(component)
            
            # Determine overall status
            if component.status == HealthStatus.UNHEALTHY:
                overall_status = HealthStatus.UNHEALTHY
            elif component.status == HealthStatus.DEGRADED and overall_status != HealthStatus.UNHEALTHY:
                overall_status = HealthStatus.DEGRADED
        
        # Calculate total time
        total_time_ms = (time.time() - start_time) * 1000
        
        # Build response
        health_report = {
            "status": overall_status.value,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "total_check_time_ms": round(total_time_ms, 2),
            "components": [c.to_dict() for c in components],
            "metadata": {
                "version": "1.0.0",
                "environment": "production",  # Should come from config
                "uptime_seconds": self._get_uptime_seconds()
            }
        }
        
        # Store in history
        self._health_history.append(health_report)
        if len(self._health_history) > 100:  # Keep last 100 checks
            self._health_history.pop(0)
        
        self._last_check_time = datetime.now(timezone.utc)
        
        logger.info(
            f"Health check completed",
            extra={
                "status": overall_status.value,
                "duration_ms": total_time_ms,
                "component_count": len(components)
            }
        )
        
        return health_report
    
    async def check_all_clean(self) -> ServiceResult[Dict[str, Any]]:
        """
        Perform all health checks (clean architecture method).
        
        Returns:
            ServiceResult containing comprehensive health status
        """
        try:
            health_report = await self.check_all()
            
            # Determine success based on overall status
            if health_report["status"] == HealthStatus.UNHEALTHY.value:
                return ServiceResult.error_result(
                    message="System health is unhealthy",
                    data=health_report,
                    metadata={"health_score": self._calculate_health_score(health_report)}
                )
            elif health_report["status"] == HealthStatus.DEGRADED.value:
                return ServiceResult.warning_result(
                    message="System health is degraded",
                    data=health_report,
                    warnings=["Some components are experiencing issues"],
                    metadata={"health_score": self._calculate_health_score(health_report)}
                )
            else:
                return ServiceResult.success_result(
                    message="System is healthy",
                    data=health_report,
                    metadata={"health_score": self._calculate_health_score(health_report)}
                )
                
        except Exception as e:
            logger.error(f"Health check failed: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Health check failed",
                errors=[str(e)],
                metadata={"error_type": type(e).__name__}
            )
    
    def _calculate_health_score(self, health_report: Dict[str, Any]) -> float:
        """Calculate overall health score from report."""
        components = health_report.get("components", [])
        if not components:
            return 0.0
        
        score = 0.0
        for component in components:
            status = component.get("status")
            if status == HealthStatus.HEALTHY.value:
                score += 25.0
            elif status == HealthStatus.DEGRADED.value:
                score += 15.0
            elif status == HealthStatus.UNHEALTHY.value:
                score += 0.0
            else:  # UNKNOWN
                score += 5.0
        
        return min(100.0, score)
    
    async def check_database(self) -> ComponentHealth:
        """
        Check database health.
        
        Returns:
            Database health status
        """
        logger.debug("Checking database health")
        start_time = time.time()
        
        try:
            # Get or create session
            if self.session:
                session = self.session
                own_session = False
            else:
                session = async_session()
                own_session = True
            
            try:
                # Simple query to test connectivity and performance
                result = await session.execute(text("SELECT 1"))
                result.scalar()
                
                # Get connection pool stats
                pool_stats = {}
                if hasattr(session.bind, 'pool'):
                    pool = session.bind.pool
                    pool_stats = {
                        "size": pool.size(),
                        "checked_in": pool.checkedin(),
                        "checked_out": pool.checkedout(),
                        "overflow": pool.overflow()
                    }
                
                response_time_ms = (time.time() - start_time) * 1000
                
                # Determine status based on response time
                if response_time_ms > self.DB_RESPONSE_TIME_CRITICAL_MS:
                    status = HealthStatus.UNHEALTHY
                    message = f"Database response time critical: {response_time_ms:.2f}ms"
                elif response_time_ms > self.DB_RESPONSE_TIME_WARNING_MS:
                    status = HealthStatus.DEGRADED
                    message = f"Database response time high: {response_time_ms:.2f}ms"
                else:
                    status = HealthStatus.HEALTHY
                    message = "Database is healthy"
                
                return ComponentHealth(
                    name="database",
                    status=status,
                    response_time_ms=response_time_ms,
                    message=message,
                    metadata={
                        "pool_stats": pool_stats,
                        "backend": "postgresql"
                    }
                )
                
            finally:
                if own_session:
                    await session.close()
                    
        except Exception as e:
            logger.error(f"Database health check failed: {e}")
            return ComponentHealth(
                name="database",
                status=HealthStatus.UNHEALTHY,
                response_time_ms=(time.time() - start_time) * 1000,
                message=f"Database connection failed: {str(e)}"
            )
    
    async def check_cache(self) -> ComponentHealth:
        """
        Check cache service health.
        
        Returns:
            Cache health status
        """
        logger.debug("Checking cache health")
        start_time = time.time()
        
        try:
            # TODO: Implement actual cache check when Redis/Memcached is configured
            # For now, simulate with in-memory cache check
            test_key = "health_check_test"
            test_value = "test_value"
            
            # Test set
            self.set_cached(test_key, test_value)
            
            # Test get
            retrieved = self.get_cached(test_key)
            
            if retrieved != test_value:
                raise ValueError("Cache read/write test failed")
            
            response_time_ms = (time.time() - start_time) * 1000
            
            # Determine status
            if response_time_ms > self.CACHE_RESPONSE_TIME_CRITICAL_MS:
                status = HealthStatus.UNHEALTHY
                message = f"Cache response time critical: {response_time_ms:.2f}ms"
            elif response_time_ms > self.CACHE_RESPONSE_TIME_WARNING_MS:
                status = HealthStatus.DEGRADED
                message = f"Cache response time high: {response_time_ms:.2f}ms"
            else:
                status = HealthStatus.HEALTHY
                message = "Cache is healthy"
            
            return ComponentHealth(
                name="cache",
                status=status,
                response_time_ms=response_time_ms,
                message=message,
                metadata={
                    "type": "in_memory",  # Change when Redis is configured
                    "entries": len(self._cache)
                }
            )
            
        except Exception as e:
            logger.error(f"Cache health check failed: {e}")
            return ComponentHealth(
                name="cache",
                status=HealthStatus.UNHEALTHY,
                response_time_ms=(time.time() - start_time) * 1000,
                message=f"Cache check failed: {str(e)}"
            )
    
    async def check_system_resources(self) -> ComponentHealth:
        """
        Check system resource usage.
        
        Returns:
            System resources health status
        """
        logger.debug("Checking system resources")
        
        try:
            # CPU usage
            cpu_percent = psutil.cpu_percent(interval=0.1)
            
            # Memory usage
            memory = psutil.virtual_memory()
            memory_percent = memory.percent
            
            # Determine status
            if cpu_percent > self.CPU_USAGE_CRITICAL_PERCENT or memory_percent > self.MEMORY_USAGE_CRITICAL_PERCENT:
                status = HealthStatus.UNHEALTHY
                message = "System resources critical"
            elif cpu_percent > self.CPU_USAGE_WARNING_PERCENT or memory_percent > self.MEMORY_USAGE_WARNING_PERCENT:
                status = HealthStatus.DEGRADED
                message = "System resources high"
            else:
                status = HealthStatus.HEALTHY
                message = "System resources healthy"
            
            return ComponentHealth(
                name="system_resources",
                status=status,
                message=message,
                metadata={
                    "cpu_percent": cpu_percent,
                    "memory_percent": memory_percent,
                    "memory_available_gb": round(memory.available / (1024**3), 2),
                    "memory_total_gb": round(memory.total / (1024**3), 2),
                    "cpu_count": psutil.cpu_count()
                }
            )
            
        except Exception as e:
            logger.error(f"System resource check failed: {e}")
            return ComponentHealth(
                name="system_resources",
                status=HealthStatus.UNKNOWN,
                message=f"Resource check failed: {str(e)}"
            )
    
    async def check_disk_space(self) -> ComponentHealth:
        """
        Check disk space availability.
        
        Returns:
            Disk space health status
        """
        logger.debug("Checking disk space")
        
        try:
            disk = psutil.disk_usage('/')
            disk_percent = disk.percent
            
            # Determine status
            if disk_percent > self.DISK_USAGE_CRITICAL_PERCENT:
                status = HealthStatus.UNHEALTHY
                message = f"Disk space critical: {disk_percent}% used"
            elif disk_percent > self.DISK_USAGE_WARNING_PERCENT:
                status = HealthStatus.DEGRADED
                message = f"Disk space low: {disk_percent}% used"
            else:
                status = HealthStatus.HEALTHY
                message = "Disk space healthy"
            
            return ComponentHealth(
                name="disk_space",
                status=status,
                message=message,
                metadata={
                    "used_percent": disk_percent,
                    "free_gb": round(disk.free / (1024**3), 2),
                    "total_gb": round(disk.total / (1024**3), 2)
                }
            )
            
        except Exception as e:
            logger.error(f"Disk space check failed: {e}")
            return ComponentHealth(
                name="disk_space",
                status=HealthStatus.UNKNOWN,
                message=f"Disk check failed: {str(e)}"
            )
    
    async def check_service_dependencies(self) -> ComponentHealth:
        """
        Check external service dependencies.
        
        Returns:
            Dependencies health status
        """
        logger.debug("Checking service dependencies")
        
        # TODO: Add actual dependency checks (e.g., external APIs, message queues)
        # For now, return healthy
        return ComponentHealth(
            name="dependencies",
            status=HealthStatus.HEALTHY,
            message="All dependencies healthy",
            metadata={
                "checked": []  # List of checked dependencies
            }
        )
    
    def _get_uptime_seconds(self) -> float:
        """Get process uptime in seconds."""
        try:
            process = psutil.Process()
            return time.time() - process.create_time()
        except:
            return 0
    
    async def get_metrics(self) -> Dict[str, Any]:
        """
        Get service metrics.
        
        Returns:
            Service performance metrics
        """
        # Calculate health score
        health_score = 100.0
        if self._health_history:
            recent_checks = self._health_history[-10:]  # Last 10 checks
            unhealthy_count = sum(
                1 for check in recent_checks
                if check["status"] == HealthStatus.UNHEALTHY.value
            )
            degraded_count = sum(
                1 for check in recent_checks
                if check["status"] == HealthStatus.DEGRADED.value
            )
            health_score = max(0, 100 - (unhealthy_count * 20) - (degraded_count * 10))
        
        return {
            "health_score": health_score,
            "last_check": self._last_check_time.isoformat() if self._last_check_time else None,
            "total_checks": len(self._health_history),
            "uptime_seconds": self._get_uptime_seconds(),
            "status_distribution": self._get_status_distribution()
        }
    
    def _get_status_distribution(self) -> Dict[str, int]:
        """Get distribution of health statuses."""
        distribution = {
            HealthStatus.HEALTHY.value: 0,
            HealthStatus.DEGRADED.value: 0,
            HealthStatus.UNHEALTHY.value: 0,
            HealthStatus.UNKNOWN.value: 0
        }
        
        for check in self._health_history:
            status = check.get("status", HealthStatus.UNKNOWN.value)
            distribution[status] = distribution.get(status, 0) + 1
        
        return distribution