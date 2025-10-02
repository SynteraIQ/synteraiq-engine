"""
Safe Update Mixin for Services

Provides safe update functionality that handles SQLAlchemy properties correctly.
"""

from typing import Dict, Any, Optional, Type, Set, List
from uuid import UUID
from datetime import datetime

from sqlalchemy import update, select
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.utils.entity_utils import EntityUpdateHelper
from core_platform.utils.logging import get_logger
from core_platform.exceptions import BusinessException

logger = get_logger(__name__)


class SafeUpdateMixin:
    """
    Mixin that provides safe update operations for services.
    
    This mixin solves the common problem of updating SQLAlchemy entities
    when the update data contains:
    - Hybrid properties that can't be updated directly
    - Relationship fields that need special handling
    - Internal fields (starting with _)
    - Special fields that need custom processing
    
    Usage:
        class MyService(BaseService, SafeUpdateMixin):
            def __init__(self, session):
                super().__init__(session)
                self.entity_class = MyEntity
                self.special_fields = {'year_allocations', 'attachments'}
                
            async def _handle_special_fields(self, entity_id, update_data, user_id):
                # Handle special fields like year_allocations
                if 'year_allocations' in update_data:
                    await self._update_year_allocations(...)
    """
    
    # These attributes should be set in the inheriting class
    entity_class: Type[Any] = None
    session: AsyncSession = None
    special_fields: Set[str] = set()
    
    def __init_subclass__(cls, **kwargs):
        """Ensure required attributes are defined."""
        super().__init_subclass__(**kwargs)
        cls.update_helper = EntityUpdateHelper()
    
    async def safe_update(
        self,
        entity_id: UUID,
        update_data: Dict[str, Any],
        user_id: Optional[UUID] = None,
        verify_ownership: Optional[Dict[str, Any]] = None,
        exclude_fields: Optional[Set[str]] = None
    ) -> Optional[Any]:
        """
        Safely update an entity with proper field filtering.
        
        This method:
        1. Verifies entity exists and ownership if required
        2. Filters out non-column fields (properties, relationships, etc.)
        3. Adds audit fields (updated_by, updated_at)
        4. Executes the update
        5. Handles special fields through _handle_special_fields
        
        Args:
            entity_id: Entity UUID to update
            update_data: Raw update data dictionary
            user_id: User performing the update
            verify_ownership: Optional dict of fields to verify (e.g., {'account_id': uuid})
            exclude_fields: Additional fields to exclude from update
            
        Returns:
            Updated entity or None if not found
            
        Raises:
            BusinessException: If entity not found or ownership verification fails
        """
        if not self.entity_class:
            raise RuntimeError("entity_class must be set in the service class")
            
        # Verify entity exists and ownership if required
        if verify_ownership:
            query = select(self.entity_class).where(
                self.entity_class.id == entity_id
            )
            for key, value in verify_ownership.items():
                if hasattr(self.entity_class, key):
                    query = query.where(getattr(self.entity_class, key) == value)
                    
            result = await self.session.execute(query)
            entity = result.scalar_one_or_none()
            
            if not entity:
                raise BusinessException(
                    f"{self.entity_class.__name__} {entity_id} not found or access denied"
                )
        
        # Combine special fields with additional exclusions
        all_exclude_fields = self.special_fields.copy()
        if exclude_fields:
            all_exclude_fields.update(exclude_fields)
        
        # Prepare update data (filters out non-columns and adds audit fields)
        clean_data = EntityUpdateHelper.prepare_update_data(
            self.entity_class,
            update_data,
            user_id=user_id,
            exclude_fields=all_exclude_fields
        )
        
        if clean_data:
            # Execute update only if there are fields to update
            stmt = (
                update(self.entity_class)
                .where(self.entity_class.id == entity_id)
                .values(**clean_data)
            )
            await self.session.execute(stmt)
            
            logger.info(
                f"Updated {self.entity_class.__name__} {entity_id} with {len(clean_data)} fields",
                extra={
                    'entity_type': self.entity_class.__name__,
                    'entity_id': str(entity_id),
                    'fields_updated': list(clean_data.keys()),
                    'user_id': str(user_id) if user_id else None
                }
            )
        
        # Handle special fields if needed
        special_data = EntityUpdateHelper.extract_special_fields(
            update_data,
            self.special_fields
        )
        if special_data:
            await self._handle_special_fields(entity_id, special_data, user_id)
        
        # Return updated entity
        return await self._get_entity_by_id(entity_id)
    
    async def _handle_special_fields(
        self,
        entity_id: UUID,
        special_data: Dict[str, Any],
        user_id: Optional[UUID] = None
    ) -> None:
        """
        Handle special fields that need custom processing.
        
        Override this method in your service to implement specific logic
        for fields like relationships, nested objects, etc.
        
        Args:
            entity_id: Entity UUID
            special_data: Dict[str, Any]ionary containing only special fields
            user_id: User performing update
            
        Example:
            async def _handle_special_fields(self, entity_id, special_data, user_id):
                if 'year_allocations' in special_data:
                    await self._update_year_allocations(
                        entity_id,
                        special_data['year_allocations'],
                        user_id
                    )
        """
        if special_data:
            logger.warning(
                f"Special fields not handled: {list(special_data.keys())}",
                extra={
                    'entity_type': self.entity_class.__name__,
                    'entity_id': str(entity_id),
                    'special_fields': list(special_data.keys())
                }
            )
    
    async def _get_entity_by_id(self, entity_id: UUID) -> Optional[Any]:
        """
        Get entity by ID.
        
        Override this if you need to include specific eager loading.
        
        Args:
            entity_id: Entity UUID
            
        Returns:
            Entity or None if not found
        """
        stmt = select(self.entity_class).where(
            self.entity_class.id == entity_id
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def bulk_safe_update(
        self,
        updates: List[Dict[str, Any]],
        user_id: Optional[UUID] = None,
        verify_ownership: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Perform bulk updates safely.
        
        Each update dict must include an 'id' field.
        
        Args:
            updates: List of update dictionaries
            user_id: User performing updates
            verify_ownership: Optional ownership verification
            
        Returns:
            Summary of update operations
        """
        success_count = 0
        failed_count = 0
        errors = []
        updated_ids = []
        
        for update_data in updates:
            try:
                entity_id = update_data.pop('id', None)
                if not entity_id:
                    raise ValueError("Update data must include 'id' field")
                    
                await self.safe_update(
                    entity_id,
                    update_data,
                    user_id,
                    verify_ownership
                )
                success_count += 1
                updated_ids.append(str(entity_id))
                
            except Exception as e:
                logger.warning(
                    f"Failed to update entity: {e}",
                    extra={
                        'entity_type': self.entity_class.__name__,
                        'error': str(e)
                    }
                )
                errors.append(str(e))
                failed_count += 1
                
        logger.info(
            f"Bulk update completed: {success_count} success, {failed_count} failed",
            extra={
                'entity_type': self.entity_class.__name__,
                'success_count': success_count,
                'failed_count': failed_count,
                'total': len(updates)
            }
        )
        
        return {
            'success': success_count,
            'failed': failed_count,
            'updated_ids': updated_ids,
            'errors': errors[:10]  # Limit errors
        }
    
    def get_entity_columns(self) -> Set[str]:
        """
        Get valid column names for this entity.
        
        Returns:
            Set of column names
        """
        return EntityUpdateHelper.get_column_names(self.entity_class)
    
    def get_entity_relationships(self) -> Set[str]:
        """
        Get relationship names for this entity.
        
        Returns:
            Set of relationship names
        """
        return EntityUpdateHelper.get_relationships(self.entity_class)
    
    def get_entity_hybrids(self) -> Set[str]:
        """
        Get hybrid property names for this entity.
        
        Returns:
            Set of hybrid property names
        """
        return EntityUpdateHelper.get_hybrid_properties(self.entity_class)