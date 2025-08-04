"""
Production-Ready Caching Service for Auto-Fill System

Provides intelligent caching with TTL, invalidation, and performance optimization
for auto-fill suggestions, file processing results, and organizational context.
"""

import logging
import json
import hashlib
from typing import Any, Dict, List, Optional, Union
from datetime import datetime, timedelta
from dataclasses import dataclass, asdict
import asyncio
from enum import Enum

import redis.asyncio as redis
from redis.exceptions import RedisError
import pickle
import zlib

logger = logging.getLogger(__name__)


class CacheStrategy(Enum):
    """Cache invalidation strategies"""
    TTL_ONLY = "ttl_only"              # Time-based expiration only
    LRU = "lru"                        # Least Recently Used
    WRITE_THROUGH = "write_through"    # Update cache on write
    WRITE_BEHIND = "write_behind"      # Async cache updates


@dataclass 
class CacheEntry:
    """Cache entry with metadata"""
    key: str
    value: Any
    created_at: datetime
    accessed_at: datetime
    access_count: int
    ttl_seconds: int
    tags: List[str]
    size_bytes: int
    
    def is_expired(self) -> bool:
        """Check if cache entry has expired"""
        if self.ttl_seconds <= 0:
            return False
        return datetime.now() > self.created_at + timedelta(seconds=self.ttl_seconds)
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class CacheManager:
    """
    Production-ready cache manager with Redis backend and intelligent strategies
    """
    
    def __init__(
        self,
        redis_url: str = "redis://localhost:6379",
        default_ttl: int = 3600,  # 1 hour
        max_memory_mb: int = 512,
        compression_threshold: int = 1024,  # Compress values > 1KB
        key_prefix: str = "autofill"
    ):
        self.redis_url = redis_url
        self.default_ttl = default_ttl
        self.max_memory_mb = max_memory_mb
        self.compression_threshold = compression_threshold
        self.key_prefix = key_prefix
        
        self._redis: Optional[redis.Redis] = None
        self._local_cache: Dict[str, CacheEntry] = {}
        self._stats = {
            'hits': 0,
            'misses': 0,
            'sets': 0,
            'deletes': 0,
            'memory_usage': 0
        }
    
    async def init_redis(self):
        """Initialize Redis connection"""
        try:
            self._redis = redis.from_url(self.redis_url)
            await self._redis.ping()
            logger.info("Redis cache connection established")
        except Exception as e:
            logger.warning(f"Redis connection failed, using local cache only: {e}")
            self._redis = None
    
    def _make_key(self, namespace: str, key: str) -> str:
        """Create namespaced cache key"""
        return f"{self.key_prefix}:{namespace}:{key}"
    
    def _hash_complex_key(self, data: Dict[str, Any]) -> str:
        """Generate hash for complex cache keys"""
        serialized = json.dumps(data, sort_keys=True, default=str)
        return hashlib.sha256(serialized.encode()).hexdigest()[:16]
    
    async def get(
        self, 
        namespace: str, 
        key: str, 
        default: Any = None
    ) -> Any:
        """
        Get value from cache with fallback chain: Redis -> Local -> Default
        """
        cache_key = self._make_key(namespace, key)
        
        try:
            # Try Redis first
            if self._redis:
                value = await self._get_from_redis(cache_key)
                if value is not None:
                    self._stats['hits'] += 1
                    return value
            
            # Try local cache
            if cache_key in self._local_cache:
                entry = self._local_cache[cache_key]
                if not entry.is_expired():
                    entry.accessed_at = datetime.now()
                    entry.access_count += 1
                    self._stats['hits'] += 1
                    return entry.value
                else:
                    # Remove expired entry
                    del self._local_cache[cache_key]
            
            self._stats['misses'] += 1
            return default
            
        except Exception as e:
            logger.error(f"Cache get error for key {cache_key}: {e}")
            self._stats['misses'] += 1
            return default
    
    async def set(
        self,
        namespace: str,
        key: str,
        value: Any,
        ttl: Optional[int] = None,
        tags: Optional[List[str]] = None,
        strategy: CacheStrategy = CacheStrategy.TTL_ONLY
    ) -> bool:
        """
        Set value in cache with intelligent storage strategy
        """
        cache_key = self._make_key(namespace, key)
        ttl = ttl or self.default_ttl
        tags = tags or []
        
        try:
            # Serialize and optionally compress value
            serialized_value = self._serialize_value(value)
            compressed_value = self._compress_if_needed(serialized_value)
            
            # Store in Redis if available
            if self._redis:
                success = await self._set_in_redis(
                    cache_key, compressed_value, ttl, tags
                )
                if success:
                    self._stats['sets'] += 1
                    return True
            
            # Store in local cache as fallback
            entry = CacheEntry(
                key=cache_key,
                value=value,
                created_at=datetime.now(),
                accessed_at=datetime.now(),
                access_count=1,
                ttl_seconds=ttl,
                tags=tags,
                size_bytes=len(serialized_value)
            )
            
            self._local_cache[cache_key] = entry
            self._cleanup_local_cache()
            self._stats['sets'] += 1
            return True
            
        except Exception as e:
            logger.error(f"Cache set error for key {cache_key}: {e}")
            return False
    
    async def delete(
        self, 
        namespace: str, 
        key: str
    ) -> bool:
        """Delete value from cache"""
        cache_key = self._make_key(namespace, key)
        
        try:
            success = False
            
            # Delete from Redis
            if self._redis:
                result = await self._redis.delete(cache_key)
                success = result > 0
            
            # Delete from local cache
            if cache_key in self._local_cache:
                del self._local_cache[cache_key]
                success = True
            
            if success:
                self._stats['deletes'] += 1
            
            return success
            
        except Exception as e:
            logger.error(f"Cache delete error for key {cache_key}: {e}")
            return False
    
    async def delete_by_tags(
        self, 
        tags: List[str]
    ) -> int:
        """Delete all cache entries with specified tags"""
        deleted_count = 0
        
        try:
            # Redis tag-based deletion
            if self._redis:
                for tag in tags:
                    pattern = f"{self.key_prefix}:*:{tag}:*"
                    keys = await self._redis.keys(pattern)
                    if keys:
                        deleted = await self._redis.delete(*keys)
                        deleted_count += deleted
            
            # Local cache tag-based deletion
            keys_to_delete = []
            for cache_key, entry in self._local_cache.items():
                if any(tag in entry.tags for tag in tags):
                    keys_to_delete.append(cache_key)
            
            for key in keys_to_delete:
                del self._local_cache[key]
                deleted_count += 1
            
            return deleted_count
            
        except Exception as e:
            logger.error(f"Cache delete by tags error: {e}")
            return 0
    
    async def get_autofill_suggestions(
        self, 
        user_input: str,
        context_hash: str,
        organization_id: str
    ) -> Optional[Dict[str, Any]]:
        """Get cached auto-fill suggestions"""
        key = f"suggestions:{organization_id}:{self._hash_complex_key({'input': user_input, 'context': context_hash})}"
        return await self.get("autofill", key)
    
    async def cache_autofill_suggestions(
        self,
        user_input: str,
        context_hash: str, 
        organization_id: str,
        suggestions: Dict[str, Any],
        confidence: float
    ) -> bool:
        """Cache auto-fill suggestions with confidence-based TTL"""
        key = f"suggestions:{organization_id}:{self._hash_complex_key({'input': user_input, 'context': context_hash})}"
        
        # Adjust TTL based on confidence
        if confidence >= 0.8:
            ttl = 24 * 3600  # 24 hours for high confidence
        elif confidence >= 0.6:
            ttl = 6 * 3600   # 6 hours for medium confidence
        else:
            ttl = 1 * 3600   # 1 hour for low confidence
        
        tags = [f"org:{organization_id}", "autofill", f"confidence:{int(confidence*10)}"]
        return await self.set("autofill", key, suggestions, ttl, tags)
    
    async def get_file_processing_result(
        self, 
        file_hash: str
    ) -> Optional[Dict[str, Any]]:
        """Get cached file processing result"""
        return await self.get("file_processing", file_hash)
    
    async def cache_file_processing_result(
        self,
        file_hash: str,
        result: Dict[str, Any],
        processing_confidence: float
    ) -> bool:
        """Cache file processing result"""
        # Longer TTL for high-confidence file processing
        ttl = 7 * 24 * 3600 if processing_confidence >= 0.8 else 24 * 3600
        tags = ["file_processing", f"confidence:{int(processing_confidence*10)}"]
        return await self.set("file_processing", file_hash, result, ttl, tags)
    
    async def get_organizational_context(
        self, 
        organization_id: str
    ) -> Optional[Dict[str, Any]]:
        """Get cached organizational context"""
        return await self.get("org_context", organization_id)
    
    async def cache_organizational_context(
        self,
        organization_id: str,
        context: Dict[str, Any]
    ) -> bool:
        """Cache organizational context with long TTL"""
        ttl = 24 * 3600  # 24 hours
        tags = [f"org:{organization_id}", "context"]
        return await self.set("org_context", organization_id, context, ttl, tags)
    
    async def invalidate_organization_cache(
        self, 
        organization_id: str
    ) -> int:
        """Invalidate all cache entries for an organization"""
        return await self.delete_by_tags([f"org:{organization_id}"])
    
    async def _get_from_redis(self, key: str) -> Any:
        """Get value from Redis with decompression and deserialization"""
        if not self._redis:
            return None
        
        try:
            value = await self._redis.get(key)
            if value is None:
                return None
            
            # Decompress if needed
            decompressed = self._decompress_if_needed(value)
            
            # Deserialize
            return self._deserialize_value(decompressed)
            
        except RedisError as e:
            logger.error(f"Redis get error: {e}")
            return None
    
    async def _set_in_redis(
        self, 
        key: str, 
        value: bytes, 
        ttl: int,
        tags: List[str]
    ) -> bool:
        """Set value in Redis with TTL"""
        if not self._redis:
            return False
        
        try:
            await self._redis.setex(key, ttl, value)
            
            # Store tags for tag-based invalidation
            if tags:
                tag_key = f"{key}:tags"
                await self._redis.setex(tag_key, ttl, json.dumps(tags))
            
            return True
            
        except RedisError as e:
            logger.error(f"Redis set error: {e}")
            return False
    
    def _serialize_value(self, value: Any) -> bytes:
        """Serialize value using pickle"""
        return pickle.dumps(value)
    
    def _deserialize_value(self, data: bytes) -> Any:
        """Deserialize value using pickle"""
        return pickle.loads(data)
    
    def _compress_if_needed(self, data: bytes) -> bytes:
        """Compress data if it exceeds threshold"""
        if len(data) > self.compression_threshold:
            return zlib.compress(data)
        return data
    
    def _decompress_if_needed(self, data: bytes) -> bytes:
        """Decompress data if it was compressed"""
        try:
            # Try to decompress - if it fails, data wasn't compressed
            return zlib.decompress(data)
        except zlib.error:
            return data
    
    def _cleanup_local_cache(self):
        """Clean up local cache to prevent memory overflow"""
        if len(self._local_cache) < 1000:  # Don't cleanup until we have many entries
            return
        
        # Remove expired entries first
        expired_keys = []
        for key, entry in self._local_cache.items():
            if entry.is_expired():
                expired_keys.append(key)
        
        for key in expired_keys:
            del self._local_cache[key]
        
        # If still too many entries, remove least recently accessed
        if len(self._local_cache) > 800:
            sorted_entries = sorted(
                self._local_cache.items(),
                key=lambda x: x[1].accessed_at
            )
            
            # Remove oldest 20%
            remove_count = len(sorted_entries) // 5
            for key, _ in sorted_entries[:remove_count]:
                del self._local_cache[key]
    
    def get_stats(self) -> Dict[str, Any]:
        """Get cache performance statistics"""
        total_requests = self._stats['hits'] + self._stats['misses']
        hit_rate = self._stats['hits'] / total_requests if total_requests > 0 else 0
        
        return {
            'hits': self._stats['hits'],
            'misses': self._stats['misses'],
            'hit_rate': hit_rate,
            'sets': self._stats['sets'],
            'deletes': self._stats['deletes'],
            'local_cache_size': len(self._local_cache),
            'redis_connected': self._redis is not None
        }
    
    async def clear_all(self) -> bool:
        """Clear all cache entries (use with caution)"""
        try:
            success = True
            
            # Clear Redis
            if self._redis:
                pattern = f"{self.key_prefix}:*"
                keys = await self._redis.keys(pattern)
                if keys:
                    await self._redis.delete(*keys)
            
            # Clear local cache
            self._local_cache.clear()
            
            # Reset stats
            self._stats = {
                'hits': 0,
                'misses': 0,
                'sets': 0,
                'deletes': 0,
                'memory_usage': 0
            }
            
            return success
            
        except Exception as e:
            logger.error(f"Cache clear error: {e}")
            return False


# Global cache manager instance
_cache_manager: Optional[CacheManager] = None


def get_cache_manager() -> CacheManager:
    """Get global cache manager instance"""
    global _cache_manager
    if _cache_manager is None:
        _cache_manager = CacheManager()
        # Initialize Redis connection asynchronously
        asyncio.create_task(_cache_manager.init_redis())
    return _cache_manager