"""
Sorting Utilities - Handle sorting operations for search
"""

from typing import Any, Optional, List, Tuple
from sqlalchemy import asc, desc
from ..constants import SearchDefaults
from ..constants.field_mappings import get_sortable_fields, get_default_sort_field


class SortHelper:
    """Helper for sorting operations"""
    
    @staticmethod
    def get_sort_direction(order: str) -> Any:
        """
        Get SQLAlchemy sort direction function
        
        Args:
            order: Sort order string (asc/desc)
            
        Returns:
            SQLAlchemy sort function (asc or desc)
        """
        return asc if order.lower() == "asc" else desc
    
    @staticmethod
    def apply_sorting(
        query: Any,
        model_class: Any,
        sort_by: Optional[str] = None,
        sort_order: Optional[str] = None,
        entity_name: Optional[str] = None
    ) -> Any:
        """
        Apply sorting to SQLAlchemy query
        
        Args:
            query: SQLAlchemy query object
            model_class: Model class for the entity
            sort_by: Field to sort by
            sort_order: Sort order (asc/desc)
            entity_name: Entity name for default lookup
            
        Returns:
            Query with sorting applied
        """
        # Use defaults if not provided
        if not sort_by:
            sort_by = get_default_sort_field(entity_name) if entity_name else SearchDefaults.DEFAULT_SORT_FIELD
        
        if not sort_order:
            sort_order = SearchDefaults.DEFAULT_SORT_ORDER
        
        # Validate field exists on model
        if not hasattr(model_class, sort_by):
            # Fall back to default if field doesn't exist
            sort_by = SearchDefaults.DEFAULT_SORT_FIELD
            if not hasattr(model_class, sort_by):
                return query  # No sorting if default also doesn't exist
        
        # Apply sorting
        sort_func = SortHelper.get_sort_direction(sort_order)
        field = getattr(model_class, sort_by)
        
        return query.order_by(sort_func(field))
    
    @staticmethod
    def apply_multi_level_sorting(
        query: Any,
        model_class: Any,
        sort_configs: List[Tuple[str, str]]
    ) -> Any:
        """
        Apply multiple levels of sorting
        
        Args:
            query: SQLAlchemy query object
            model_class: Model class for the entity
            sort_configs: List of (field, order) tuples
            
        Returns:
            Query with multi-level sorting applied
        """
        for field_name, order in sort_configs:
            if hasattr(model_class, field_name):
                sort_func = SortHelper.get_sort_direction(order)
                field = getattr(model_class, field_name)
                query = query.order_by(sort_func(field))
        
        return query
    
    @staticmethod
    def build_sort_expression(
        model_class: Any,
        sort_by: str,
        sort_order: str = "asc"
    ) -> Optional[Any]:
        """
        Build a sort expression for a single field
        
        Args:
            model_class: Model class for the entity
            sort_by: Field to sort by
            sort_order: Sort order
            
        Returns:
            SQLAlchemy sort expression or None if field doesn't exist
        """
        if not hasattr(model_class, sort_by):
            return None
        
        sort_func = SortHelper.get_sort_direction(sort_order)
        field = getattr(model_class, sort_by)
        return sort_func(field)
    
    @staticmethod
    def get_available_sort_fields(entity_name: str) -> List[str]:
        """
        Get list of available sort fields for an entity
        
        Args:
            entity_name: Name of the entity
            
        Returns:
            List of sortable field names
        """
        return get_sortable_fields(entity_name) or []
    
    @staticmethod
    def is_field_sortable(entity_name: str, field_name: str) -> bool:
        """
        Check if a field is sortable for an entity
        
        Args:
            entity_name: Name of the entity
            field_name: Field name to check
            
        Returns:
            True if field is sortable
        """
        sortable_fields = get_sortable_fields(entity_name)
        if not sortable_fields:
            return True  # No restrictions if not defined
        return field_name in sortable_fields