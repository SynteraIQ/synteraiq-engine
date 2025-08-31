"""
Pagination Handler - Centralized pagination logic

Eliminates repetitive pagination code across endpoints.
"""

from typing import Optional, Dict, Any, List, Callable
from fastapi import Query


class PaginationHandler:
    """
    Centralized pagination handling for list endpoints.
    
    Usage:
        @router.get("/items")
        async def list_items(
            page: PaginationHandler = Depends()
        ):
            result = await service.list_items(
                limit=page.limit,
                offset=page.offset
            )
            return page.paginate(result, ItemMapper.to_response)
    """
    
    def __init__(
        self,
        page: int = Query(1, ge=1, description="Page number"),
        size: int = Query(50, ge=1, le=500, description="Page size"),
        offset: Optional[int] = Query(None, ge=0, description="Direct offset (overrides page)")
    ):
        self.page = page
        self.size = size
        self.limit = size
        self.offset = offset if offset is not None else (page - 1) * size
    
    def paginate(
        self,
        items: List[Any],
        mapper: Optional[Callable] = None,
        total: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Create paginated response with metadata.
        
        Args:
            items: List of items to paginate
            mapper: Optional mapper function to transform items
            total: Total count (if known)
            
        Returns:
            Dict with items and pagination metadata
        """
        if mapper:
            items = [mapper(item) for item in items]
        
        return {
            "items": items,
            "pagination": {
                "page": self.page,
                "size": self.size,
                "total": total or len(items),
                "pages": ((total or len(items)) + self.size - 1) // self.size if total else 1,
                "has_next": len(items) == self.size,
                "has_prev": self.page > 1
            }
        }
    
    def get_params(self) -> Dict[str, int]:
        """Get limit and offset for service calls."""
        return {"limit": self.limit, "offset": self.offset}


# Convenience function for dependency injection
def get_pagination() -> PaginationHandler:
    """Get pagination handler dependency."""
    return PaginationHandler()