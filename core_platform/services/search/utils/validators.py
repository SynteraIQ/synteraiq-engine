"""
Search Validators - Validation logic for search operations
"""

from typing import List, Dict, Any, Optional, Tuple
from uuid import UUID
from ..constants import SearchDefaults, SearchOperator, FieldType
from ..constants.field_mappings import (
    get_searchable_fields,
    get_sortable_fields,
    get_filterable_fields,
    get_field_type,
    get_enum_values
)


class SearchValidator:
    """Validator for search parameters"""
    
    @staticmethod
    def validate_search_term(term: Optional[str]) -> Tuple[bool, Optional[str]]:
        """
        Validate search term
        
        Returns:
            Tuple of (is_valid, error_message)
        """
        if not term:
            return True, None
            
        if not SearchDefaults.validate_search_term(term):
            if len(term) < SearchDefaults.MIN_SEARCH_TERM_LENGTH:
                return False, SearchDefaults.ERROR_MESSAGES["SEARCH_TERM_TOO_SHORT"]
            else:
                return False, SearchDefaults.ERROR_MESSAGES["SEARCH_TERM_TOO_LONG"]
        
        return True, None
    
    @staticmethod
    def validate_sort_order(order: str) -> Tuple[bool, Optional[str]]:
        """
        Validate sort order
        
        Returns:
            Tuple of (is_valid, error_message)
        """
        if order.lower() not in ["asc", "desc"]:
            return False, SearchDefaults.ERROR_MESSAGES["INVALID_SORT_ORDER"]
        return True, None
    
    @staticmethod
    def validate_searchable_fields(
        entity_name: str,
        fields: List[str]
    ) -> Tuple[bool, Optional[str]]:
        """
        Validate if fields are searchable for entity
        
        Returns:
            Tuple of (is_valid, error_message)
        """
        searchable = get_searchable_fields(entity_name)
        if not searchable:
            return True, None  # No restrictions if not defined
            
        invalid_fields = [f for f in fields if f not in searchable]
        if invalid_fields:
            return False, f"Fields not searchable: {', '.join(invalid_fields)}"
        
        return True, None
    
    @staticmethod
    def validate_sortable_field(
        entity_name: str,
        field: str
    ) -> Tuple[bool, Optional[str]]:
        """
        Validate if field is sortable for entity
        
        Returns:
            Tuple of (is_valid, error_message)
        """
        sortable = get_sortable_fields(entity_name)
        if not sortable:
            return True, None  # No restrictions if not defined
            
        if field not in sortable:
            return False, f"Field '{field}' is not sortable"
        
        return True, None
    
    @staticmethod
    def validate_filter(
        entity_name: str,
        field: str,
        operator: str,
        value: Any
    ) -> Tuple[bool, Optional[str]]:
        """
        Validate a filter operation
        
        Returns:
            Tuple of (is_valid, error_message)
        """
        # Check if field is filterable
        filterable = get_filterable_fields(entity_name)
        if filterable and field not in filterable:
            return False, f"Field '{field}' is not filterable"
        
        # Validate operator
        try:
            op = SearchOperator(operator)
        except ValueError:
            return False, SearchDefaults.ERROR_MESSAGES["INVALID_OPERATOR"]
        
        # Get field type and validate operator compatibility
        field_type_str = get_field_type(entity_name, field)
        field_type = FieldType(field_type_str)
        
        allowed_ops = field_type.get_allowed_operators()
        if operator not in allowed_ops:
            return False, f"Operator '{operator}' not allowed for field type '{field_type_str}'"
        
        # Validate value based on operator requirements
        if op.requires_value() and value is None:
            return False, f"Operator '{operator}' requires a value"
        
        if op.requires_list_value() and not isinstance(value, list):
            return False, f"Operator '{operator}' requires a list value"
        
        if op.requires_range_value():
            if not isinstance(value, (list, tuple)) or len(value) != 2:
                return False, f"Operator '{operator}' requires two values [min, max]"
        
        # Validate value type
        if value is not None and not op.requires_list_value():
            if not field_type.validate_value(value):
                return False, f"Invalid value type for field '{field}'"
        
        # Validate enum values if applicable
        if field_type_str == "enum":
            enum_values = get_enum_values(entity_name, field)
            if enum_values:
                values_to_check = value if isinstance(value, list) else [value]
                invalid_values = [v for v in values_to_check if v not in enum_values]
                if invalid_values:
                    return False, f"Invalid enum values: {invalid_values}. Allowed: {enum_values}"
        
        return True, None
    
    @staticmethod
    def validate_filters(
        entity_name: str,
        filters: List[Dict[str, Any]]
    ) -> Tuple[bool, List[str]]:
        """
        Validate multiple filters
        
        Returns:
            Tuple of (all_valid, list_of_errors)
        """
        errors = []
        
        for filter_item in filters:
            field = filter_item.get("field")
            operator = filter_item.get("operator", "eq")
            value = filter_item.get("value")
            
            if not field:
                errors.append("Filter missing 'field' parameter")
                continue
            
            is_valid, error = SearchValidator.validate_filter(
                entity_name, field, operator, value
            )
            
            if not is_valid:
                errors.append(f"{field}: {error}")
        
        return len(errors) == 0, errors
    
    @staticmethod
    def validate_search_request(
        entity_name: str,
        search_term: Optional[str] = None,
        search_fields: Optional[List[str]] = None,
        filters: Optional[List[Dict[str, Any]]] = None,
        sort_by: Optional[str] = None,
        sort_order: Optional[str] = None,
        page: int = 1,
        page_size: int = 20
    ) -> Tuple[bool, List[str]]:
        """
        Validate complete search request
        
        Returns:
            Tuple of (is_valid, list_of_errors)
        """
        errors = []
        
        # Validate pagination
        from .pagination import PaginationHelper
        is_valid, error = PaginationHelper.validate_pagination(page, page_size)
        if not is_valid:
            errors.append(error)
        
        # Validate search term
        is_valid, error = SearchValidator.validate_search_term(search_term)
        if not is_valid:
            errors.append(error)
        
        # Validate searchable fields
        if search_fields:
            is_valid, error = SearchValidator.validate_searchable_fields(
                entity_name, search_fields
            )
            if not is_valid:
                errors.append(error)
        
        # Validate sort
        if sort_by:
            is_valid, error = SearchValidator.validate_sortable_field(entity_name, sort_by)
            if not is_valid:
                errors.append(error)
        
        if sort_order:
            is_valid, error = SearchValidator.validate_sort_order(sort_order)
            if not is_valid:
                errors.append(error)
        
        # Validate filters
        if filters:
            is_valid, filter_errors = SearchValidator.validate_filters(entity_name, filters)
            errors.extend(filter_errors)
        
        return len(errors) == 0, errors