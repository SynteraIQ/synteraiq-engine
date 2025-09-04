"""
Base Search Service - Generic search functionality for all entities

Provides a reusable search framework that can be extended by any domain service.
Uses modular search components for maintainability and extensibility.
"""

from typing import Dict, Any, List, Optional, Type, TypeVar, Generic, Tuple
from uuid import UUID
from datetime import datetime
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
import inspect

from sqlalchemy import select, func, Column
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.entities.base import BaseEntity
from core_platform.utils.logging import get_logger

# Import modular search components
from core_platform.services.search import (
    QueryBuilder,
    FilterProcessor,
    ResultTransformer,
    PaginationHelper,
    SearchValidator,
    SearchDefaults
)

logger = get_logger(__name__)

T = TypeVar('T', bound=BaseEntity)


@dataclass
class SearchRequest:
    """Generic search request parameters"""
    # Tenant isolation
    account_id: UUID
    workspace_id: Optional[UUID] = None
    
    # Text search
    search_term: Optional[str] = None
    search_fields: Optional[List[str]] = None
    
    # Filters
    filters: Optional[List[Dict[str, Any]]] = field(default_factory=list)
    
    # Sorting
    sort_by: Optional[str] = None
    sort_order: Optional[str] = "desc"
    
    # Pagination
    page: int = 1
    page_size: int = 20
    
    # Options
    include_metadata: bool = True
    include_deleted: bool = False


@dataclass
class SearchResponse:
    """Generic search response"""
    items: List[Any]
    total_count: int
    page: int
    page_size: int
    total_pages: int
    has_next: bool
    has_prev: bool
    applied_filters: Dict[str, Any]
    metadata: Optional[Dict[str, Any]] = None


