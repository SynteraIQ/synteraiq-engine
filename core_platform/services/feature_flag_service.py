"""
Feature Flag Service

Provides runtime feature flag checking with support for:
- Global flags (environment variables)
- Workspace-level overrides (database)
- Account-level overrides (database)
- Redis caching for performance
"""

from typing import Optional, Dict, Any
from uuid import UUID
import json

import redis.asyncio as redis
from redis.asyncio import Redis

from core_platform.services.base_service import BaseService
from core_platform.configuration.feature_flags import (
    FeatureFlagName,
    FeatureFlagConfig,
    get_feature_flags,
    is_feature_enabled as global_is_feature_enabled
)
from core_platform.repositories.configuration.feature_flag_repository import FeatureFlagRepository
from core_platform.config import settings
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class FeatureFlagService(BaseService):
    """
    Service for checking feature flags with workspace/account override support.
    
    Hierarchy (highest priority first):
    1. Workspace-level settings (database with Redis cache)
    2. Account-level settings (database with Redis cache)
    3. Global flags (environment variables)
    
    Caching Strategy:
    - Redis cache with 5-minute TTL for DB overrides
    - Environment variables are loaded once at startup (no cache needed)
    - Cache key format: feature_flag:{flag_name}:{workspace_id}:{account_id}
    """
    
    # Cache TTL in seconds (5 minutes)
    CACHE_TTL = 300
    
    def __init__(self, session=None):
        super().__init__(session=session)
        
        # Initialize Redis for caching
        self.redis_client: Optional[Redis] = None
        self._initialize_redis()
    
    def _initialize_redis(self):
        """Initialize Redis connection for caching."""
        try:
            redis_url = getattr(settings, 'REDIS_URL', 'redis://localhost:6379/0')
            self.redis_client = redis.from_url(
                redis_url,
                encoding="utf-8",
                decode_responses=True,
                socket_timeout=5,
                socket_connect_timeout=5,
                retry_on_timeout=True
            )
            logger.debug("Redis connection initialized for feature flag caching")
        except Exception as e:
            logger.warning(f"Failed to initialize Redis for feature flags: {str(e)}")
            self.redis_client = None
    
    def get_service_name(self) -> str:
        return "FeatureFlagService"
    
    async def is_enabled(
        self,
        flag_name: FeatureFlagName,
        workspace_id: Optional[UUID] = None,
        account_id: Optional[UUID] = None
    ) -> bool:
        """
        Check if a feature flag is enabled.
        
        Lookup order:
        1. Check Redis cache (fast path)
        2. Check database for overrides (workspace > account)
        3. Fall back to environment variable
        
        Args:
            flag_name: Feature flag to check
            workspace_id: Optional workspace ID for workspace-level override
            account_id: Optional account ID for account-level override
        
        Returns:
            True if feature is enabled, False otherwise
        """
        try:
            # 1. Check Redis cache first
            cached_value = await self._get_from_cache(flag_name.value, workspace_id, account_id)
            if cached_value is not None:
                logger.info(f"[CACHE HIT] {flag_name.value} = {cached_value}")
                return cached_value
            
            logger.debug(f"[CACHE MISS] {flag_name.value}")
            
            # 2. Check database for overrides (if session available)
            if self.session:
                logger.debug(f"[DB CHECK] Checking database for {flag_name.value}")
                repo = FeatureFlagRepository(self.session)
                db_value = await repo.get_flag_value(
                    flag_name.value,
                    workspace_id=workspace_id,
                    account_id=account_id
                )
                
                logger.info(f"[DB RESULT] {flag_name.value} = {db_value} (type: {type(db_value)})")
                
                if db_value is not None:
                    logger.info(f"[DB HIT] {flag_name.value} = {db_value}")
                    # Cache the DB result
                    await self._set_in_cache(flag_name.value, workspace_id, account_id, db_value)
                    return db_value
            else:
                logger.warning(f"[NO SESSION] Cannot check database for {flag_name.value}")
            
            # 3. Fall back to environment variable (global default)
            env_value = global_is_feature_enabled(flag_name)
            logger.info(f"[ENV FALLBACK] {flag_name.value} = {env_value}")
            
            # Cache the env var result too (with shorter TTL)
            await self._set_in_cache(flag_name.value, workspace_id, account_id, env_value, ttl=60)
            
            return env_value
            
        except Exception as e:
            logger.error(f"Error checking feature flag {flag_name}: {str(e)}", exc_info=True)
            # Fail safe - fall back to environment variable
            return global_is_feature_enabled(flag_name)
    
    async def get_all_flags(
        self,
        workspace_id: Optional[UUID] = None,
        account_id: Optional[UUID] = None
    ) -> Dict[str, bool]:
        """
        Get all feature flags as a dictionary.
        
        Args:
            workspace_id: Optional workspace ID for overrides
            account_id: Optional account ID for overrides
        
        Returns:
            Dictionary of flag names to boolean values
        """
        flags = {}
        
        for flag in FeatureFlagName:
            flags[flag.value] = await self.is_enabled(flag, workspace_id, account_id)
        
        return flags
    
    def get_global_flags(self) -> FeatureFlagConfig:
        """
        Get the global feature flags configuration.
        
        Returns:
            Global feature flags configuration
        """
        return get_feature_flags()
    
    def _get_cache_key(
        self,
        flag_name: str,
        workspace_id: Optional[UUID],
        account_id: Optional[UUID]
    ) -> str:
        """
        Generate Redis cache key for feature flag.
        
        Format: feature_flag:{flag_name}:{workspace_id}:{account_id}
        """
        workspace_str = str(workspace_id) if workspace_id else "global"
        account_str = str(account_id) if account_id else "global"
        return f"feature_flag:{flag_name}:{workspace_str}:{account_str}"
    
    async def _get_from_cache(
        self,
        flag_name: str,
        workspace_id: Optional[UUID],
        account_id: Optional[UUID]
    ) -> Optional[bool]:
        """Get feature flag value from Redis cache."""
        if not self.redis_client:
            return None
        
        try:
            cache_key = self._get_cache_key(flag_name, workspace_id, account_id)
            cached = await self.redis_client.get(cache_key)
            
            if cached is not None:
                logger.debug(f"Cache hit for {flag_name}")
                return cached.lower() == "true"
            
            return None
        except Exception as e:
            logger.warning(f"Redis cache read error: {str(e)}")
            return None
    
    async def _set_in_cache(
        self,
        flag_name: str,
        workspace_id: Optional[UUID],
        account_id: Optional[UUID],
        value: bool,
        ttl: Optional[int] = None
    ):
        """Set feature flag value in Redis cache."""
        if not self.redis_client:
            return
        
        try:
            cache_key = self._get_cache_key(flag_name, workspace_id, account_id)
            ttl = ttl or self.CACHE_TTL
            
            await self.redis_client.setex(
                cache_key,
                ttl,
                "true" if value else "false"
            )
            logger.debug(f"Cached {flag_name}={value} (TTL: {ttl}s)")
        except Exception as e:
            logger.warning(f"Redis cache write error: {str(e)}")
    
    async def invalidate_cache(
        self,
        flag_name: Optional[str] = None,
        workspace_id: Optional[UUID] = None,
        account_id: Optional[UUID] = None
    ):
        """
        Invalidate cached feature flags.
        
        Args:
            flag_name: Optional specific flag to invalidate
            workspace_id: Optional workspace scope
            account_id: Optional account scope
        """
        if not self.redis_client:
            return
        
        try:
            if flag_name:
                # Invalidate specific flag
                cache_key = self._get_cache_key(flag_name, workspace_id, account_id)
                await self.redis_client.delete(cache_key)
                logger.info(f"Invalidated cache for {flag_name}")
            else:
                # Invalidate all feature flags (pattern match)
                pattern = "feature_flag:*"
                keys = []
                async for key in self.redis_client.scan_iter(pattern):
                    keys.append(key)
                
                if keys:
                    await self.redis_client.delete(*keys)
                    logger.info(f"Invalidated {len(keys)} feature flag cache entries")
        except Exception as e:
            logger.error(f"Error invalidating cache: {str(e)}")


# Convenience function for simple use cases (async)
async def check_feature_flag(
    flag_name: FeatureFlagName,
    workspace_id: Optional[UUID] = None,
    account_id: Optional[UUID] = None,
    session=None
) -> bool:
    """
    Quick check if a feature flag is enabled (async).
    
    Args:
        flag_name: Feature flag to check
        workspace_id: Optional workspace ID
        account_id: Optional account ID
        session: Optional database session for DB lookups
    
    Returns:
        True if feature is enabled, False otherwise
    
    Example:
        >>> from core_platform.services.feature_flag_service import check_feature_flag
        >>> from core_platform.configuration.feature_flags import FeatureFlagName
        >>> 
        >>> if await check_feature_flag(FeatureFlagName.ENABLE_EMAIL_NOTIFICATIONS):
        >>>     await send_email()
    """
    service = FeatureFlagService(session=session)
    return await service.is_enabled(flag_name, workspace_id, account_id)

