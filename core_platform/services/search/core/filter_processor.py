"""
Filter Processor - Process and apply filters to queries
"""

from typing import List, Dict, Any, Optional, Type, Tuple
from datetime import datetime, date
from uuid import UUID
from ..constants import SearchOperator, FieldType
from ..constants.field_mappings import get_field_type, get_enum_values


class FilterProcessor:
    """Process filter operations for search"""
    
    @staticmethod
    def parse_filter_value(
        value: Any,
        field_type: str,
        operator: str
    ) -> Any:
        """
        Parse and convert filter value based on field type
        
        Args:
            value: Raw filter value
            field_type: Type of the field
            operator: Filter operator
            
        Returns:
            Parsed value
        """
        if value is None:
            return None
        
        # Handle list values for IN/NOT_IN operators
        if operator in ['in', 'not_in']:
            if not isinstance(value, list):
                value = [value]
            return [FilterProcessor._convert_single_value(v, field_type) for v in value]
        
        # Handle range values for BETWEEN operator
        if operator == 'between':
            if isinstance(value, (list, tuple)) and len(value) == 2:
                return [
                    FilterProcessor._convert_single_value(value[0], field_type),
                    FilterProcessor._convert_single_value(value[1], field_type)
                ]
            return value
        
        # Single value conversion
        return FilterProcessor._convert_single_value(value, field_type)
    
    @staticmethod
    def _convert_single_value(value: Any, field_type: str) -> Any:
        """
        Convert a single value based on field type
        
        Args:
            value: Value to convert
            field_type: Target field type
            
        Returns:
            Converted value
        """
        if value is None:
            return None
        
        try:
            if field_type == 'integer':
                return int(value)
            elif field_type in ['float', 'decimal']:
                return float(value)
            elif field_type == 'boolean':
                if isinstance(value, bool):
                    return value
                if isinstance(value, str):
                    return value.lower() in ['true', '1', 'yes']
                return bool(value)
            elif field_type == 'uuid':
                if isinstance(value, UUID):
                    return value
                return UUID(str(value))
            elif field_type == 'date':
                if isinstance(value, date):
                    return value
                if isinstance(value, datetime):
                    return value.date()
                if isinstance(value, str):
                    return datetime.fromisoformat(value.replace('Z', '+00:00')).date()
            elif field_type == 'datetime':
                if isinstance(value, datetime):
                    return value
                if isinstance(value, str):
                    return datetime.fromisoformat(value.replace('Z', '+00:00'))
            else:
                return str(value)
        except (ValueError, TypeError):
            return value  # Return as-is if conversion fails
    
    @staticmethod
    def normalize_filters(
        filters: List[Dict[str, Any]],
        entity_name: str
    ) -> List[Dict[str, Any]]:
        """
        Normalize and process filters
        
        Args:
            filters: Raw filter list
            entity_name: Entity name for field type lookup
            
        Returns:
            Normalized filter list
        """
        normalized = []
        
        for filter_item in filters:
            field = filter_item.get('field')
            operator = filter_item.get('operator', 'eq')
            value = filter_item.get('value')
            
            if not field:
                continue
            
            # Get field type
            field_type = get_field_type(entity_name, field)
            
            # Parse value based on field type
            parsed_value = FilterProcessor.parse_filter_value(value, field_type, operator)
            
            normalized.append({
                'field': field,
                'operator': operator,
                'value': parsed_value,
                'field_type': field_type
            })
        
        return normalized
    
    @staticmethod
    def group_filters_by_field(
        filters: List[Dict[str, Any]]
    ) -> Dict[str, List[Dict[str, Any]]]:
        """
        Group filters by field name
        
        Args:
            filters: List of filters
            
        Returns:
            Dictionary mapping field names to their filters
        """
        grouped = {}
        for filter_item in filters:
            field = filter_item.get('field')
            if field:
                if field not in grouped:
                    grouped[field] = []
                grouped[field].append(filter_item)
        
        return grouped
    
    @staticmethod
    def merge_filter_conditions(
        filters: List[Dict[str, Any]],
        logic: str = "AND"
    ) -> Optional[Dict[str, Any]]:
        """
        Merge multiple filter conditions for the same field
        
        Args:
            filters: List of filters for the same field
            logic: Combination logic (AND/OR)
            
        Returns:
            Merged filter or None
        """
        if not filters:
            return None
        
        if len(filters) == 1:
            return filters[0]
        
        # For multiple filters on same field, need to determine logic
        # This is a simplified version - could be extended
        field = filters[0]['field']
        
        # Collect all values
        values = []
        operators = set()
        
        for f in filters:
            values.append(f['value'])
            operators.add(f['operator'])
        
        # If all operators are equals, convert to IN
        if operators == {'eq'}:
            return {
                'field': field,
                'operator': 'in',
                'value': values
            }
        
        # For now, return first filter (could be extended with complex logic)
        return filters[0]
    
    @staticmethod
    def apply_default_filters(
        filters: List[Dict[str, Any]],
        defaults: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """
        Apply default filters if not already specified
        
        Args:
            filters: Existing filters
            defaults: Default filters to apply
            
        Returns:
            Combined filter list
        """
        # Get fields already being filtered
        existing_fields = {f.get('field') for f in filters}
        
        # Add defaults for fields not already filtered
        combined = filters.copy()
        for field, value in defaults.items():
            if field not in existing_fields:
                combined.append({
                    'field': field,
                    'operator': 'eq',
                    'value': value
                })
        
        return combined
    
    @staticmethod
    def extract_special_filters(
        filters: List[Dict[str, Any]]
    ) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """
        Extract special filters that need custom handling
        
        Args:
            filters: All filters
            
        Returns:
            Tuple of (regular_filters, special_filters)
        """
        regular = []
        special = {}
        
        for filter_item in filters:
            field = filter_item.get('field')
            
            # Check for special fields that need custom handling
            if field in ['deleted_at', 'is_deleted']:
                special['soft_delete'] = filter_item
            elif field in ['version', 'version_number']:
                special['version'] = filter_item
            else:
                regular.append(filter_item)
        
        return regular, special