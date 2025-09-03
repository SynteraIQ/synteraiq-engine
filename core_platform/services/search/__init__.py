"""
Search Subsystem - Modular search functionality for SynteraIQ

This package provides a modular, extensible search system that can be used
across different entities with support for future LLM integration.
"""

from .constants import (
    SearchOperator,
    SearchDefaults,
    FieldType,
    SEARCHABLE_FIELDS,
    SORTABLE_FIELDS,
    DEFAULT_SORT_FIELDS,
    FILTERABLE_FIELDS
)

from .utils import (
    PaginationHelper,
    SearchValidator,
    TextSearchHelper,
    SortHelper
)

from .core import (
    QueryBuilder,
    FilterProcessor,
    ResultTransformer
)

__all__ = [
    # Constants
    'SearchOperator',
    'SearchDefaults',
    'FieldType',
    'SEARCHABLE_FIELDS',
    'SORTABLE_FIELDS',
    'DEFAULT_SORT_FIELDS',
    'FILTERABLE_FIELDS',
    
    # Utils
    'PaginationHelper',
    'SearchValidator',
    'TextSearchHelper',
    'SortHelper',
    
    # Core
    'QueryBuilder',
    'FilterProcessor',
    'ResultTransformer',
]