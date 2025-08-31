"""
Simple caching and metrics mixin for repositories.
Production-ready with minimal complexity.
"""

import time
import logging
from typing import Any, Dict, List, Optional, Tuple
from datetime import datetime, timedelta
import hashlib
import json

class CacheMixin:
    """
    Mixin to add simple caching and metrics to repositories.
    
    Usage:
        class MyRepository(BaseRepository[MyModel], CacheMixin):
            def __init__(self, session):
                super().__init__(MyModel, session)
                CacheMixin.__init__(self)
    """
    
    def __init__(self, cache_ttl: int = 300, enable_metrics: bool = True):
        """
        Initialize cache mixin.
        
        Args:
            cache_ttl: Time-to-live for cache entries in seconds (default: 5 minutes)
            enable_metrics: Whether to track query metrics
        """
        self._cache: Dict[str, Tuple[Any, float]] = {}
        self._cache_ttl = cache_ttl
        self._enable_metrics = enable_metrics
        self._query_count = 0
        self._cache_hits = 0
        self._cache_misses = 0
        self._slow_queries: List[Any]= []
        
    def _make_cache_key(self, prefix: str, *args: Any, **kwargs: Any) -> str:
        """Generate a cache key from prefix and arguments."""
        key_data = {
            "prefix": prefix,
            "args": args,
            "kwargs": kwargs
        }
        key_str = json.dumps(key_data, sort_keys=True, default=str)
        return hashlib.md5(key_str.encode()).hexdigest()
    
    def _get_cached(self, key: str) -> Optional[Any]:
        """Get value from cache if not expired."""
        if key in self._cache:
            value, timestamp = self._cache[key]
            if time.time() - timestamp < self._cache_ttl:
                self._cache_hits += 1
                return value
            else:
                # Remove expired entry
                del self._cache[key]
        
        self._cache_misses += 1
        return None
    
    def _set_cached(self, key: str, value: Any) -> None:
        """Set value in cache with current timestamp."""
        self._cache[key] = (value, time.time())
    
    def _invalidate_cache(self, pattern: Optional[str] = None) -> int:
        """
        Invalidate cache entries.
        
        Args:
            pattern: Optional string pattern to match keys (e.g., contains entity ID)
        
        Returns:
            Number of entries invalidated
        """
        if pattern is None:
            # Clear all
            count = len(self._cache)
            self._cache.clear()
            return count
        
        # Clear matching keys
        keys_to_delete = [k for k in self._cache.keys() if pattern in k]
        for key in keys_to_delete:
            del self._cache[key]
        return len(keys_to_delete)
    
    def _track_query_time(self, operation: str, start_time: float, threshold_ms: float = 100) -> None:
        """
        Track query execution time and log slow queries.
        
        Args:
            operation: Name of the operation
            start_time: Query start time from time.time()
            threshold_ms: Threshold in milliseconds to consider query slow
        """
        if not self._enable_metrics:
            return
            
        elapsed_ms = (time.time() - start_time) * 1000
        self._query_count += 1
        
        if elapsed_ms > threshold_ms:
            # Track slow query
            slow_query = {
                "operation": operation,
                "elapsed_ms": round(elapsed_ms, 2),
                "timestamp": datetime.now().isoformat(),
                "model": getattr(self, '_model_name', 'unknown')
            }
            self._slow_queries.append(slow_query)
            
            # Keep only last 100 slow queries
            if len(self._slow_queries) > 100:
                self._slow_queries = self._slow_queries[-100:]
            
            # Log warning
            if hasattr(self, 'logger'):
                self.logger.warning(f"Slow query: {operation} took {elapsed_ms:.2f}ms")
    
    def get_cache_stats(self) -> Dict[str, Any]:
        """Get cache and query statistics."""
        hit_rate = 0
        if (self._cache_hits + self._cache_misses) > 0:
            hit_rate = float(self._cache_hits) / (self._cache_hits + self._cache_misses) * 100
        
        return {
            "cache_entries": len(self._cache),
            "cache_ttl_seconds": self._cache_ttl,
            "cache_hits": self._cache_hits,
            "cache_misses": self._cache_misses,
            "cache_hit_rate": round(hit_rate, 2),
            "total_queries": self._query_count,
            "slow_queries_count": len(self._slow_queries),
            "recent_slow_queries": self._slow_queries[-10:]  # Last 10
        }
    
    def reset_stats(self) -> None:
        """Reset all statistics counters."""
        self._query_count = 0
        self._cache_hits = 0
        self._cache_misses = 0
        self._slow_queries = []