"""
Search Handler - Centralized search and filter handling

Provides consistent search parameter handling across endpoints.
"""
# type: ignore

from typing import Optional, Dict, Any, List
from datetime import datetime
from uuid import UUID

from fastapi import Query


class SearchHandler:
    """
    Centralized search, filter, and sort parameter handling.
    
    Usage:
        @router.get("/search")
        async def search_items(
            search: SearchHandler = Depends()
        ):
            # Use pre-built parameters
            result = await service.search(
                query=search.query,
                filters=search.filters,
                sort_by=search.sort_by,
                sort_order=search.sort_order
            )
            
            # Or get all params as dict
            params = search.get_params()
            result = await service.search(**params)
    """
    
    def __init__(
        self,
        # Search parameters
        q: Optional[str] = Query(None, description="Search query", min_length=1, max_length=200),
        
        # Sorting parameters
        sort: Optional[str] = Query(None, description="Sort field (e.g., 'created_at', 'name')"),
        order: str = Query("asc", regex="^(asc|desc)$", description="Sort order"),
        
        # Common filters
        status: Optional[str] = Query(None, description="Status filter"),
        type: Optional[str] = Query(None, description="Type filter"),
        category: Optional[str] = Query(None, description="Category filter"),
        
        # Date filters
        created_after: Optional[datetime] = Query(None, description="Created after date"),
        created_before: Optional[datetime] = Query(None, description="Created before date"),
        updated_after: Optional[datetime] = Query(None, description="Updated after date"),
        updated_before: Optional[datetime] = Query(None, description="Updated before date"),
        
        # User filters
        created_by: Optional[UUID] = Query(None, description="Created by user ID"),
        assigned_to: Optional[UUID] = Query(None, description="Assigned to user ID"),
        
        # Workspace/Account filters
        workspace_id: Optional[UUID] = Query(None, description="Workspace ID filter"),
        department: Optional[str] = Query(None, description="Department filter"),
        
        # Amount/Value filters
        min_amount: Optional[float] = Query(None, description="Minimum amount"),
        max_amount: Optional[float] = Query(None, description="Maximum amount"),
        
        # Boolean filters
        is_active: Optional[bool] = Query(None, description="Active status filter"),
        is_approved: Optional[bool] = Query(None, description="Approval status filter"),
        is_draft: Optional[bool] = Query(None, description="Draft status filter")
    ):
        # Store search query
        self.query = q
        self.sort_by = sort
        self.sort_order = order
        
        # Build filters dictionary
        self.filters: Dict[str, Any] = {}
        
        # Add non-null filters
        if status:
            self.filters["status"] = status
        if type:
            self.filters["type"] = type
        if category:
            self.filters["category"] = category
            
        # Date filters
        if created_after:
            self.filters["created_after"] = created_after
        if created_before:
            self.filters["created_before"] = created_before
        if updated_after:
            self.filters["updated_after"] = updated_after
        if updated_before:
            self.filters["updated_before"] = updated_before
            
        # User filters
        if created_by:
            self.filters["created_by"] = created_by
        if assigned_to:
            self.filters["assigned_to"] = assigned_to
            
        # Workspace filters
        if workspace_id:
            self.filters["workspace_id"] = workspace_id
        if department:
            self.filters["department"] = department
            
        # Amount filters
        if min_amount is not None:
            self.filters["min_amount"] = min_amount
        if max_amount is not None:
            self.filters["max_amount"] = max_amount
            
        # Boolean filters
        if is_active is not None:
            self.filters["is_active"] = is_active
        if is_approved is not None:
            self.filters["is_approved"] = is_approved
        if is_draft is not None:
            self.filters["is_draft"] = is_draft
    
    def add_filter(self, key: str, value: Any):
        """Add additional filter dynamically."""
        if value is not None:
            self.filters[key] = value
    
    def remove_filter(self, key: str):
        """Remove a filter."""
        self.filters.pop(key, None)
    
    def has_filters(self) -> bool:
        """Check if any filters are applied."""
        return bool(self.filters)
    
    def has_search(self) -> bool:
        """Check if search query is provided."""
        return bool(self.query)
    
    def get_params(self) -> Dict[str, Any]:
        """
        Get all search parameters as a dictionary.
        
        Returns:
            Dict with query, filters, sort_by, and sort_order
        """
        return {
            "query": self.query,
            "filters": self.filters,
            "sort_by": self.sort_by,
            "sort_order": self.sort_order
        }
    
    def get_filter_params(self) -> Dict[str, Any]:
        """Get only filter parameters."""
        return self.filters
    
    def get_sort_params(self) -> Dict[str, Any]:
        """Get only sort parameters."""
        return {
            "sort_by": self.sort_by,
            "sort_order": self.sort_order
        }
    
    def build_query_string(self) -> str:
        """Build a query string from current parameters."""
        params = []
        
        if self.query:
            params.append(f"q={self.query}")
        if self.sort_by:
            params.append(f"sort={self.sort_by}")
        if self.sort_order != "asc":
            params.append(f"order={self.sort_order}")
            
        for key, value in self.filters.items():
            if isinstance(value, bool):
                params.append(f"{key}={str(value).lower()}")
            elif isinstance(value, datetime):
                params.append(f"{key}={value.isoformat()}")
            else:
                params.append(f"{key}={value}")
        
        return "&".join(params)


class SimpleSearchHandler:
    """
    Simplified search handler for basic search needs.
    
    Usage:
        @router.get("/items")
        async def list_items(
            search: SimpleSearchHandler = Depends()
        ):
            result = await service.search(
                query=search.q,
                sort_by=search.sort,
                sort_order=search.order
            )
    """
    
    def __init__(
        self,
        q: Optional[str] = Query(None, description="Search query"),
        sort: Optional[str] = Query(None, description="Sort field"),
        order: str = Query("asc", regex="^(asc|desc)$")
    ):
        self.q = q
        self.sort = sort
        self.order = order


# Convenience functions for dependency injection
def get_search_handler() -> SearchHandler:
    """Get search handler dependency."""
    return SearchHandler()


def get_simple_search() -> SimpleSearchHandler:
    """Get simple search handler dependency."""
    return SimpleSearchHandler()