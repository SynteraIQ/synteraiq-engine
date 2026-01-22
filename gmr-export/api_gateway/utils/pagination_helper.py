"""
Pagination Helper - Common utilities for consistent pagination responses

Provides standardized pagination metadata for all API endpoints.
"""

from typing import Dict, Any, List, Optional


def build_pagination_meta(
    page: int,
    page_size: int,
    total: int,
    items_count: Optional[int] = None
) -> Dict[str, Any]:
    """
    Build standardized pagination metadata.

    Args:
        page: Current page number (1-based)
        page_size: Items per page
        total: Total number of items across all pages
        items_count: Actual items returned (optional, defaults to page_size or less for last page)

    Returns:
        Dictionary with pagination metadata

    Example:
        {
            "page": 1,
            "page_size": 20,
            "total": 150,
            "total_pages": 8,
            "has_next": True,
            "has_prev": False
        }
    """
    total_pages = (total + page_size - 1) // page_size if page_size > 0 else 1
    
    return {
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_pages": total_pages,
        "has_next": page < total_pages,
        "has_prev": page > 1
    }


def build_paginated_response(
    handler,
    data: List[Any],
    message: str,
    page: int,
    page_size: int,
    total: int,
    filters_applied: Optional[Dict[str, Any]] = None,
    additional_meta: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Build a complete paginated response with standard format.

    Args:
        handler: ServiceHandler instance
        data: List of items to return
        message: Success message
        page: Current page number
        page_size: Items per page
        total: Total count across all pages
        filters_applied: Optional dict of applied filters
        additional_meta: Optional additional metadata

    Returns:
        Standardized success response

    Example:
        {
            "success": true,
            "data": [...],
            "message": "Retrieved 20 items",
            "meta": {
                "pagination": { page, page_size, total, ... },
                "filters_applied": { ... }
            }
        }
    """
    meta = {
        "pagination": build_pagination_meta(page, page_size, total)
    }
    
    if filters_applied:
        meta["filters_applied"] = filters_applied
    
    if additional_meta:
        meta.update(additional_meta)
    
    return handler.success_response(
        data=data,
        message=message,
        meta=meta
    )
