"""
Rate Limiting Service for Auto-Fill System

Production-ready rate limiting with Redis backend, multiple algorithms,
and intelligent backoff strategies.
"""

import logging
import asyncio
from typing import Dict, Optional, Tuple
from datetime import datetime, timedelta
from enum import Enum
import json

import redis.asyncio as redis
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)


class RateLimitAlgorithm(Enum):
    """Rate limiting algorithms"""
    FIXED_WINDOW = "fixed_window"
    SLIDING_WINDOW = "sliding_window"
    TOKEN_BUCKET = "token_bucket"
    LEAKY_BUCKET = "leaky_bucket"


class RateLimitResult:
    """Result of rate limit check"""
    def __init__(
        self,
        allowed: bool,
        remaining: int,
        reset_time: datetime,
        retry_after: Optional[int] = None
    ):
        self.allowed = allowed
        self.remaining = remaining
        self.reset_time = reset_time
        self.retry_after = retry_after


class RateLimiter:
    """Production-ready rate limiter with multiple algorithms"""
    
    def __init__(
        self,
        redis_url: str = "redis://localhost:6379",
        key_prefix: str = "rate_limit"
    ):
        self.redis_url = redis_url
        self.key_prefix = key_prefix
        self._redis: Optional[redis.Redis] = None
        self._local_cache: Dict[str, Dict] = {}
        
    async def init_redis(self):
        """Initialize Redis connection"""
        try:
            self._redis = redis.from_url(self.redis_url)
            await self._redis.ping()
            logger.info("Redis rate limiter connection established")
        except Exception as e:
            logger.warning(f"Redis connection failed, using local rate limiting: {e}")
            self._redis = None
    
    async def allow_request(
        self,
        key: str,
        max_requests: int = 100,
        window_minutes: int = 1,
        algorithm: RateLimitAlgorithm = RateLimitAlgorithm.SLIDING_WINDOW
    ) -> bool:
        """Check if request is allowed"""
        result = await self.check_rate_limit(key, max_requests, window_minutes, algorithm)
        return result.allowed
    
    async def check_rate_limit(
        self,
        key: str,
        max_requests: int = 100,
        window_minutes: int = 1,
        algorithm: RateLimitAlgorithm = RateLimitAlgorithm.SLIDING_WINDOW
    ) -> RateLimitResult:
        """Check rate limit and return detailed result"""
        
        cache_key = f"{self.key_prefix}:{key}"
        
        if algorithm == RateLimitAlgorithm.SLIDING_WINDOW:
            return await self._sliding_window_check(cache_key, max_requests, window_minutes)
        elif algorithm == RateLimitAlgorithm.FIXED_WINDOW:
            return await self._fixed_window_check(cache_key, max_requests, window_minutes)
        elif algorithm == RateLimitAlgorithm.TOKEN_BUCKET:
            return await self._token_bucket_check(cache_key, max_requests, window_minutes)
        else:
            return await self._sliding_window_check(cache_key, max_requests, window_minutes)
    
    async def _sliding_window_check(
        self,
        key: str,
        max_requests: int,
        window_minutes: int
    ) -> RateLimitResult:
        """Sliding window rate limiting"""
        
        now = datetime.now()
        window_start = now - timedelta(minutes=window_minutes)
        window_start_ts = window_start.timestamp()
        now_ts = now.timestamp()
        
        try:
            if self._redis:
                # Redis-based sliding window
                pipeline = self._redis.pipeline()
                
                # Remove old entries
                pipeline.zremrangebyscore(key, 0, window_start_ts)
                
                # Count current requests
                pipeline.zcard(key)
                
                # Add current request
                pipeline.zadd(key, {str(now_ts): now_ts})
                
                # Set expiration
                pipeline.expire(key, window_minutes * 60 + 10)
                
                results = await pipeline.execute()
                current_count = results[1] + 1  # +1 for the request we just added
                
                allowed = current_count <= max_requests
                remaining = max(0, max_requests - current_count)
                reset_time = now + timedelta(minutes=window_minutes)
                
                if not allowed:
                    # Remove the request we just added since it's not allowed
                    await self._redis.zrem(key, str(now_ts))
                    retry_after = window_minutes * 60
                    return RateLimitResult(False, remaining, reset_time, retry_after)
                
                return RateLimitResult(True, remaining, reset_time)
                
            else:
                # Local cache fallback
                return await self._local_sliding_window_check(key, max_requests, window_minutes)
                
        except RedisError as e:
            logger.error(f"Redis rate limit error: {e}")
            return await self._local_sliding_window_check(key, max_requests, window_minutes)
    
    async def _local_sliding_window_check(
        self,
        key: str,
        max_requests: int,
        window_minutes: int
    ) -> RateLimitResult:
        """Local sliding window implementation"""
        
        now = datetime.now()
        window_start = now - timedelta(minutes=window_minutes)
        
        if key not in self._local_cache:
            self._local_cache[key] = {"requests": [], "created": now}
        
        cache_entry = self._local_cache[key]
        
        # Remove old requests
        cache_entry["requests"] = [
            req_time for req_time in cache_entry["requests"]
            if req_time > window_start
        ]
        
        current_count = len(cache_entry["requests"])
        allowed = current_count < max_requests
        
        if allowed:
            cache_entry["requests"].append(now)
            remaining = max_requests - current_count - 1
        else:
            remaining = 0
        
        reset_time = now + timedelta(minutes=window_minutes)
        retry_after = window_minutes * 60 if not allowed else None
        
        return RateLimitResult(allowed, remaining, reset_time, retry_after)
    
    async def _fixed_window_check(
        self,
        key: str,
        max_requests: int,
        window_minutes: int
    ) -> RateLimitResult:
        """Fixed window rate limiting"""
        
        now = datetime.now()
        window_start = now.replace(second=0, microsecond=0)
        window_start = window_start - timedelta(
            minutes=window_start.minute % window_minutes
        )
        window_key = f"{key}:{int(window_start.timestamp())}"
        
        try:
            if self._redis:
                # Increment counter
                current_count = await self._redis.incr(window_key)
                
                if current_count == 1:
                    # Set expiration on first request
                    await self._redis.expire(window_key, window_minutes * 60)
                
                allowed = current_count <= max_requests
                remaining = max(0, max_requests - current_count)
                reset_time = window_start + timedelta(minutes=window_minutes)
                
                retry_after = None
                if not allowed:
                    retry_after = int((reset_time - now).total_seconds())
                
                return RateLimitResult(allowed, remaining, reset_time, retry_after)
                
            else:
                # Local implementation
                if window_key not in self._local_cache:
                    self._local_cache[window_key] = {"count": 0, "created": now}
                
                cache_entry = self._local_cache[window_key]
                cache_entry["count"] += 1
                
                allowed = cache_entry["count"] <= max_requests
                remaining = max(0, max_requests - cache_entry["count"])
                reset_time = window_start + timedelta(minutes=window_minutes)
                
                retry_after = None
                if not allowed:
                    retry_after = int((reset_time - now).total_seconds())
                
                return RateLimitResult(allowed, remaining, reset_time, retry_after)
                
        except Exception as e:
            logger.error(f"Fixed window rate limit error: {e}")
            # Allow request on error
            return RateLimitResult(True, max_requests - 1, now + timedelta(minutes=window_minutes))
    
    async def _token_bucket_check(
        self,
        key: str,
        max_tokens: int,
        refill_minutes: int
    ) -> RateLimitResult:
        """Token bucket rate limiting"""
        
        now = datetime.now()
        now_ts = now.timestamp()
        
        try:
            if self._redis:
                # Lua script for atomic token bucket operation
                lua_script = """
                local key = KEYS[1]
                local max_tokens = tonumber(ARGV[1])
                local refill_rate = tonumber(ARGV[2])  -- tokens per second
                local now = tonumber(ARGV[3])
                
                local bucket = redis.call('HMGET', key, 'tokens', 'last_refill')
                local tokens = tonumber(bucket[1]) or max_tokens
                local last_refill = tonumber(bucket[2]) or now
                
                -- Calculate tokens to add
                local time_passed = now - last_refill
                local tokens_to_add = time_passed * refill_rate
                tokens = math.min(max_tokens, tokens + tokens_to_add)
                
                local allowed = tokens >= 1
                if allowed then
                    tokens = tokens - 1
                end
                
                -- Update bucket
                redis.call('HMSET', key, 'tokens', tokens, 'last_refill', now)
                redis.call('EXPIRE', key, 3600)  -- 1 hour expiration
                
                return {allowed and 1 or 0, math.floor(tokens)}
                """
                
                refill_rate = max_tokens / (refill_minutes * 60)  # tokens per second
                result = await self._redis.eval(
                    lua_script, 1, key, max_tokens, refill_rate, now_ts
                )
                
                allowed = bool(result[0])
                remaining = int(result[1])
                reset_time = now + timedelta(minutes=refill_minutes)
                
                retry_after = None
                if not allowed:
                    retry_after = int(60 / refill_rate)  # Time to get 1 token
                
                return RateLimitResult(allowed, remaining, reset_time, retry_after)
                
            else:
                # Local token bucket implementation
                if key not in self._local_cache:
                    self._local_cache[key] = {
                        "tokens": max_tokens,
                        "last_refill": now_ts,
                        "created": now
                    }
                
                bucket = self._local_cache[key]
                
                # Refill tokens
                time_passed = now_ts - bucket["last_refill"]
                refill_rate = max_tokens / (refill_minutes * 60)
                tokens_to_add = time_passed * refill_rate
                bucket["tokens"] = min(max_tokens, bucket["tokens"] + tokens_to_add)
                bucket["last_refill"] = now_ts
                
                allowed = bucket["tokens"] >= 1
                if allowed:
                    bucket["tokens"] -= 1
                
                remaining = int(bucket["tokens"])
                reset_time = now + timedelta(minutes=refill_minutes)
                
                retry_after = None
                if not allowed:
                    retry_after = int(60 / refill_rate)
                
                return RateLimitResult(allowed, remaining, reset_time, retry_after)
                
        except Exception as e:
            logger.error(f"Token bucket rate limit error: {e}")
            return RateLimitResult(True, max_tokens - 1, now + timedelta(minutes=refill_minutes))
    
    async def reset_limit(self, key: str) -> bool:
        """Reset rate limit for a key"""
        cache_key = f"{self.key_prefix}:{key}"
        
        try:
            if self._redis:
                result = await self._redis.delete(cache_key)
                return result > 0
            else:
                if cache_key in self._local_cache:
                    del self._local_cache[cache_key]
                    return True
                return False
                
        except Exception as e:
            logger.error(f"Rate limit reset error: {e}")
            return False
    
    async def get_limit_info(self, key: str) -> Dict:
        """Get current rate limit information"""
        cache_key = f"{self.key_prefix}:{key}"
        
        try:
            if self._redis:
                if await self._redis.exists(cache_key):
                    ttl = await self._redis.ttl(cache_key)
                    return {
                        "exists": True,
                        "ttl_seconds": ttl,
                        "reset_time": datetime.now() + timedelta(seconds=ttl) if ttl > 0 else None
                    }
            else:
                if cache_key in self._local_cache:
                    entry = self._local_cache[cache_key]
                    return {
                        "exists": True,
                        "created": entry.get("created"),
                        "data": entry
                    }
                    
            return {"exists": False}
            
        except Exception as e:
            logger.error(f"Rate limit info error: {e}")
            return {"exists": False, "error": str(e)}
    
    def cleanup_expired_entries(self):
        """Clean up expired local cache entries"""
        now = datetime.now()
        expired_keys = []
        
        for key, entry in self._local_cache.items():
            if "created" in entry:
                # Remove entries older than 1 hour
                if now - entry["created"] > timedelta(hours=1):
                    expired_keys.append(key)
        
        for key in expired_keys:
            del self._local_cache[key]
            
        if expired_keys:
            logger.debug(f"Cleaned up {len(expired_keys)} expired rate limit entries")


# Global rate limiter instance
_rate_limiter: Optional[RateLimiter] = None


def get_rate_limiter() -> RateLimiter:
    """Get global rate limiter instance"""
    global _rate_limiter
    if _rate_limiter is None:
        _rate_limiter = RateLimiter()
        # Initialize Redis connection asynchronously
        asyncio.create_task(_rate_limiter.init_redis())
    return _rate_limiter