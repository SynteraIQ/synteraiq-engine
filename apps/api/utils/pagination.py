from typing import Generic, TypeVar, List, Optional, Any
from pydantic import BaseModel, Field
from sqlalchemy.orm import Query
from sqlalchemy import func
from fastapi import Query as FastAPIQuery

# Generic type for the data items
T = TypeVar('T')

class PaginationParams(BaseModel):
    """Pagination parameters for API requests"""
    page: int = Field(default=1, ge=1, description="Page number (1-based)")
    page_size: int = Field(default=20, ge=1, le=1000, description="Number of items per page")
    
    @classmethod
    def from_query_params(
        cls,
        page: int = FastAPIQuery(default=1, ge=1, description="Page number (1-based)"),
        page_size: int = FastAPIQuery(default=20, ge=1, le=1000, description="Number of items per page")
    ):
        """Create PaginationParams from FastAPI query parameters"""
        return cls(page=page, page_size=page_size)

class PaginationResponse(BaseModel, Generic[T]):
    """Pagination response wrapper"""
    items: List[T] = Field(description="List of items for the current page")
    total: int = Field(description="Total number of items")
    page: int = Field(description="Current page number")
    page_size: int = Field(description="Number of items per page")
    total_pages: int = Field(description="Total number of pages")
    has_next: bool = Field(description="Whether there is a next page")
    has_prev: bool = Field(description="Whether there is a previous page")
    
    @classmethod
    def create(
        cls,
        items: List[T],
        total: int,
        page: int,
        page_size: int
    ) -> "PaginationResponse[T]":
        """Create a pagination response with calculated metadata"""
        total_pages = (total + page_size - 1) // page_size  # Ceiling division
        return cls(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
            has_next=page < total_pages,
            has_prev=page > 1
        )

class PaginationHelper:
    """Helper class for database pagination operations"""
    
    @staticmethod
    def paginate_query(query: Query, page: int, page_size: int) -> tuple[Query, int]:
        """
        Apply pagination to a SQLAlchemy query
        
        Args:
            query: The SQLAlchemy query to paginate
            page: Page number (1-based)
            page_size: Number of items per page
            
        Returns:
            tuple: (paginated_query, total_count)
        """
        # Get total count
        total = query.count()
        
        # Apply pagination
        offset = (page - 1) * page_size
        paginated_query = query.offset(offset).limit(page_size)
        
        return paginated_query, total
    
    @staticmethod
    def get_pagination_info(page: int, page_size: int, total: int) -> dict[str, Any]:
        """
        Get pagination metadata
        
        Args:
            page: Current page number
            page_size: Items per page
            total: Total number of items
            
        Returns:
            dict: Pagination metadata
        """
        total_pages = (total + page_size - 1) // page_size
        return {
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": total_pages,
            "has_next": page < total_pages,
            "has_prev": page > 1,
            "start_index": (page - 1) * page_size + 1,
            "end_index": min(page * page_size, total)
        }

class PaginationFilters(BaseModel):
    """Common pagination filters"""
    search: Optional[str] = Field(default=None, description="Search term")
    sort_by: Optional[str] = Field(default=None, description="Sort field")
    sort_order: Optional[str] = Field(default="asc", description="Sort order (asc/desc)")
    
    @classmethod
    def from_query_params(
        cls,
        search: Optional[str] = FastAPIQuery(default=None, description="Search term"),
        sort_by: Optional[str] = FastAPIQuery(default=None, description="Sort field"),
        sort_order: Optional[str] = FastAPIQuery(default="asc", description="Sort order (asc/desc)")
    ):
        """Create PaginationFilters from FastAPI query parameters"""
        return cls(search=search, sort_by=sort_by, sort_order=sort_order)

def apply_sorting(query: Query, sort_by: Optional[str], sort_order: Optional[str], allowed_fields: List[str]) -> Query:
    """
    Apply sorting to a query
    
    Args:
        query: The SQLAlchemy query
        sort_by: Field to sort by
        sort_order: Sort order (asc/desc)
        allowed_fields: List of allowed field names for sorting
        
    Returns:
        Query: The sorted query
    """
    if not sort_by or sort_by not in allowed_fields:
        return query
    
    sort_column = getattr(query.column_descriptions[0]['entity'], sort_by, None)
    if not sort_column:
        return query
    
    if sort_order and sort_order.lower() == "desc":
        return query.order_by(sort_column.desc())
    else:
        return query.order_by(sort_column.asc())

def apply_search(query: Query, search: Optional[str], search_fields: List[str]) -> Query:
    """
    Apply search filtering to a query
    
    Args:
        query: The SQLAlchemy query
        search: Search term
        search_fields: List of field names to search in
        
    Returns:
        Query: The filtered query
    """
    if not search:
        return query
    
    search_conditions = []
    for field_name in search_fields:
        field = getattr(query.column_descriptions[0]['entity'], field_name, None)
        if field:
            search_conditions.append(field.ilike(f"%{search}%"))
    
    if search_conditions:
        from sqlalchemy import or_
        return query.filter(or_(*search_conditions))
    
    return query 