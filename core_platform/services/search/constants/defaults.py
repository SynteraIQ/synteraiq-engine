"""
Search Defaults - Default values for search operations
"""

from typing import Dict, Any


class SearchDefaults:
    """Default configuration values for search operations"""
    
    # Pagination defaults
    DEFAULT_PAGE = 1
    DEFAULT_PAGE_SIZE = 20
    MIN_PAGE = 1
    MIN_PAGE_SIZE = 1
    MAX_PAGE_SIZE = 100
    MAX_RESULTS_LIMIT = 1000
    
    # Sorting defaults
    DEFAULT_SORT_ORDER = "desc"
    DEFAULT_SORT_FIELD = "created_at"
    
    # Search behavior
    DEFAULT_SEARCH_OPERATOR = "ilike"  # Case-insensitive by default
    MIN_SEARCH_TERM_LENGTH = 1
    MAX_SEARCH_TERM_LENGTH = 500
    
    # Cache settings (for future use)
    CACHE_TTL_SECONDS = 300  # 5 minutes
    CACHE_ENABLED = False  # Disabled by default
    
    # LLM integration (for future use)
    LLM_SEARCH_ENABLED = False
    LLM_RERANK_THRESHOLD = 0.7  # Confidence threshold for LLM reranking
    LLM_MAX_CONTEXT_LENGTH = 4000  # Max tokens for LLM context
    
    # Performance settings
    QUERY_TIMEOUT_SECONDS = 30
    MAX_CONCURRENT_SEARCHES = 10
    
    # Error messages
    ERROR_MESSAGES = {
        "INVALID_PAGE": "Page number must be >= 1",
        "INVALID_PAGE_SIZE": f"Page size must be between 1 and {MAX_PAGE_SIZE}",
        "SEARCH_TERM_TOO_SHORT": f"Search term must be at least {MIN_SEARCH_TERM_LENGTH} characters",
        "SEARCH_TERM_TOO_LONG": f"Search term cannot exceed {MAX_SEARCH_TERM_LENGTH} characters",
        "INVALID_OPERATOR": "Invalid search operator",
        "INVALID_SORT_ORDER": "Sort order must be 'asc' or 'desc'",
        "FIELD_NOT_SEARCHABLE": "Field is not searchable",
        "FIELD_NOT_SORTABLE": "Field is not sortable",
        "FIELD_NOT_FILTERABLE": "Field is not filterable",
    }
    
    # Response metadata keys
    META_KEYS = {
        "PAGINATION": "pagination",
        "APPLIED_FILTERS": "applied_filters",
        "SEARCH_TIME_MS": "search_time_ms",
        "TOTAL_COUNT": "total_count",
        "HAS_MORE": "has_more",
    }
    
    @classmethod
    def get_pagination_defaults(cls) -> Dict[str, Any]:
        """Get default pagination settings"""
        return {
            "page": cls.DEFAULT_PAGE,
            "page_size": cls.DEFAULT_PAGE_SIZE,
        }
    
    @classmethod
    def get_sort_defaults(cls) -> Dict[str, str]:
        """Get default sort settings"""
        return {
            "sort_by": cls.DEFAULT_SORT_FIELD,
            "sort_order": cls.DEFAULT_SORT_ORDER,
        }
    
    @classmethod
    def validate_page(cls, page: int) -> bool:
        """Validate page number"""
        return page >= cls.MIN_PAGE
    
    @classmethod
    def validate_page_size(cls, page_size: int) -> bool:
        """Validate page size"""
        return cls.MIN_PAGE_SIZE <= page_size <= cls.MAX_PAGE_SIZE
    
    @classmethod
    def validate_search_term(cls, term: str) -> bool:
        """Validate search term length"""
        if not term:
            return True  # Empty search is valid
        return cls.MIN_SEARCH_TERM_LENGTH <= len(term) <= cls.MAX_SEARCH_TERM_LENGTH