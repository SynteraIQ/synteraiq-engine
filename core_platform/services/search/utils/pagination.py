"""
Pagination Utilities - Handle pagination logic for search operations
"""

from typing import Dict, Any, Tuple, Optional
from math import ceil
from ..constants import SearchDefaults


class PaginationHelper:
    """Helper class for pagination operations"""
    
    @staticmethod
    def validate_pagination(page: int, page_size: int) -> Tuple[bool, Optional[str]]:
        """
        Validate pagination parameters
        
        Returns:
            Tuple of (is_valid, error_message)
        """
        if not SearchDefaults.validate_page(page):
            return False, SearchDefaults.ERROR_MESSAGES["INVALID_PAGE"]
        
        if not SearchDefaults.validate_page_size(page_size):
            return False, SearchDefaults.ERROR_MESSAGES["INVALID_PAGE_SIZE"]
        
        return True, None
    
    @staticmethod
    def calculate_offset(page: int, page_size: int) -> int:
        """Calculate offset for database query"""
        return (page - 1) * page_size
    
    @staticmethod
    def calculate_total_pages(total_count: int, page_size: int) -> int:
        """Calculate total number of pages"""
        if total_count == 0:
            return 0
        return ceil(total_count / page_size)
    
    @staticmethod
    def has_next_page(page: int, total_pages: int) -> bool:
        """Check if there's a next page"""
        return page < total_pages
    
    @staticmethod
    def has_previous_page(page: int) -> bool:
        """Check if there's a previous page"""
        return page > 1
    
    @staticmethod
    def get_pagination_metadata(
        page: int,
        page_size: int,
        total_count: int,
        items_count: int
    ) -> Dict[str, Any]:
        """
        Generate pagination metadata
        
        Args:
            page: Current page number
            page_size: Items per page
            total_count: Total number of items
            items_count: Number of items in current page
            
        Returns:
            Dictionary with pagination metadata
        """
        total_pages = PaginationHelper.calculate_total_pages(total_count, page_size)
        
        return {
            "page": page,
            "page_size": page_size,
            "total_count": total_count,
            "total_pages": total_pages,
            "has_next": PaginationHelper.has_next_page(page, total_pages),
            "has_previous": PaginationHelper.has_previous_page(page),
            "items_in_page": items_count,
            "offset": PaginationHelper.calculate_offset(page, page_size)
        }
    
    @staticmethod
    def apply_pagination_to_query(query: Any, page: int, page_size: int) -> Any:
        """
        Apply pagination to SQLAlchemy query
        
        Args:
            query: SQLAlchemy query object
            page: Page number
            page_size: Items per page
            
        Returns:
            Query with limit and offset applied
        """
        offset = PaginationHelper.calculate_offset(page, page_size)
        return query.limit(page_size).offset(offset)