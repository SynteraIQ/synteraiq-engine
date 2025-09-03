"""
Base Redis Client

High-performance, production-ready Redis client with:
- Connection pooling
- Automatic retry logic
- Comprehensive error handling
- Performance monitoring
- Graceful degradation
"""

import asyncio
import json
import pickle
import gzip
from typing import Any, Dict, List, Optional, Union, TypeVar, Callable
from datetime import datetime, timedelta
import logging
from contextlib import asynccontextmanager
from functools import wraps

import redis.asyncio as redis
from redis.asyncio import ConnectionPool, Redis
from pydantic import BaseModel

from .config import RedisConfig, RedisKeyConfig, get_redis_config, get_key_config
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)

T = TypeVar('T')


class RedisStats(BaseModel):
    """Redis operation statistics"""
    hits: int = 0
    misses: int = 0
    sets: int = 0
    deletes: int = 0
    errors: int = 0
    retries: int = 0
    
    @property
    def hit_rate(self) -> float:
        """Calculate hit rate percentage"""
        total = self.hits + self.misses
        return (self.hits / total * 100) if total > 0 else 0.0
    
    @property
    def total_operations(self) -> int:
        """Total number of operations"""
        return self.hits + self.misses + self.sets + self.deletes


class BaseRedisClient:
    """
    Base Redis client with advanced features
    
    This client provides:
    - Automatic connection management
    - Intelligent serialization/deserialization
    - Performance monitoring
    - Error handling with retry logic
    - Compression for large values
    - Health monitoring
    """
    
    def __init__(self, config: Optional[RedisConfig] = None):
        self.config = config or get_redis_config()
        self.key_config = get_key_config()
        self.pool: Optional[ConnectionPool] = None
        self.redis: Optional[Redis] = None
        self.stats = RedisStats()
        self._initialized = False
        self._lock = asyncio.Lock()
        
    async def initialize(self) -> bool:
        """
        Initialize Redis connection
        
        Returns:
            True if successful, False otherwise
        """
        if self._initialized:
            return True
            
        async with self._lock:
            if self._initialized:  # Double-check locking
                return True
                
            try:
                # Create connection pool
                self.pool = ConnectionPool.from_url(
                    self.config.url,
                    max_connections=self.config.max_connections,
                    socket_timeout=self.config.socket_timeout,
                    socket_connect_timeout=self.config.socket_connect_timeout,
                    decode_responses=False  # We handle encoding ourselves
                )
                
                self.redis = Redis(connection_pool=self.pool)
                
                # Test connection
                await self.redis.ping()
                
                self._initialized = True
                logger.info("Redis client initialized successfully", extra={
                    "redis_url": self.config.url,
                    "max_connections": self.config.max_connections
                })
                
                return True
                
            except Exception as e:
                logger.error(f"Failed to initialize Redis client: {e}")
                await self._cleanup()
                return False
    
    async def close(self) -> None:
        """Close Redis connections"""
        async with self._lock:
            await self._cleanup()
            self._initialized = False
            logger.info("Redis client closed")
    
    async def _cleanup(self) -> None:
        """Internal cleanup method"""
        try:
            if self.redis:
                await self.redis.close()
                self.redis = None
            if self.pool:
                await self.pool.disconnect()
                self.pool = None
        except Exception as e:
            logger.error(f"Error during Redis cleanup: {e}")
    
    def _ensure_initialized(self) -> bool:
        """Check if Redis is initialized"""
        if not self._initialized or not self.redis:
            logger.warning("Redis client not initialized")
            return False
        return True
    
    def _should_compress(self, data: bytes) -> bool:
        """Check if data should be compressed"""
        return len(data) > self.config.compress_threshold
    
    def _serialize(self, value: Any) -> bytes:
        """
        Serialize value for Redis storage
        
        Uses JSON for simple types, pickle for complex objects,
        with optional compression for large values.
        """
        try:
            # Try JSON first (faster and more portable)
            if isinstance(value, (str, int, float, bool, type(None))):
                data = json.dumps(value).encode(self.config.encoding)
            elif isinstance(value, (dict, list, tuple)):
                data = json.dumps(value, default=str).encode(self.config.encoding)
            else:
                # Use pickle for complex objects
                data = pickle.dumps(value)
            
            # Compress if data is large
            if self._should_compress(data):
                data = gzip.compress(data)
                # Add compression marker
                data = b'GZIP:' + data
            
            return data
            
        except Exception as e:
            logger.error(f"Serialization error: {e}")
            raise
    
    def _deserialize(self, data: bytes) -> Any:
        """
        Deserialize data from Redis
        
        Handles decompression and multiple serialization formats.
        """
        try:
            # Check for compression marker
            if data.startswith(b'GZIP:'):
                data = gzip.decompress(data[5:])
            
            # Try JSON first
            try:
                return json.loads(data.decode(self.config.encoding))
            except (json.JSONDecodeError, UnicodeDecodeError):
                # Fall back to pickle
                return pickle.loads(data)
                
        except Exception as e:
            logger.error(f"Deserialization error: {e}")
            raise
    
    async def _execute_with_retry(self, operation: Callable, *args, **kwargs) -> Any:
        """
        Execute Redis operation with retry logic
        
        Args:
            operation: Redis operation to execute
            *args, **kwargs: Operation arguments
            
        Returns:
            Operation result
        """
        last_error = None
        
        for attempt in range(self.config.retry_attempts):
            try:
                return await operation(*args, **kwargs)
                
            except (redis.ConnectionError, redis.TimeoutError) as e:
                last_error = e
                self.stats.retries += 1
                
                if attempt < self.config.retry_attempts - 1:
                    wait_time = self.config.retry_delay * (2 ** attempt)
                    logger.warning(f"Redis operation failed, retrying in {wait_time}s: {e}")
                    await asyncio.sleep(wait_time)
                    continue
                else:
                    break
                    
            except Exception as e:
                # Don't retry for non-connection errors
                last_error = e
                break
        
        # All retries failed
        self.stats.errors += 1
        logger.error(f"Redis operation failed after {self.config.retry_attempts} attempts: {last_error}")
        raise last_error
    
    async def get(self, key: str) -> Optional[Any]:
        """
        Get value from Redis
        
        Args:
            key: Redis key
            
        Returns:
            Deserialized value or None if not found
        """
        if not self._ensure_initialized():
            return None
            
        try:
            data = await self._execute_with_retry(self.redis.get, key)
            
            if data is None:
                self.stats.misses += 1
                return None
                
            self.stats.hits += 1
            return self._deserialize(data)
            
        except Exception as e:
            logger.error(f"Get operation failed for key {key}: {e}")
            self.stats.errors += 1
            return None
    
    async def set(
        self,
        key: str,
        value: Any,
        ttl: Optional[int] = None,
        nx: bool = False,
        xx: bool = False
    ) -> bool:
        """
        Set value in Redis
        
        Args:
            key: Redis key
            value: Value to store
            ttl: Time to live in seconds
            nx: Only set if key doesn't exist
            xx: Only set if key exists
            
        Returns:
            True if successful
        """
        if not self._ensure_initialized():
            return False
            
        try:
            data = self._serialize(value)
            ttl = ttl or self.config.default_ttl
            
            result = await self._execute_with_retry(
                self.redis.set,
                key, data, ex=ttl, nx=nx, xx=xx
            )
            
            if result:
                self.stats.sets += 1
                return True
            else:
                return False
                
        except Exception as e:
            logger.error(f"Set operation failed for key {key}: {e}")
            self.stats.errors += 1
            return False
    
    async def delete(self, *keys: str) -> int:
        """
        Delete keys from Redis
        
        Args:
            *keys: Keys to delete
            
        Returns:
            Number of keys deleted
        """
        if not self._ensure_initialized() or not keys:
            return 0
            
        try:
            count = await self._execute_with_retry(self.redis.delete, *keys)
            self.stats.deletes += count
            return count
            
        except Exception as e:
            logger.error(f"Delete operation failed for keys {keys}: {e}")
            self.stats.errors += 1
            return 0
    
    async def exists(self, *keys: str) -> int:
        """
        Check if keys exist
        
        Args:
            *keys: Keys to check
            
        Returns:
            Number of existing keys
        """
        if not self._ensure_initialized() or not keys:
            return 0
            
        try:
            return await self._execute_with_retry(self.redis.exists, *keys)
        except Exception as e:
            logger.error(f"Exists operation failed for keys {keys}: {e}")
            self.stats.errors += 1
            return 0
    
    async def expire(self, key: str, ttl: int) -> bool:
        """
        Set TTL for key
        
        Args:
            key: Redis key
            ttl: Time to live in seconds
            
        Returns:
            True if successful
        """
        if not self._ensure_initialized():
            return False
            
        try:
            return await self._execute_with_retry(self.redis.expire, key, ttl)
        except Exception as e:
            logger.error(f"Expire operation failed for key {key}: {e}")
            self.stats.errors += 1
            return False
    
    async def ttl(self, key: str) -> int:
        """
        Get remaining TTL for key
        
        Args:
            key: Redis key
            
        Returns:
            TTL in seconds (-1 if no expiry, -2 if key doesn't exist)
        """
        if not self._ensure_initialized():
            return -2
            
        try:
            return await self._execute_with_retry(self.redis.ttl, key)
        except Exception as e:
            logger.error(f"TTL operation failed for key {key}: {e}")
            self.stats.errors += 1
            return -2
    
    async def keys(self, pattern: str) -> List[str]:
        """
        Find keys matching pattern
        
        Args:
            pattern: Key pattern (use with caution in production)
            
        Returns:
            List of matching keys
        """
        if not self._ensure_initialized():
            return []
            
        try:
            keys = await self._execute_with_retry(self.redis.keys, pattern)
            return [key.decode(self.config.encoding) for key in keys]
        except Exception as e:
            logger.error(f"Keys operation failed for pattern {pattern}: {e}")
            self.stats.errors += 1
            return []
    
    async def scan_keys(self, pattern: str, count: int = 100) -> List[str]:
        """
        Scan keys matching pattern (safer than KEYS for production)
        
        Args:
            pattern: Key pattern
            count: Number of keys to return per iteration
            
        Returns:
            List of matching keys
        """
        if not self._ensure_initialized():
            return []
            
        try:
            keys = []
            cursor = 0
            
            while True:
                cursor, batch = await self._execute_with_retry(
                    self.redis.scan, cursor, match=pattern, count=count
                )
                keys.extend(key.decode(self.config.encoding) for key in batch)
                
                if cursor == 0:
                    break
                    
            return keys
            
        except Exception as e:
            logger.error(f"Scan operation failed for pattern {pattern}: {e}")
            self.stats.errors += 1
            return []
    
    async def mget(self, keys: List[str]) -> Dict[str, Any]:
        """
        Get multiple values
        
        Args:
            keys: List of keys to retrieve
            
        Returns:
            Dictionary mapping keys to values
        """
        if not self._ensure_initialized() or not keys:
            return {}
            
        try:
            values = await self._execute_with_retry(self.redis.mget, keys)
            result = {}
            
            for key, value in zip(keys, values):
                if value is not None:
                    try:
                        result[key] = self._deserialize(value)
                        self.stats.hits += 1
                    except Exception as e:
                        logger.error(f"Failed to deserialize value for key {key}: {e}")
                        self.stats.errors += 1
                else:
                    self.stats.misses += 1
            
            return result
            
        except Exception as e:
            logger.error(f"Mget operation failed: {e}")
            self.stats.errors += 1
            return {}
    
    async def mset(self, mapping: Dict[str, Any], ttl: Optional[int] = None) -> bool:
        """
        Set multiple values
        
        Args:
            mapping: Dictionary of key-value pairs
            ttl: Time to live in seconds
            
        Returns:
            True if successful
        """
        if not self._ensure_initialized() or not mapping:
            return True
            
        try:
            # Serialize all values
            serialized_mapping = {}
            for key, value in mapping.items():
                try:
                    serialized_mapping[key] = self._serialize(value)
                except Exception as e:
                    logger.error(f"Failed to serialize value for key {key}: {e}")
                    continue
            
            if not serialized_mapping:
                return False
            
            # Use pipeline for atomic operation
            async with self.redis.pipeline() as pipe:
                await pipe.mset(serialized_mapping)
                
                # Set TTL for each key if specified
                if ttl:
                    for key in serialized_mapping.keys():
                        await pipe.expire(key, ttl or self.config.default_ttl)
                
                await pipe.execute()
            
            self.stats.sets += len(serialized_mapping)
            return True
            
        except Exception as e:
            logger.error(f"Mset operation failed: {e}")
            self.stats.errors += 1
            return False
    
    async def increment(self, key: str, amount: int = 1) -> int:
        """
        Increment counter
        
        Args:
            key: Counter key
            amount: Increment amount
            
        Returns:
            New counter value
        """
        if not self._ensure_initialized():
            return 0
            
        try:
            return await self._execute_with_retry(self.redis.incrby, key, amount)
        except Exception as e:
            logger.error(f"Increment operation failed for key {key}: {e}")
            self.stats.errors += 1
            return 0
    
    async def health_check(self) -> Dict[str, Any]:
        """
        Perform comprehensive health check
        
        Returns:
            Health status information
        """
        health_info = {
            "healthy": False,
            "initialized": self._initialized,
            "timestamp": datetime.utcnow().isoformat(),
            "stats": self.stats.dict(),
            "config": {
                "url": self.config.url,
                "max_connections": self.config.max_connections,
                "enabled": self.config.enabled
            }
        }
        
        if not self._ensure_initialized():
            health_info["error"] = "Redis client not initialized"
            return health_info
        
        try:
            # Test basic operations
            test_key = f"{self.key_config.health_prefix}:test"
            test_value = {"timestamp": datetime.utcnow().isoformat()}
            
            # Test set, get, delete
            await self.set(test_key, test_value, ttl=60)
            retrieved = await self.get(test_key)
            await self.delete(test_key)
            
            if retrieved == test_value:
                health_info["healthy"] = True
            else:
                health_info["error"] = "Data integrity test failed"
            
            # Add Redis server info
            info = await self.redis.info()
            health_info["server_info"] = {
                "redis_version": info.get("redis_version"),
                "used_memory_human": info.get("used_memory_human"),
                "connected_clients": info.get("connected_clients"),
                "keyspace_hits": info.get("keyspace_hits", 0),
                "keyspace_misses": info.get("keyspace_misses", 0)
            }
            
        except Exception as e:
            health_info["error"] = str(e)
            logger.error(f"Redis health check failed: {e}")
        
        return health_info
    
    def get_stats(self) -> Dict[str, Any]:
        """Get client statistics"""
        return {
            "stats": self.stats.dict(),
            "initialized": self._initialized,
            "config": {
                "enabled": self.config.enabled,
                "max_connections": self.config.max_connections,
                "retry_attempts": self.config.retry_attempts
            }
        }
    
    @asynccontextmanager
    async def transaction(self):
        """
        Redis transaction context manager
        
        Usage:
            async with client.transaction() as pipe:
                await pipe.set("key1", "value1")
                await pipe.set("key2", "value2")
                results = await pipe.execute()
        """
        if not self._ensure_initialized():
            raise RuntimeError("Redis client not initialized")
            
        async with self.redis.pipeline(transaction=True) as pipe:
            yield pipe


# Export main components
__all__ = ["BaseRedisClient", "RedisStats", "RedisConfig"]
