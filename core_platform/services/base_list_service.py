"""
Base List Service with Standardized Pagination and Search

All services MUST use this base class for list operations to ensure consistency.
"""

from typing import Dict, Any, Optional, List, Tuple, TypeVar, Generic
from uuid import UUID
from abc import ABC, abstractmethod
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, or_, Select
from sqlalchemy.orm import Query

from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.utils.logging import get_logger, log_timing
from core_platform.entities.base import BaseEntity

logger = get_logger(__name__)

T = TypeVar('T', bound=BaseEntity)


class ListServiceResult:
    """Standardized result for list operations."""
    
    def __init__(
        self,
        items: List[Any],
        total: int,
        page: int,
        page_size: int,
        filters_applied: Optional[Dict[str, Any]] = None,
        metadata: Optional[Dict[str, Any]] = None
    ):
        self.items = items
        self.total = total
        self.page = page
        self.page_size = page_size
        self.total_pages = (total + page_size - 1) // page_size if total > 0 else 1
        self.filters_applied = filters_applied or {}
        self.metadata = metadata or {}
    
    def to_service_result(self) -> ServiceResult[Dict[str, Any]]:
        """Convert to standard ServiceResult."""
        return ServiceResult.success_result(
            message=f"Retrieved {len(self.items)} items",
            data={
                "items": self.items,
                "total": self.total,
                "page": self.page,
                "page_size": self.page_size,
                "total_pages": self.total_pages,
                "filters_applied": self.filters_applied,
                **self.metadata
            }
        )


class BaseListService(BaseService, ABC, Generic[T]):
    """
    Base service class that provides standardized list operations.
    
    All services that provide list operations MUST extend this class.
    """
    
    @abstractmethod
    def get_entity_class(self) -> type[T]:
        """Return the entity class this service manages."""
        pass
    
    @abstractmethod
    def get_base_query(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None
    ) -> Select:
        """
        Get the base query with tenant isolation.
        MUST include account_id and workspace_id filters.
        """
        pass
    
    @abstractmethod
    def apply_search(
        self,
        query: Select,
        search_term: str,
        search_fields: Optional[List[str]] = None
    ) -> Select:
        """Apply search filters to the query."""
        pass
    
    @abstractmethod
    async def enrich_items(
        self,
        items: List[T],
        include_details: bool = False
    ) -> List[Dict[str, Any]]:
        """
        Enrich items with additional data (relationships, computed fields, etc.).
        This is where you add related data that's not in the base entity.
        """
        pass
    
    def apply_standard_filters(
        self,
        query: Select,
        created_by: Optional[UUID] = None,
        updated_by: Optional[UUID] = None,
        is_active: Optional[bool] = None,
        **kwargs
    ) -> Select:
        """Apply standard filters available across all entities."""
        entity_class = self.get_entity_class()
        
        if created_by and hasattr(entity_class, 'created_by'):
            query = query.where(entity_class.created_by == created_by)
        
        if updated_by and hasattr(entity_class, 'updated_by'):
            query = query.where(entity_class.updated_by == updated_by)
        
        if is_active is not None and hasattr(entity_class, 'is_active'):
            query = query.where(entity_class.is_active == is_active)
        
        return query
    
    def apply_sorting(
        self,
        query: Select,
        sort_by: Optional[str] = None,
        sort_order: str = "desc"
    ) -> Select:
        """Apply sorting to the query."""
        entity_class = self.get_entity_class()
        
        # Default sort by created_at if not specified
        if not sort_by:
            sort_by = "created_at"
        
        # Validate sort field exists
        if hasattr(entity_class, sort_by):
            sort_field = getattr(entity_class, sort_by)
            if sort_order == "asc":
                query = query.order_by(sort_field.asc())
            else:
                query = query.order_by(sort_field.desc())
        else:
            # Fallback to created_at if invalid field
            logger.warning(f"Invalid sort field: {sort_by}, falling back to created_at")
            query = query.order_by(entity_class.created_at.desc())
        
        return query
    
    @log_timing("list_items")
    async def list_items(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        
        # Pagination
        page: int = 1,
        page_size: int = 20,
        
        # Search
        search: Optional[str] = None,
        search_fields: Optional[List[str]] = None,
        
        # Sorting
        sort_by: Optional[str] = None,
        sort_order: str = "desc",
        
        # Standard filters
        created_by: Optional[UUID] = None,
        updated_by: Optional[UUID] = None,
        is_active: Optional[bool] = None,
        
        # Additional filters passed by subclasses
        **additional_filters
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Standard list operation with pagination, search, and filters.
        
        This method provides the complete list flow:
        1. Build base query with tenant isolation
        2. Apply search if provided
        3. Apply standard and custom filters
        4. Get total count
        5. Apply sorting and pagination
        6. Execute query
        7. Enrich results
        8. Return standardized response
        """
        try:
            # Start with base query (includes tenant isolation)
            query = self.get_base_query(account_id, workspace_id)
            
            # Apply search if provided
            if search:
                query = self.apply_search(query, search, search_fields)
            
            # Apply standard filters
            query = self.apply_standard_filters(
                query,
                created_by=created_by,
                updated_by=updated_by,
                is_active=is_active
            )
            
            # Apply entity-specific filters (implemented by subclasses)
            query = self.apply_entity_filters(query, **additional_filters)
            
            # Get total count before pagination
            count_query = select(func.count()).select_from(query.subquery())
            count_result = await self.session.execute(count_query)
            total = count_result.scalar() or 0
            
            # Apply sorting
            query = self.apply_sorting(query, sort_by, sort_order)
            
            # Apply pagination
            offset = (page - 1) * page_size
            query = query.limit(page_size).offset(offset)
            
            # Execute query
            result = await self.session.execute(query)
            items = result.scalars().unique().all()
            
            # Enrich items with additional data
            enriched_items = await self.enrich_items(items)
            
            # Build filters applied for transparency
            filters_applied = {
                k: v for k, v in {
                    "search": search,
                    "created_by": str(created_by) if created_by else None,
                    "updated_by": str(updated_by) if updated_by else None,
                    "is_active": is_active,
                    **{k: str(v) if isinstance(v, UUID) else v 
                       for k, v in additional_filters.items() if v is not None}
                }.items() if v is not None
            }
            
            # Return standardized result
            result = ListServiceResult(
                items=enriched_items,
                total=total,
                page=page,
                page_size=page_size,
                filters_applied=filters_applied,
                metadata={
                    "workspace_id": str(workspace_id) if workspace_id else None
                }
            )
            
            return result.to_service_result()
            
        except Exception as e:
            logger.error(f"Error in list_items: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to retrieve items",
                errors=["LIST_ERROR"],
                metadata={"error": str(e)}
            )
    
    def apply_entity_filters(self, query: Select, **filters) -> Select:
        """
        Apply entity-specific filters.
        Override this in subclasses to add custom filters.
        """
        return query
    
    async def get_total_count(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        **filters
    ) -> int:
        """Get total count of items with filters applied."""
        query = self.get_base_query(account_id, workspace_id)
        query = self.apply_entity_filters(query, **filters)
        
        count_query = select(func.count()).select_from(query.subquery())
        result = await self.session.execute(count_query)
        return result.scalar() or 0