class BaseSearchService(BaseService, Generic[T], ABC):
    """
    Abstract base class for search services using modular components
    
    Provides common search functionality that can be extended by domain-specific services.
    Subclasses need to implement:
    - get_entity_name(): Return entity name for field mappings
    - get_base_query(): Return base SQLAlchemy query
    - get_searchable_fields(): Return list of fields for text search
    - get_sortable_fields(): Return mapping of sort field names to columns
    - transform_result(): Transform entity to response format
    - enrich_results(): Optional post-processing of results
    """
    
    def __init__(self, session: AsyncSession, entity_class: Type[T]):
        """
        Initialize search service
        
        Args:
            session: Database session
            entity_class: Entity class this service searches
        """
        super().__init__(session)
        self.entity_class = entity_class
        self.logger = get_logger(f"{__name__}.{self.__class__.__name__}")
        
    @abstractmethod
    def get_entity_name(self) -> str:
        """Get entity name for field mappings lookup"""
        pass
    
    @abstractmethod
    def get_base_query(self, account_id: UUID, workspace_id: Optional[UUID] = None):
        """
        Get base query with tenant isolation
        
        Must include proper tenant filtering (account_id, workspace_id if applicable)
        """
        pass
    
    @abstractmethod
    def get_searchable_fields(self) -> List[str]:
        """Get list of fields that can be searched with text search"""
        pass
    
    @abstractmethod
    def get_sortable_fields(self) -> Dict[str, Column]:
        """Get mapping of sort field names to SQLAlchemy columns"""
        pass
    
    @abstractmethod
    def transform_result(self, entity: T) -> Any:
        """Transform entity to response format - can return entity or dict"""
        pass
    
    async def search(self, request: SearchRequest) -> ServiceResult[SearchResponse]:
        """
        Execute search with given parameters
        
        Args:
            request: SearchRequest with all search parameters
            
        Returns:
            ServiceResult containing SearchResponse
        """
        try:
            self.logger.info(
                f"Executing search for {self.entity_class.__name__}",
                extra={
                    "account_id": str(request.account_id),
                    "search_term": request.search_term,
                    "filters_count": len(request.filters) if request.filters else 0,
                    "page": request.page
                }
            )
            
            # Validate request
            is_valid, errors = SearchValidator.validate_search_request(
                entity_name=self.get_entity_name(),
                search_term=request.search_term,
                search_fields=request.search_fields,
                filters=request.filters,
                sort_by=request.sort_by,
                sort_order=request.sort_order,
                page=request.page,
                page_size=request.page_size
            )
            
            if not is_valid:
                return ServiceResult.error_result(
                    message="Invalid search parameters",
                    errors=errors
                )
            
            # Build query using QueryBuilder
            query_builder = QueryBuilder(self.entity_class)
            
            # Apply tenant isolation
            query_builder.add_tenant_filter(request.account_id, request.workspace_id)
            
            # Apply base query filters
            base_query = self.get_base_query(request.account_id, request.workspace_id)
            query_builder.with_base_query(base_query)
            
            # Apply text search
            if request.search_term:
                search_fields = request.search_fields or self.get_searchable_fields()
                query_builder.add_text_search(search_fields, request.search_term)
            
            # Process and apply filters
            if request.filters:
                normalized_filters = FilterProcessor.normalize_filters(
                    request.filters,
                    self.get_entity_name()
                )
                query_builder.add_filters(normalized_filters)
            
            # Apply sorting
            query_builder.add_sorting(
                request.sort_by,
                request.sort_order,
                self.get_entity_name()
            )
            
            # Build queries
            search_query = query_builder.build()
            count_query = query_builder.build_count_query()
            
            # Count total results
            count_result = await self.session.execute(count_query)
            total_count = count_result.scalar() or 0
            
            # Apply pagination
            pagination_metadata = PaginationHelper.get_pagination_metadata(
                request.page,
                request.page_size,
                total_count,
                0  # Will be updated after query
            )
            
            # Apply pagination to query
            search_query = PaginationHelper.apply_pagination_to_query(
                search_query,
                request.page,
                request.page_size
            )
            
            # Execute search query
            result = await self.session.execute(search_query)
            items = result.scalars().all()
            
            # Update items count in pagination metadata
            pagination_metadata["items_in_page"] = len(items)
            
            # Transform results
            transformed_items = []
            for item in items:
                # Check if transform_result is async
                if inspect.iscoroutinefunction(self.transform_result):
                    transformed = await self.transform_result(item)
                else:
                    transformed = self.transform_result(item)
                transformed_items.append(transformed)
            
            # Enrich results if needed
            transformed_items = await self.enrich_results(transformed_items)
            
            # Build response
            response = SearchResponse(
                items=transformed_items,
                total_count=total_count,
                page=request.page,
                page_size=request.page_size,
                total_pages=pagination_metadata["total_pages"],
                has_next=pagination_metadata["has_next"],
                has_prev=pagination_metadata["has_previous"],
                applied_filters=self._build_applied_filters(request)
            )
            
            # Add metadata if requested
            if request.include_metadata:
                response.metadata = await self._get_search_metadata()
            
            return ServiceResult.success_result(
                message=f"Found {len(items)} {self.entity_class.__name__} records",
                data=response.__dict__
            )
            
        except Exception as e:
            self.logger.error(f"Search error: {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to search {self.entity_class.__name__}",
                errors=[str(e)]
            )
    
    def _build_applied_filters(self, request: SearchRequest) -> Dict[str, Any]:
        """Build dictionary of applied filters for response"""
        applied = {}
        
        if request.search_term:
            applied["search"] = {
                "term": request.search_term,
                "fields": request.search_fields or self.get_searchable_fields()
            }
        
        if request.filters:
            applied["filters"] = request.filters
        
        if request.sort_by:
            applied["sort"] = {
                "field": request.sort_by,
                "order": request.sort_order
            }
        
        applied["pagination"] = {
            "page": request.page,
            "page_size": request.page_size
        }
        
        return applied
    
    async def _get_search_metadata(self) -> Dict[str, Any]:
        """Get search metadata for the entity"""
        from core_platform.services.search.constants.field_mappings import (
            get_searchable_fields,
            get_sortable_fields,
            get_filterable_fields
        )
        
        entity_name = self.get_entity_name()
        
        return {
            "entity_type": entity_name,
            "searchable_fields": get_searchable_fields(entity_name),
            "sortable_fields": get_sortable_fields(entity_name),
            "filterable_fields": list(get_filterable_fields(entity_name).keys()),
            "default_sort": SearchDefaults.DEFAULT_SORT_FIELD,
            "default_page_size": SearchDefaults.DEFAULT_PAGE_SIZE,
            "max_page_size": SearchDefaults.MAX_PAGE_SIZE
        }
    
    async def enrich_results(self, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Optional post-processing of results
        
        Override this method to add additional data to results.
        
        Args:
            items: List of transformed items
            
        Returns:
            Enriched list of items
        """
        return items
    
    async def get_search_metadata(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get metadata for building search UI
        
        Args:
            account_id: Account UUID
            workspace_id: Optional workspace filter
            
        Returns:
            ServiceResult with metadata
        """
        try:
            metadata = await self._get_search_metadata()
            
            # Add total count
            query_builder = QueryBuilder(self.entity_class)
            query_builder.add_tenant_filter(account_id, workspace_id)
            count_query = query_builder.build_count_query()
            
            count_result = await self.session.execute(count_query)
            total_count = count_result.scalar() or 0
            
            metadata["total_records"] = total_count
            
            return ServiceResult.success_result(
                message="Search metadata retrieved",
                data=metadata
            )
            
        except Exception as e:
            self.logger.error(f"Error getting search metadata: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get search metadata",
                errors=[str(e)]
            )
    
    @staticmethod
    def build_search_request_from_body(
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        search_body: Dict[str, Any] = None
    ) -> SearchRequest:
        """
        Build SearchRequest from request body (POST endpoint).
        This is a base implementation that can be used by all search services.
        """
        if not search_body:
            search_body = {}
        
        return SearchRequest(
            account_id=account_id,
            workspace_id=workspace_id,
            search_term=search_body.get("search_term", ""),
            filters=search_body.get("filters", {}),
            sort_by=search_body.get("sort_by", "created_at"),
            sort_order=search_body.get("sort_order", "desc"),
            page=search_body.get("page", 1),
            page_size=search_body.get("page_size", 20)
        )