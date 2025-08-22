"""
Cached repository implementation extending BaseRepository.

Adds caching layer for improved performance.
"""

from typing import TypeVar, Type, Optional, List, Dict, Any
from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories.base_repository import BaseRepository
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)

T = TypeVar("T")


class CachedRepository(BaseRepository[T]):
    """
    Repository with caching support.
    
    Extends BaseRepository with in-memory caching for frequently accessed data.
    
    Usage:
        class RoleRepository(CachedRepository[Role]):
            def __init__(self, session: AsyncSession):
                super().__init__(Role, session, cache_ttl=3600)  # 1 hour cache
    """
    
    def __init__(
        self,
        model: Type[T],
        session: AsyncSession,
        cache_ttl: int = 300,
        max_cache_size: int = 1000
    ):
        """
        Initialize cached repository.
        
        Args:
            model: Entity model class
            session: Database session
            cache_ttl: Cache time-to-live in seconds (default 5 minutes)
            max_cache_size: Maximum number of cached items
        """
        super().__init__(model, session)
        self._cache: Dict[str, tuple[T, datetime]] = {}
        self._cache_ttl = cache_ttl
        self._max_cache_size = max_cache_size
    
    def _cache_key(self, entity_id: UUID) -> str:
        """Generate cache key for entity."""
        return f"{self._model_name}:{entity_id}"
    
    def _is_cache_valid(self, cached_time: datetime) -> bool:
        """Check if cached entry is still valid."""
        age = (datetime.now(timezone.utc).replace(tzinfo=None) - cached_time).total_seconds()
        return age < self._cache_ttl
    
    def _add_to_cache(self, entity_id: UUID, entity: T) -> None:
        """Add entity to cache, respecting size limit."""
        # Remove oldest entries if cache is full
        if len(self._cache) >= self._max_cache_size:
            # Find and remove oldest entry
            oldest_key = min(self._cache.keys(), key=lambda k: self._cache[k][1])
            del self._cache[oldest_key]
            logger.debug(f"Evicted {oldest_key} from cache (size limit)")
        
        key = self._cache_key(entity_id)
        self._cache[key] = (entity, datetime.now(timezone.utc).replace(tzinfo=None))
        logger.debug(f"Cached {key}")
    
    def _get_from_cache(self, entity_id: UUID) -> Optional[T]:
        """Get entity from cache if valid."""
        key = self._cache_key(entity_id)
        
        if key in self._cache:
            entity, cached_time = self._cache[key]
            
            if self._is_cache_valid(cached_time):
                logger.debug(f"Cache hit for {key}")
                return entity
            else:
                # Remove stale entry
                del self._cache[key]
                logger.debug(f"Cache expired for {key}")
        
        return None
    
    def clear_cache(self, entity_id: Optional[UUID] = None) -> None:
        """
        Clear cache.
        
        Args:
            entity_id: Clear specific entity or all if None
        """
        if entity_id:
            key = self._cache_key(entity_id)
            if key in self._cache:
                del self._cache[key]
                logger.debug(f"Cleared cache for {key}")
        else:
            self._cache.clear()
            logger.debug(f"Cleared all cache for {self._model_name}")
    
    def get_cache_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        valid_count = sum(
            1 for _, (_, time) in self._cache.items()
            if self._is_cache_valid(time)
        )
        
        return {
            "total_entries": len(self._cache),
            "valid_entries": valid_count,
            "stale_entries": len(self._cache) - valid_count,
            "cache_ttl": self._cache_ttl,
            "max_size": self._max_cache_size
        }
    
    # Override methods to add caching
    
    async def get_by_id(
        self,
        id: UUID,
        load_relationships: Optional[List[str]] = None,
        use_cache: bool = True
    ) -> Optional[T]:
        """
        Get entity by ID with caching.
        
        Args:
            id: Entity ID
            load_relationships: Relations to eager load
            use_cache: Whether to use cache (default True)
            
        Returns:
            Entity or None
        """
        # Try cache first if no relationships need loading
        if use_cache and not load_relationships:
            cached = self._get_from_cache(id)
            if cached:
                return cached
        
        # Fetch from database
        entity = await super().get_by_id(id, load_relationships)
        
        # Cache the result if found and caching enabled
        if entity and use_cache and not load_relationships:
            self._add_to_cache(id, entity)
        
        return entity
    
    async def update_by_id(self, id: UUID, **kwargs) -> Optional[T]:
        """
        Update entity and invalidate cache.
        
        Args:
            id: Entity ID
            **kwargs: Fields to update
            
        Returns:
            Updated entity or None
        """
        # Clear cache for this entity
        self.clear_cache(id)
        
        # Perform update
        entity = await super().update_by_id(id, **kwargs)
        
        # Cache the updated entity
        if entity:
            self._add_to_cache(id, entity)
        
        return entity
    
    async def delete_by_id(self, id: UUID, soft: bool = True) -> bool:
        """
        Delete entity and clear cache.
        
        Args:
            id: Entity ID
            soft: Use soft delete if available
            
        Returns:
            True if deleted
        """
        # Clear cache
        self.clear_cache(id)
        
        # Perform delete
        return await super().delete_by_id(id, soft)
    
    async def find_one(self, **filters) -> Optional[T]:
        """
        Find single entity with potential caching.
        
        Note: Only caches if filtering by ID only.
        """
        # Special case: if only filtering by ID, use cached get_by_id
        if len(filters) == 1 and "id" in filters:
            return await self.get_by_id(filters["id"])
        
        # Otherwise, no caching for complex queries
        return await super().find_one(**filters)
    
    async def warm_cache(self, ids: List[UUID]) -> int:
        """
        Pre-populate cache with multiple entities.
        
        Args:
            ids: List of entity IDs to cache
            
        Returns:
            Number of entities cached
        """
        entities = await self.get_many_by_ids(ids)
        
        for entity in entities:
            if hasattr(entity, 'id'):
                self._add_to_cache(entity.id, entity)
        
        logger.info(f"Warmed cache with {len(entities)} {self._model_name} entities")
        return len(entities)