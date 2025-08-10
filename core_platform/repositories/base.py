"""
Base Repository for common database operations.

Provides generic CRUD operations that can be inherited by specific repositories.
"""

from typing import Generic, TypeVar, Type, Optional, List, Any, Dict
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, delete, func, and_
from sqlalchemy.orm import selectinload
from sqlalchemy.exc import IntegrityError

# Generic type for entities
T = TypeVar('T')


class BaseRepository(Generic[T]):
    """
    Base repository class with common database operations.
    
    Provides standard CRUD operations that can be extended by specific repositories.
    All repositories should inherit from this base class for consistency.
    """
    
    def __init__(self, session: AsyncSession, model: Type[T]):
        """
        Initialize repository.
        
        Args:
            session: Async database session
            model: SQLAlchemy model class
        """
        self.session = session
        self.model = model
    
    async def create(self, entity: T) -> T:
        """
        Create new entity.
        
        Args:
            entity: Entity instance to create
            
        Returns:
            Created entity with ID
        """
        self.session.add(entity)
        await self.session.commit()
        await self.session.refresh(entity)
        return entity
    
    async def create_from_dict(self, data: Dict[str, Any]) -> T:
        """
        Create new entity from dictionary.
        
        Args:
            data: Dictionary with entity attributes
            
        Returns:
            Created entity
        """
        entity = self.model(**data)
        return await self.create(entity)
    
    async def get_by_id(self, id: UUID, load_relationships: List[str] = None) -> Optional[T]:
        """
        Get entity by ID with optional relationship loading.
        
        Args:
            id: Entity ID
            load_relationships: List of relationship names to eager load
            
        Returns:
            Entity or None if not found
        """
        stmt = select(self.model).where(self.model.id == id)
        
        # Add eager loading for relationships
        if load_relationships:
            for rel in load_relationships:
                if hasattr(self.model, rel):
                    stmt = stmt.options(selectinload(getattr(self.model, rel)))
        
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    # Alias for backward compatibility
    async def find_by_id(self, id: UUID, **kwargs) -> Optional[T]:
        """Alias for get_by_id for backward compatibility."""
        return await self.get_by_id(id, **kwargs)
    
    async def get_all(self, skip: int = 0, limit: int = 100, load_relationships: List[str] = None) -> List[T]:
        """
        Get all entities with pagination.
        
        Args:
            skip: Number of records to skip
            limit: Maximum number of records to return
            load_relationships: List of relationship names to eager load
            
        Returns:
            List of entities
        """
        stmt = select(self.model).offset(skip).limit(limit)
        
        # Add eager loading for relationships
        if load_relationships:
            for rel in load_relationships:
                if hasattr(self.model, rel):
                    stmt = stmt.options(selectinload(getattr(self.model, rel)))
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def update(self, id: UUID, data: Dict[str, Any]) -> Optional[T]:
        """
        Update entity by ID.
        
        Args:
            id: Entity ID
            data: Dictionary of attributes to update
            
        Returns:
            Updated entity or None if not found
        """
        stmt = (
            update(self.model)
            .where(self.model.id == id)
            .values(**data)
            .returning(self.model)
        )
        
        result = await self.session.execute(stmt)
        await self.session.commit()
        
        entity = result.scalar_one_or_none()
        if entity:
            await self.session.refresh(entity)
        return entity
    
    async def delete(self, id: UUID) -> bool:
        """
        Delete entity by ID (hard delete).
        
        Args:
            id: Entity ID
            
        Returns:
            True if deleted, False if not found
        """
        stmt = delete(self.model).where(self.model.id == id)
        result = await self.session.execute(stmt)
        await self.session.commit()
        return result.rowcount > 0
    
    async def soft_delete(self, id: UUID) -> bool:
        """
        Soft delete entity by ID (sets deleted_at).
        
        Args:
            id: Entity ID
            
        Returns:
            True if deleted, False if not found
        """
        if hasattr(self.model, 'deleted_at'):
            from datetime import datetime, timezone
            return await self.update(id, {'deleted_at': datetime.now(timezone.utc)}) is not None
        else:
            # Fallback to hard delete if model doesn't support soft delete
            return await self.delete(id)
    
    async def count(self, filters: Dict[str, Any] = None) -> int:
        """
        Count entities with optional filters.
        
        Args:
            filters: Dictionary of field=value filters
            
        Returns:
            Total count
        """
        stmt = select(func.count()).select_from(self.model)
        
        if filters:
            conditions = []
            for field, value in filters.items():
                if hasattr(self.model, field):
                    conditions.append(getattr(self.model, field) == value)
            if conditions:
                stmt = stmt.where(and_(*conditions))
        
        result = await self.session.execute(stmt)
        return result.scalar() or 0
    
    async def exists(self, id: UUID) -> bool:
        """
        Check if entity exists.
        
        Args:
            id: Entity ID
            
        Returns:
            True if exists, False otherwise
        """
        stmt = select(func.count()).select_from(self.model).where(self.model.id == id)
        result = await self.session.execute(stmt)
        count = result.scalar() or 0
        return count > 0
    
    async def find_by_field(self, field_name: str, value: Any, load_relationships: List[str] = None) -> Optional[T]:
        """
        Find entity by a specific field value.
        
        Args:
            field_name: Name of the field to search by
            value: Value to search for
            load_relationships: List of relationship names to eager load
            
        Returns:
            Entity or None if not found
        """
        if not hasattr(self.model, field_name):
            raise ValueError(f"Model {self.model.__name__} has no field {field_name}")
        
        stmt = select(self.model).where(getattr(self.model, field_name) == value)
        
        # Add eager loading for relationships
        if load_relationships:
            for rel in load_relationships:
                if hasattr(self.model, rel):
                    stmt = stmt.options(selectinload(getattr(self.model, rel)))
        
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def list_by_field(self, field_name: str, value: Any, 
                            skip: int = 0, limit: int = 100,
                            load_relationships: List[str] = None) -> List[T]:
        """
        List entities by a specific field value.
        
        Args:
            field_name: Name of the field to filter by
            value: Value to filter for
            skip: Number of records to skip
            limit: Maximum number of records to return
            load_relationships: List of relationship names to eager load
            
        Returns:
            List of entities
        """
        if not hasattr(self.model, field_name):
            raise ValueError(f"Model {self.model.__name__} has no field {field_name}")
        
        stmt = (
            select(self.model)
            .where(getattr(self.model, field_name) == value)
            .offset(skip)
            .limit(limit)
        )
        
        # Add eager loading for relationships
        if load_relationships:
            for rel in load_relationships:
                if hasattr(self.model, rel):
                    stmt = stmt.options(selectinload(getattr(self.model, rel)))
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def bulk_create(self, entities: List[T]) -> List[T]:
        """
        Create multiple entities in a single transaction.
        
        Args:
            entities: List of entity instances to create
            
        Returns:
            List of created entities
        """
        self.session.add_all(entities)
        await self.session.commit()
        
        # Refresh all entities to get their IDs
        for entity in entities:
            await self.session.refresh(entity)
        
        return entities