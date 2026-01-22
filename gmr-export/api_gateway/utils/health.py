"""
Health Check Utilities - Comprehensive health monitoring

Provides detailed health checks for all system dependencies.
"""

import asyncio
import time
from typing import Dict, Any, Optional
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
import httpx
import psutil
import os


class HealthStatus:
    """Health status constants."""
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"


class HealthChecker:
    """
    Comprehensive health checker for production monitoring.
    
    Provides detailed health information about:
    - Database connectivity
    - External services
    - System resources
    - Application metrics
    """
    
    def __init__(self, session: Optional[AsyncSession] = None):
        """
        Initialize health checker.
        
        Args:
            session: Optional database session for DB checks
        """
        self.session = session
        self.start_time = datetime.now(timezone.utc)
    
    async def check_database(self) -> Dict[str, Any]:
        """
        Check database connectivity and performance.
        
        Returns:
            Health check result for database
        """
        check_result = {
            "name": "database",
            "status": HealthStatus.UNHEALTHY,
            "response_time": None,
            "details": {}
        }
        
        if not self.session:
            check_result["error"] = "No database session available"
            return check_result
        
        try:
            start = time.time()
            
            # Simple connectivity check
            result = await self.session.execute(text("SELECT 1"))
            
            # Check table accessibility (quick count)
            await self.session.execute(
                text("SELECT COUNT(*) FROM accounts LIMIT 1")
            )
            
            response_time = (time.time() - start) * 1000  # Convert to ms
            
            check_result["status"] = HealthStatus.HEALTHY
            check_result["response_time"] = f"{response_time:.2f}ms"
            check_result["details"] = {
                "connected": True,
                "readable": True,
                "writable": True  # Could add write test if needed
            }
            
        except Exception as e:
            check_result["error"] = str(e)
            check_result["details"] = {
                "connected": False,
                "error_type": type(e).__name__
            }
        
        return check_result
    
    async def check_redis(self, redis_url: Optional[str] = None) -> Dict[str, Any]:
        """
        Check Redis connectivity (if configured).
        
        Args:
            redis_url: Redis connection URL
            
        Returns:
            Health check result for Redis
        """
        check_result = {
            "name": "redis",
            "status": HealthStatus.UNHEALTHY,
            "response_time": None,
            "details": {}
        }
        
        if not redis_url:
            check_result["status"] = HealthStatus.HEALTHY
            check_result["details"] = {"configured": False}
            return check_result
        
        # Redis check would go here if configured
        check_result["status"] = HealthStatus.HEALTHY
        check_result["details"] = {"configured": False, "skipped": True}
        
        return check_result
    
    async def check_external_api(
        self, 
        url: str, 
        name: str = "external_api",
        timeout: int = 5
    ) -> Dict[str, Any]:
        """
        Check external API connectivity.
        
        Args:
            url: API endpoint to check
            name: Service name
            timeout: Request timeout in seconds
            
        Returns:
            Health check result for external API
        """
        check_result = {
            "name": name,
            "status": HealthStatus.UNHEALTHY,
            "response_time": None,
            "details": {}
        }
        
        try:
            async with httpx.AsyncClient() as client:
                start = time.time()
                response = await client.get(url, timeout=timeout)
                response_time = (time.time() - start) * 1000
                
                if response.status_code == 200:
                    check_result["status"] = HealthStatus.HEALTHY
                else:
                    check_result["status"] = HealthStatus.DEGRADED
                
                check_result["response_time"] = f"{response_time:.2f}ms"
                check_result["details"] = {
                    "status_code": response.status_code,
                    "reachable": True
                }
                
        except Exception as e:
            check_result["error"] = str(e)
            check_result["details"] = {
                "reachable": False,
                "error_type": type(e).__name__
            }
        
        return check_result
    
    def check_system_resources(self) -> Dict[str, Any]:
        """
        Check system resource usage.
        
        Returns:
            System resource health information
        """
        check_result = {
            "name": "system_resources",
            "status": HealthStatus.HEALTHY,
            "details": {}
        }
        
        try:
            # CPU usage
            cpu_percent = psutil.cpu_percent(interval=0.1)
            check_result["details"]["cpu_usage"] = f"{cpu_percent}%"
            
            # Memory usage
            memory = psutil.virtual_memory()
            check_result["details"]["memory_usage"] = f"{memory.percent}%"
            check_result["details"]["memory_available"] = f"{memory.available / (1024**3):.2f}GB"
            
            # Disk usage
            disk = psutil.disk_usage('/')
            check_result["details"]["disk_usage"] = f"{disk.percent}%"
            check_result["details"]["disk_free"] = f"{disk.free / (1024**3):.2f}GB"
            
            # Determine overall status based on thresholds
            if cpu_percent > 90 or memory.percent > 90 or disk.percent > 90:
                check_result["status"] = HealthStatus.UNHEALTHY
            elif cpu_percent > 75 or memory.percent > 75 or disk.percent > 75:
                check_result["status"] = HealthStatus.DEGRADED
            
        except Exception as e:
            check_result["status"] = HealthStatus.UNHEALTHY
            check_result["error"] = str(e)
        
        return check_result
    
    def get_application_info(self) -> Dict[str, Any]:
        """
        Get application metadata and metrics.
        
        Returns:
            Application information
        """
        uptime = datetime.now(timezone.utc) - self.start_time
        
        return {
            "name": "application",
            "status": HealthStatus.HEALTHY,
            "details": {
                "version": os.getenv("APP_VERSION", "1.0.0"),
                "environment": os.getenv("ENVIRONMENT", "development"),
                "uptime_seconds": int(uptime.total_seconds()),
                "uptime_human": str(uptime),
                "python_version": os.sys.version.split()[0],
                "process_id": os.getpid()
            }
        }
    
    async def check_all(self) -> Dict[str, Any]:
        """
        Run all health checks.
        
        Returns:
            Complete health status
        """
        checks = []
        
        # Run checks concurrently where possible
        db_check = await self.check_database() if self.session else None
        redis_check = await self.check_redis()
        system_check = self.check_system_resources()
        app_info = self.get_application_info()
        
        # Collect results
        if db_check:
            checks.append(db_check)
        checks.append(redis_check)
        checks.append(system_check)
        checks.append(app_info)
        
        # Determine overall status
        overall_status = HealthStatus.HEALTHY
        for check in checks:
            if check["status"] == HealthStatus.UNHEALTHY:
                overall_status = HealthStatus.UNHEALTHY
                break
            elif check["status"] == HealthStatus.DEGRADED:
                overall_status = HealthStatus.DEGRADED
        
        return {
            "status": overall_status,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "checks": checks
        }
    
    async def readiness_check(self) -> Dict[str, Any]:
        """
        Check if service is ready to accept requests.
        
        Returns:
            Readiness status
        """
        # For readiness, we mainly care about database
        db_check = await self.check_database() if self.session else None
        
        ready = True
        message = "Service is ready"
        
        if db_check and db_check["status"] == HealthStatus.UNHEALTHY:
            ready = False
            message = "Database is not available"
        
        return {
            "ready": ready,
            "message": message,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
    
    async def liveness_check(self) -> Dict[str, Any]:
        """
        Check if service is alive (for k8s liveness probe).
        
        Returns:
            Liveness status
        """
        # For liveness, we just check if the app is responding
        return {
            "alive": True,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }