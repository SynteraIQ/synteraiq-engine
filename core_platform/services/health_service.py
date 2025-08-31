"""
Health monitoring service for system health checks.
Handles all health-related business logic and repository access.
"""

from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta
import logging
import psutil
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text

from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.repositories.core.account import AccountRepository
from core_platform.repositories.core.user import UserRepository
from core_platform.repositories.core.workspace import WorkspaceRepository

logger = logging.getLogger(__name__)

# Track service start time
SERVICE_START_TIME = datetime.now()


class HealthService(BaseService):
    """Service for system health monitoring and checks."""
    
    def __init__(self, session: AsyncSession):
        super().__init__(session)
        self._account_repo = AccountRepository(session)
        self._user_repo = UserRepository(session)
        self._workspace_repo = WorkspaceRepository(session)
    
    def get_service_name(self) -> str:
        """Return the service name for logging."""
        return "HealthService"
    
    async def check_basic_health(self) -> ServiceResult[Dict[str, Any]]:
        """
        Perform basic health check.
        
        Returns:
            ServiceResult with health status
        """
        try:
            return ServiceResult.success_result(
                message="Health check passed",
                data={
                    "status": "healthy",
                    "timestamp": datetime.utcnow().isoformat(),
                    "service": "synteraiq-engine",
                    "version": "1.0.0"
                }
            )
        except Exception as e:
            logger.error(f"Basic health check failed: {e}")
            return ServiceResult.error_result(f"Health check failed: {str(e)}")
    
    async def check_database_health(self) -> ServiceResult[Dict[str, Any]]:
        """
        Check database connectivity and performance.
        
        Returns:
            ServiceResult with database health status
        """
        try:
            start_time = datetime.now()
            
            # Test basic connectivity
            result = await self.session.execute(text("SELECT 1"))
            result.scalar()
            
            # Calculate response time
            response_time = (datetime.now() - start_time).total_seconds() * 1000
            
            # Get connection pool stats if available
            pool_stats = {}
            if hasattr(self.session.bind, 'pool'):
                pool = self.session.bind.pool
                pool_stats = {
                    "size": pool.size(),
                    "checked_in": pool.checkedin(),
                    "checked_out": pool.checkedout(),
                    "overflow": pool.overflow(),
                    "total": pool.total()
                }
            
            return ServiceResult.success_result(
                data={
                    "status": "healthy",
                    "response_time_ms": response_time,
                    "pool_stats": pool_stats
                }
            )
        except Exception as e:
            logger.error(f"Database health check failed: {e}")
            return ServiceResult.error_result(
                message=f"Database unhealthy: {str(e)}",
                errors={"database": str(e)}
            )
    
    async def check_component_health(self, component: str) -> ServiceResult[Dict[str, Any]]:
        """
        Check health of a specific component.
        
        Args:
            component: Name of component to check
            
        Returns:
            ServiceResult with component health status
        """
        try:
            if component == "database":
                return await self.check_database_health()
            elif component == "redis":
                return await self._check_redis_health()
            elif component == "storage":
                return await self._check_storage_health()
            else:
                return ServiceResult.error_result(f"Unknown component: {component}")
        except Exception as e:
            logger.error(f"Component health check failed for {component}: {e}")
            return ServiceResult.error_result(f"Component check failed: {str(e)}")
    
    async def get_system_metrics(self) -> ServiceResult[Dict[str, Any]]:
        """
        Get system resource metrics.
        
        Returns:
            ServiceResult with system metrics
        """
        try:
            # CPU metrics
            cpu_percent = psutil.cpu_percent(interval=0.1)
            cpu_count = psutil.cpu_count()
            
            # Memory metrics
            memory = psutil.virtual_memory()
            memory_dict = {
                "total": memory.total,
                "available": memory.available,
                "percent": memory.percent,
                "used": memory.used,
                "free": memory.free
            }
            
            # Disk metrics
            disk = psutil.disk_usage('/')
            disk_dict = {
                "total": disk.total,
                "used": disk.used,
                "free": disk.free,
                "percent": disk.percent
            }
            
            # Process metrics
            process = psutil.Process()
            process_dict = {
                "cpu_percent": process.cpu_percent(),
                "memory_percent": process.memory_percent(),
                "num_threads": process.num_threads(),
                "num_fds": process.num_fds() if hasattr(process, 'num_fds') else None
            }
            
            # Uptime
            uptime = (datetime.now() - SERVICE_START_TIME).total_seconds()
            
            return ServiceResult.success_result(
                data={
                    "cpu": {
                        "percent": cpu_percent,
                        "count": cpu_count
                    },
                    "memory": memory_dict,
                    "disk": disk_dict,
                    "process": process_dict,
                    "uptime_seconds": uptime
                }
            )
        except Exception as e:
            logger.error(f"Failed to get system metrics: {e}")
            return ServiceResult.error_result(f"Failed to get metrics: {str(e)}")
    
    async def get_detailed_health(self, include_metrics: bool = False) -> ServiceResult[Dict[str, Any]]:
        """
        Get detailed health information including all components.
        
        Args:
            include_metrics: Whether to include system metrics
            
        Returns:
            ServiceResult with detailed health information
        """
        try:
            # Basic health
            basic_result = await self.check_basic_health()
            if not basic_result.success:
                return basic_result
            
            health_data = basic_result.data
            
            # Component checks
            components = {}
            
            # Database
            db_result = await self.check_database_health()
            components["database"] = {
                "status": "healthy" if db_result.success else "unhealthy",
                "details": db_result.data if db_result.success else db_result.errors
            }
            
            # Add other components as needed
            # Redis, Storage, etc.
            
            health_data["components"] = components
            
            # System metrics if requested
            if include_metrics:
                metrics_result = await self.get_system_metrics()
                if metrics_result.success:
                    health_data["metrics"] = metrics_result.data
            
            # Overall status
            all_healthy = all(
                comp.get("status") == "healthy" 
                for comp in components.values()
            )
            health_data["status"] = "healthy" if all_healthy else "degraded"
            
            return ServiceResult.success_result(
                message="Success",
                data=health_data)
            
        except Exception as e:
            logger.error(f"Failed to get detailed health: {e}")
            return ServiceResult.error_result(f"Health check failed: {str(e)}")
    
    async def get_repository_stats(self) -> ServiceResult[Dict[str, Any]]:
        """
        Get statistics from repositories for monitoring.
        
        Returns:
            ServiceResult with repository statistics
        """
        try:
            stats = {}
            
            # Get counts from repositories
            try:
                account_count = await self._account_repo.count()
                stats["accounts"] = account_count
            except Exception as e:
                logger.warning(f"Failed to get account count: {e}")
                stats["accounts"] = -1
            
            try:
                user_count = await self._user_repo.count()
                stats["users"] = user_count
            except Exception as e:
                logger.warning(f"Failed to get user count: {e}")
                stats["users"] = -1
            
            try:
                workspace_count = await self._workspace_repo.count()
                stats["workspaces"] = workspace_count
            except Exception as e:
                logger.warning(f"Failed to get workspace count: {e}")
                stats["workspaces"] = -1
            
            return ServiceResult.success_result(
                message="Success",
                data=stats)
            
        except Exception as e:
            logger.error(f"Failed to get repository stats: {e}")
            return ServiceResult.error_result(f"Failed to get stats: {str(e)}")
    
    async def run_readiness_check(self) -> ServiceResult[Dict[str, Any]]:
        """
        Run readiness check for Kubernetes/deployment.
        
        Returns:
            ServiceResult indicating if service is ready
        """
        try:
            # Check database
            db_result = await self.check_database_health()
            if not db_result.success:
                return ServiceResult.error_result(
                    message="Service not ready: Database unavailable",
                    errors={"database": "unavailable"}
                )
            
            # Check other critical dependencies
            # Add checks as needed
            
            return ServiceResult.success_result(
                data={
                    "ready": True,
                    "timestamp": datetime.utcnow().isoformat()
                }
            )
        except Exception as e:
            logger.error(f"Readiness check failed: {e}")
            return ServiceResult.error_result(
                message="Service not ready",
                errors={"error": str(e)}
            )
    
    async def run_liveness_check(self) -> ServiceResult[Dict[str, Any]]:
        """
        Run liveness check for Kubernetes/deployment.
        
        Returns:
            ServiceResult indicating if service is alive
        """
        try:
            # Basic check - can we respond?
            return ServiceResult.success_result(
                data={
                    "alive": True,
                    "timestamp": datetime.utcnow().isoformat()
                }
            )
        except Exception as e:
            logger.error(f"Liveness check failed: {e}")
            return ServiceResult.error_result(
                message="Service not alive",
                errors={"error": str(e)}
            )
    
    async def _check_redis_health(self) -> ServiceResult[Dict[str, Any]]:
        """Check Redis connectivity if configured."""
        # Implement Redis health check if using Redis
        return ServiceResult.success_result(
            data={"status": "not_configured"}
        )
    
    async def _check_storage_health(self) -> ServiceResult[Dict[str, Any]]:
        """Check storage system health."""
        try:
            # Check disk space
            disk = psutil.disk_usage('/')
            
            # Warning if less than 10% free
            status = "healthy"
            if disk.percent > 90:
                status = "warning"
            elif disk.percent > 95:
                status = "critical"
            
            return ServiceResult.success_result(
                data={
                    "status": status,
                    "disk_usage_percent": disk.percent,
                    "free_bytes": disk.free
                }
            )
        except Exception as e:
            return ServiceResult.error_result(f"Storage check failed: {str(e)}")