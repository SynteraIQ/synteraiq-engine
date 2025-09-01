"""
Standardized Pagination and Filter Contracts

This module provides base contracts that MUST be used by ALL list endpoints
to ensure consistency across the API.
"""

from typing import Generic, TypeVar, List, Optional, Dict, Any
from pydantic import BaseModel, Field, field_validator
from datetime import datetime
from uuid import UUID

T = TypeVar('T')


class PaginationParams(BaseModel):
    """
    Standard pagination parameters for ALL list endpoints.
    
    Usage:
    @router.get("")
    async def list_items(
        pagination: PaginationParams = Depends(),
        ...
    )
    """
    page: int = Field(default=1, ge=1, le=1000, description="Page number (1-based)")
    page_size: int = Field(default=20, ge=1, le=100, description="Items per page")
    
    @property
    def offset(self) -> int:
        """Calculate offset from page number."""
        return (self.page - 1) * self.page_size
    
    @property
    def limit(self) -> int:
        """Alias for page_size for consistency with database queries."""
        return self.page_size


class SearchParams(BaseModel):
    """
    Standard search parameters for ALL list endpoints.
    
    Usage:
    @router.get("")
    async def list_items(
        search: SearchParams = Depends(),
        ...
    )
    """
    search: Optional[str] = Field(None, min_length=1, max_length=100, description="Search term")
    search_fields: Optional[List[str]] = Field(None, description="Fields to search in")
    
    @field_validator('search')
    @classmethod
    def clean_search(cls, v: Optional[str]) -> Optional[str]:
        """Clean and validate search term."""
        if v:
            v = v.strip()
            if len(v) < 1:
                return None
        return v


class DateRangeFilter(BaseModel):
    """Standard date range filter."""
    from_date: Optional[datetime] = Field(None, description="Start date (inclusive)")
    to_date: Optional[datetime] = Field(None, description="End date (inclusive)")
    
    @field_validator('to_date')
    @classmethod
    def validate_date_range(cls, v: Optional[datetime], values: Dict[str, Any]) -> Optional[datetime]:
        """Ensure to_date is after from_date."""
        from_date = values.get('from_date')
        if from_date and v and v < from_date:
            raise ValueError("to_date must be after from_date")
        return v


class SortParams(BaseModel):
    """
    Standard sorting parameters for ALL list endpoints.
    
    Usage:
    @router.get("")
    async def list_items(
        sort: SortParams = Depends(),
        ...
    )
    """
    sort_by: Optional[str] = Field(None, description="Field to sort by")
    sort_order: Optional[str] = Field("desc", pattern="^(asc|desc)$", description="Sort order")
    
    @property
    def is_ascending(self) -> bool:
        """Check if sort order is ascending."""
        return self.sort_order == "asc"


class PaginationMeta(BaseModel):
    """Standard pagination metadata in responses."""
    page: int = Field(..., description="Current page number")
    page_size: int = Field(..., description="Items per page")
    total: int = Field(..., description="Total number of items")
    total_pages: int = Field(..., description="Total number of pages")
    has_next: bool = Field(..., description="Whether there is a next page")
    has_prev: bool = Field(..., description="Whether there is a previous page")
    
    @classmethod
    def from_request(cls, page: int, page_size: int, total: int) -> "PaginationMeta":
        """Create pagination metadata from request parameters."""
        total_pages = (total + page_size - 1) // page_size if total > 0 else 1
        return cls(
            page=page,
            page_size=page_size,
            total=total,
            total_pages=total_pages,
            has_next=page < total_pages,
            has_prev=page > 1
        )


class ListResponse(BaseModel, Generic[T]):
    """
    Standard list response for ALL list endpoints.
    
    Usage:
    return ListResponse[ProposalItemResponse](
        items=items,
        pagination=PaginationMeta.from_request(page, page_size, total),
        message="Items retrieved successfully"
    )
    """
    success: bool = Field(default=True, description="Operation success status")
    message: str = Field(..., description="Response message")
    items: List[T] = Field(..., description="List of items")
    pagination: PaginationMeta = Field(..., description="Pagination metadata")
    filters_applied: Optional[Dict[str, Any]] = Field(None, description="Applied filters for transparency")
    
    class Config:
        json_schema_extra = {
            "example": {
                "success": True,
                "message": "Items retrieved successfully",
                "items": [],
                "pagination": {
                    "page": 1,
                    "page_size": 20,
                    "total": 100,
                    "total_pages": 5,
                    "has_next": True,
                    "has_prev": False
                },
                "filters_applied": {
                    "status": "active",
                    "search": "test"
                }
            }
        }


class BaseListFilters(BaseModel):
    """
    Base class for entity-specific filters.
    Extend this for each entity type.
    
    Example:
    class ProposalFilters(BaseListFilters):
        status: Optional[str] = None
        category: Optional[str] = None
        priority: Optional[str] = None
    """
    # Common filters across all entities
    created_by: Optional[UUID] = Field(None, description="Filter by creator")
    updated_by: Optional[UUID] = Field(None, description="Filter by last updater")
    is_active: Optional[bool] = Field(None, description="Filter by active status")
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert filters to dictionary, excluding None values."""
        return {k: v for k, v in self.model_dump().items() if v is not None}
    
    def has_filters(self) -> bool:
        """Check if any filters are applied."""
        return any(v is not None for v in self.model_dump().values())