"""
Standardized List Handler for Router Layer

Enforces consistent list endpoint patterns across all routers.
"""

from typing import Dict, Any, Optional, TypeVar, Type, Generic
from uuid import UUID
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import CurrentUser
from api_gateway.contracts.v1.common.pagination import (
    PaginationParams,
    SearchParams,
    SortParams,
    PaginationMeta,
    ListResponse
)
from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)

T = TypeVar('T')  # Response model type
S = TypeVar('S', bound=BaseService)  # Service type


class ListHandler(Generic[T, S]):
    """
    Standardized handler for list operations in routers.
    
    Usage in router:
    ```python
    @router.get("", response_model=ListResponse[ProposalItemResponse])
    async def list_proposals(
        pagination: PaginationParams = Depends(),
        search: SearchParams = Depends(),
        sort: SortParams = Depends(),
        filters: ProposalFilters = Depends(),
        session: AsyncSession = Depends(get_async_session),
        current_user: CurrentUser = Depends(get_current_user),
        _: bool = Depends(PermissionChecker("proposal.read"))
    ) -> ListResponse[ProposalItemResponse]:
        
        handler = ListHandler[ProposalItemResponse, CapExProposalService](
            session=session,
            current_user=current_user,
            service_class=CapExProposalService,
            mapper_func=CapExProposalMapper.to_list_item_response
        )
        
        return await handler.list_items(
            pagination=pagination,
            search=search,
            sort=sort,
            filters=filters.to_dict()
        )
    ```
    """
    
    def __init__(
        self,
        session: AsyncSession,
        current_user: CurrentUser,
        service_class: Type[S],
        mapper_func: callable
    ):
        """
        Initialize the list handler.
        
        Args:
            session: Database session
            current_user: Current authenticated user
            service_class: Service class to instantiate
            mapper_func: Function to map service result to response model
        """
        self.session = session
        self.current_user = current_user
        self.service_class = service_class
        self.mapper_func = mapper_func
    
    async def list_items(
        self,
        pagination: PaginationParams,
        search: Optional[SearchParams] = None,
        sort: Optional[SortParams] = None,
        filters: Optional[Dict[str, Any]] = None,
        workspace_id: Optional[UUID] = None
    ) -> ListResponse[T]:
        """
        Execute standardized list operation.
        
        Args:
            pagination: Pagination parameters
            search: Search parameters
            sort: Sort parameters
            filters: Entity-specific filters
            workspace_id: Override workspace_id (defaults to current_user.workspace_id)
        
        Returns:
            Standardized ListResponse with items and pagination
        """
        try:
            # Use provided workspace_id or default to current user's
            workspace_id = workspace_id or self.current_user.workspace_id
            
            # Initialize service
            service = self.service_class(self.session)
            
            # Prepare parameters for service call
            service_params = {
                "account_id": self.current_user.account_id,
                "workspace_id": workspace_id,
                "page": pagination.page,
                "page_size": pagination.page_size
            }
            
            # Add search parameters if provided
            if search and search.search:
                service_params["search"] = search.search
                if search.search_fields:
                    service_params["search_fields"] = search.search_fields
            
            # Add sort parameters if provided
            if sort:
                service_params["sort_by"] = sort.sort_by
                service_params["sort_order"] = sort.sort_order
            
            # Add entity-specific filters
            if filters:
                service_params.update(filters)
            
            # Call service method
            if hasattr(service, 'list_items'):
                # Service extends BaseListService
                result = await service.list_items(**service_params)
            else:
                # Legacy service - call specific list method
                # This maintains backward compatibility
                legacy_params = {
                    "account_id": self.current_user.account_id,
                    "workspace_id": workspace_id,
                    "limit": pagination.page_size,
                    "offset": pagination.offset
                }
                if filters:
                    legacy_params.update(filters)
                
                # Try common list method names
                if hasattr(service, 'list_proposals'):
                    result = await service.list_proposals(**legacy_params)
                elif hasattr(service, 'list_projects'):
                    result = await service.list_projects(**legacy_params)
                elif hasattr(service, 'list'):
                    result = await service.list(**legacy_params)
                else:
                    raise ValueError(f"Service {service.__class__.__name__} has no list method")
            
            # Handle service result
            if not result.success:
                raise HTTPException(
                    status_code=400,
                    detail={
                        "message": result.message,
                        "errors": result.errors
                    }
                )
            
            # Extract data from service result
            items_data = result.data.get("items", [])
            total = result.data.get("total", 0)
            
            # Map items to response models
            items = []
            for item_data in items_data:
                if self.mapper_func:
                    items.append(self.mapper_func(item_data))
                else:
                    items.append(item_data)
            
            # Create pagination metadata
            pagination_meta = PaginationMeta.from_request(
                page=pagination.page,
                page_size=pagination.page_size,
                total=total
            )
            
            # Build filters applied for transparency
            filters_applied = result.data.get("filters_applied", {})
            if search and search.search:
                filters_applied["search"] = search.search
            
            # Return standardized response
            return ListResponse[T](
                message=f"Retrieved {len(items)} items",
                items=items,
                pagination=pagination_meta,
                filters_applied=filters_applied if filters_applied else None
            )
            
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error in list_items: {str(e)}", exc_info=True)
            raise HTTPException(
                status_code=500,
                detail={
                    "message": "Failed to retrieve items",
                    "error": str(e)
                }
            )
    
    @staticmethod
    def build_response(
        items: list,
        total: int,
        page: int,
        page_size: int,
        message: Optional[str] = None,
        filters_applied: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Build standardized response dictionary for legacy routers.
        
        This is for gradual migration - new routers should use ListResponse directly.
        """
        pagination_meta = PaginationMeta.from_request(page, page_size, total)
        
        return {
            "success": True,
            "message": message or f"Retrieved {len(items)} items",
            "items": items,
            "pagination": {
                "page": pagination_meta.page,
                "page_size": pagination_meta.page_size,
                "total": pagination_meta.total,
                "total_pages": pagination_meta.total_pages,
                "has_next": pagination_meta.has_next,
                "has_prev": pagination_meta.has_prev
            },
            "filters_applied": filters_applied
        }