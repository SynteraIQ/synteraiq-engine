"""
Redis Health Service

Comprehensive health monitoring for Redis services with:
- Connection monitoring
- Performance metrics
- Alerting capabilities
- Service status tracking
"""

import asyncio
from typing import Dict, List, Any, Optional
from datetime import datetime, timedelta
from enum import Enum
import logging

from .base_redis_client import BaseRedisClient
from .config import get_redis_config
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class HealthStatus(Enum):
    """Health status levels"""
    HEALTHY = "healthy"
    WARNING = "warning"
    CRITICAL = "critical"
    UNKNOWN = "unknown"


class RedisHealthService:
    """
    Redis health monitoring service
    
    Provides comprehensive health monitoring including:
    - Connection status
    - Performance metrics
    - Memory usage
    - Error rates
    - Latency monitoring
    """
    
    def __init__(self, client: Optional[BaseRedisClient] = None):
        self.client = client or BaseRedisClient()
        self.config = get_redis_config()
        self._health_history: List[Dict[str, Any]] = []
        self._max_history = 100
        
    async def check_health(self, detailed: bool = False) -> Dict[str, Any]:
        """
        Perform comprehensive health check
        
        Args:
            detailed: Whether to include detailed metrics
            
        Returns:
            Health status information
        """
        health_result = {
            "status": HealthStatus.UNKNOWN.value,
            "timestamp": datetime.utcnow().isoformat(),
            "checks": {},
            "summary": {}
        }
        
        try:
            # Basic connectivity check
            connectivity = await self._check_connectivity()
            health_result["checks"]["connectivity"] = connectivity
            
            # Performance check
            performance = await self._check_performance()
            health_result["checks"]["performance"] = performance
            
            # Memory check
            memory = await self._check_memory()
            health_result["checks"]["memory"] = memory
            
            # Error rate check
            error_rate = await self._check_error_rate()
            health_result["checks"]["error_rate"] = error_rate
            
            # Determine overall status
            health_result["status"] = self._determine_overall_status(health_result["checks"])
            
            # Add summary
            health_result["summary"] = self._generate_summary(health_result["checks"])
            
            # Add detailed metrics if requested
            if detailed:
                health_result["detailed_metrics"] = await self._get_detailed_metrics()
            
            # Store in history
            self._add_to_history(health_result)
            
        except Exception as e:
            logger.error(f"Health check failed: {e}")
            health_result["status"] = HealthStatus.CRITICAL.value
            health_result["error"] = str(e)
        
        return health_result
    
    async def _check_connectivity(self) -> Dict[str, Any]:
        """Check Redis connectivity"""
        check_result = {
            "name": "connectivity",
            "status": HealthStatus.UNKNOWN.value,
            "message": "",
            "metrics": {}
        }
        
        try:
            if not self.client._initialized:
                await self.client.initialize()
            
            if not self.client._initialized:
                check_result["status"] = HealthStatus.CRITICAL.value
                check_result["message"] = "Failed to initialize Redis client"
                return check_result
            
            # Test ping
            start_time = datetime.utcnow()
            await self.client.redis.ping()
            ping_time = (datetime.utcnow() - start_time).total_seconds() * 1000
            
            check_result["status"] = HealthStatus.HEALTHY.value
            check_result["message"] = "Redis connectivity OK"
            check_result["metrics"]["ping_time_ms"] = round(ping_time, 2)
            
        except Exception as e:
            check_result["status"] = HealthStatus.CRITICAL.value
            check_result["message"] = f"Connectivity failed: {str(e)}"
            logger.error(f"Redis connectivity check failed: {e}")
        
        return check_result
    
    async def _check_performance(self) -> Dict[str, Any]:
        """Check Redis performance metrics"""
        check_result = {
            "name": "performance",
            "status": HealthStatus.UNKNOWN.value,
            "message": "",
            "metrics": {}
        }
        
        try:
            if not self.client._initialized:
                check_result["status"] = HealthStatus.CRITICAL.value
                check_result["message"] = "Redis client not initialized"
                return check_result
            
            # Test basic operations latency
            test_key = "health:perf_test"
            test_value = {"test": True, "timestamp": datetime.utcnow().isoformat()}
            
            # Measure SET operation
            start_time = datetime.utcnow()
            await self.client.set(test_key, test_value, ttl=60)
            set_time = (datetime.utcnow() - start_time).total_seconds() * 1000
            
            # Measure GET operation
            start_time = datetime.utcnow()
            retrieved = await self.client.get(test_key)
            get_time = (datetime.utcnow() - start_time).total_seconds() * 1000
            
            # Cleanup
            await self.client.delete(test_key)
            
            # Evaluate performance
            check_result["metrics"]["set_latency_ms"] = round(set_time, 2)
            check_result["metrics"]["get_latency_ms"] = round(get_time, 2)
            check_result["metrics"]["data_integrity"] = retrieved == test_value
            
            # Determine status based on latency
            max_latency = max(set_time, get_time)
            if max_latency < 5:  # < 5ms
                check_result["status"] = HealthStatus.HEALTHY.value
                check_result["message"] = "Performance excellent"
            elif max_latency < 20:  # < 20ms
                check_result["status"] = HealthStatus.WARNING.value
                check_result["message"] = "Performance acceptable but slower than optimal"
            else:  # >= 20ms
                check_result["status"] = HealthStatus.CRITICAL.value
                check_result["message"] = "Performance degraded"
            
        except Exception as e:
            check_result["status"] = HealthStatus.CRITICAL.value
            check_result["message"] = f"Performance check failed: {str(e)}"
            logger.error(f"Redis performance check failed: {e}")
        
        return check_result
    
    async def _check_memory(self) -> Dict[str, Any]:
        """Check Redis memory usage"""
        check_result = {
            "name": "memory",
            "status": HealthStatus.UNKNOWN.value,
            "message": "",
            "metrics": {}
        }
        
        try:
            if not self.client._initialized:
                check_result["status"] = HealthStatus.CRITICAL.value
                check_result["message"] = "Redis client not initialized"
                return check_result
            
            # Get memory info
            info = await self.client.redis.info("memory")
            
            used_memory = info.get("used_memory", 0)
            used_memory_rss = info.get("used_memory_rss", 0)
            used_memory_peak = info.get("used_memory_peak", 0)
            maxmemory = info.get("maxmemory", 0)
            
            check_result["metrics"]["used_memory_bytes"] = used_memory
            check_result["metrics"]["used_memory_human"] = info.get("used_memory_human", "0B")
            check_result["metrics"]["used_memory_rss_bytes"] = used_memory_rss
            check_result["metrics"]["used_memory_peak_bytes"] = used_memory_peak
            check_result["metrics"]["maxmemory_bytes"] = maxmemory
            
            # Calculate usage percentage if maxmemory is set
            if maxmemory > 0:
                usage_percent = (used_memory / maxmemory) * 100
                check_result["metrics"]["memory_usage_percent"] = round(usage_percent, 2)
                
                # Determine status based on usage
                if usage_percent < 70:
                    check_result["status"] = HealthStatus.HEALTHY.value
                    check_result["message"] = f"Memory usage normal ({usage_percent:.1f}%)"
                elif usage_percent < 90:
                    check_result["status"] = HealthStatus.WARNING.value
                    check_result["message"] = f"Memory usage high ({usage_percent:.1f}%)"
                else:
                    check_result["status"] = HealthStatus.CRITICAL.value
                    check_result["message"] = f"Memory usage critical ({usage_percent:.1f}%)"
            else:
                check_result["status"] = HealthStatus.HEALTHY.value
                check_result["message"] = "Memory monitoring (no maxmemory limit set)"
            
        except Exception as e:
            check_result["status"] = HealthStatus.CRITICAL.value
            check_result["message"] = f"Memory check failed: {str(e)}"
            logger.error(f"Redis memory check failed: {e}")
        
        return check_result
    
    async def _check_error_rate(self) -> Dict[str, Any]:
        """Check Redis error rates"""
        check_result = {
            "name": "error_rate",
            "status": HealthStatus.UNKNOWN.value,
            "message": "",
            "metrics": {}
        }
        
        try:
            # Get client statistics
            stats = self.client.stats
            
            total_ops = stats.total_operations
            error_count = stats.errors
            
            check_result["metrics"]["total_operations"] = total_ops
            check_result["metrics"]["error_count"] = error_count
            check_result["metrics"]["hit_rate_percent"] = round(stats.hit_rate, 2)
            
            if total_ops > 0:
                error_rate = (error_count / total_ops) * 100
                check_result["metrics"]["error_rate_percent"] = round(error_rate, 2)
                
                # Determine status based on error rate
                if error_rate == 0:
                    check_result["status"] = HealthStatus.HEALTHY.value
                    check_result["message"] = "No errors detected"
                elif error_rate < 1:
                    check_result["status"] = HealthStatus.HEALTHY.value
                    check_result["message"] = f"Low error rate ({error_rate:.2f}%)"
                elif error_rate < 5:
                    check_result["status"] = HealthStatus.WARNING.value
                    check_result["message"] = f"Elevated error rate ({error_rate:.2f}%)"
                else:
                    check_result["status"] = HealthStatus.CRITICAL.value
                    check_result["message"] = f"High error rate ({error_rate:.2f}%)"
            else:
                check_result["status"] = HealthStatus.HEALTHY.value
                check_result["message"] = "No operations recorded yet"
                check_result["metrics"]["error_rate_percent"] = 0
            
        except Exception as e:
            check_result["status"] = HealthStatus.CRITICAL.value
            check_result["message"] = f"Error rate check failed: {str(e)}"
            logger.error(f"Redis error rate check failed: {e}")
        
        return check_result
    
    async def _get_detailed_metrics(self) -> Dict[str, Any]:
        """Get detailed Redis metrics"""
        try:
            if not self.client._initialized:
                return {"error": "Redis client not initialized"}
            
            # Get comprehensive Redis info
            info = await self.client.redis.info()
            
            # Organize metrics by category
            detailed_metrics = {
                "server": {
                    "redis_version": info.get("redis_version"),
                    "uptime_in_seconds": info.get("uptime_in_seconds"),
                    "process_id": info.get("process_id")
                },
                "clients": {
                    "connected_clients": info.get("connected_clients"),
                    "client_recent_max_input_buffer": info.get("client_recent_max_input_buffer"),
                    "client_recent_max_output_buffer": info.get("client_recent_max_output_buffer")
                },
                "memory": {
                    "used_memory": info.get("used_memory"),
                    "used_memory_human": info.get("used_memory_human"),
                    "used_memory_rss": info.get("used_memory_rss"),
                    "used_memory_peak": info.get("used_memory_peak"),
                    "maxmemory": info.get("maxmemory"),
                    "mem_fragmentation_ratio": info.get("mem_fragmentation_ratio")
                },
                "persistence": {
                    "loading": info.get("loading"),
                    "rdb_changes_since_last_save": info.get("rdb_changes_since_last_save"),
                    "rdb_last_save_time": info.get("rdb_last_save_time"),
                    "aof_enabled": info.get("aof_enabled")
                },
                "stats": {
                    "total_connections_received": info.get("total_connections_received"),
                    "total_commands_processed": info.get("total_commands_processed"),
                    "instantaneous_ops_per_sec": info.get("instantaneous_ops_per_sec"),
                    "keyspace_hits": info.get("keyspace_hits"),
                    "keyspace_misses": info.get("keyspace_misses"),
                    "evicted_keys": info.get("evicted_keys"),
                    "expired_keys": info.get("expired_keys")
                },
                "client_stats": self.client.stats.dict()
            }
            
            return detailed_metrics
            
        except Exception as e:
            logger.error(f"Failed to get detailed metrics: {e}")
            return {"error": str(e)}
    
    def _determine_overall_status(self, checks: Dict[str, Any]) -> str:
        """Determine overall health status from individual checks"""
        statuses = [check.get("status", HealthStatus.UNKNOWN.value) for check in checks.values()]
        
        if HealthStatus.CRITICAL.value in statuses:
            return HealthStatus.CRITICAL.value
        elif HealthStatus.WARNING.value in statuses:
            return HealthStatus.WARNING.value
        elif HealthStatus.HEALTHY.value in statuses:
            return HealthStatus.HEALTHY.value
        else:
            return HealthStatus.UNKNOWN.value
    
    def _generate_summary(self, checks: Dict[str, Any]) -> Dict[str, Any]:
        """Generate summary of health checks"""
        summary = {
            "total_checks": len(checks),
            "healthy_checks": 0,
            "warning_checks": 0,
            "critical_checks": 0,
            "issues": []
        }
        
        for check_name, check_data in checks.items():
            status = check_data.get("status", HealthStatus.UNKNOWN.value)
            
            if status == HealthStatus.HEALTHY.value:
                summary["healthy_checks"] += 1
            elif status == HealthStatus.WARNING.value:
                summary["warning_checks"] += 1
                summary["issues"].append({
                    "check": check_name,
                    "level": "warning",
                    "message": check_data.get("message", "Unknown warning")
                })
            elif status == HealthStatus.CRITICAL.value:
                summary["critical_checks"] += 1
                summary["issues"].append({
                    "check": check_name,
                    "level": "critical",
                    "message": check_data.get("message", "Unknown error")
                })
        
        return summary
    
    def _add_to_history(self, health_result: Dict[str, Any]) -> None:
        """Add health check result to history"""
        self._health_history.append({
            "timestamp": health_result["timestamp"],
            "status": health_result["status"],
            "summary": health_result.get("summary", {})
        })
        
        # Maintain history size limit
        if len(self._health_history) > self._max_history:
            self._health_history = self._health_history[-self._max_history:]
    
    def get_health_history(self, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        """
        Get health check history
        
        Args:
            limit: Maximum number of records to return
            
        Returns:
            List of health check records
        """
        if limit:
            return self._health_history[-limit:]
        return self._health_history.copy()
    
    async def get_health_trends(self, hours: int = 24) -> Dict[str, Any]:
        """
        Analyze health trends over time
        
        Args:
            hours: Number of hours to analyze
            
        Returns:
            Health trend analysis
        """
        cutoff_time = datetime.utcnow() - timedelta(hours=hours)
        
        recent_checks = [
            check for check in self._health_history
            if datetime.fromisoformat(check["timestamp"]) > cutoff_time
        ]
        
        if not recent_checks:
            return {"error": "No recent health data available"}
        
        # Calculate trends
        status_counts = {}
        for check in recent_checks:
            status = check["status"]
            status_counts[status] = status_counts.get(status, 0) + 1
        
        total_checks = len(recent_checks)
        trends = {
            "period_hours": hours,
            "total_checks": total_checks,
            "status_distribution": {
                status: {
                    "count": count,
                    "percentage": round((count / total_checks) * 100, 2)
                }
                for status, count in status_counts.items()
            },
            "latest_status": recent_checks[-1]["status"] if recent_checks else "unknown",
            "availability_percentage": round(
                (status_counts.get(HealthStatus.HEALTHY.value, 0) / total_checks) * 100, 2
            ) if total_checks > 0 else 0
        }
        
        return trends


# Export health service
__all__ = ["RedisHealthService", "HealthStatus"]
