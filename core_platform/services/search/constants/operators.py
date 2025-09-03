"""
Search Operators - Defines all supported search operators
"""

from enum import Enum
from typing import List


class SearchOperator(str, Enum):
    """Enumeration of supported search operators"""
    
    # Equality operators
    EQUALS = "eq"
    NOT_EQUALS = "ne"
    
    # Comparison operators
    GREATER_THAN = "gt"
    LESS_THAN = "lt"
    GREATER_THAN_OR_EQUAL = "gte"
    LESS_THAN_OR_EQUAL = "lte"
    
    # Collection operators
    IN = "in"
    NOT_IN = "not_in"
    
    # String operators
    LIKE = "like"
    ILIKE = "ilike"  # Case-insensitive like
    STARTS_WITH = "starts_with"
    ENDS_WITH = "ends_with"
    CONTAINS = "contains"
    
    # Range operators
    BETWEEN = "between"
    
    # Null operators
    IS_NULL = "is_null"
    IS_NOT_NULL = "is_not_null"
    
    @classmethod
    def get_all(cls) -> List[str]:
        """Get all operator values"""
        return [op.value for op in cls]
    
    @classmethod
    def get_text_operators(cls) -> List[str]:
        """Get operators suitable for text fields"""
        return [
            cls.EQUALS.value,
            cls.NOT_EQUALS.value,
            cls.LIKE.value,
            cls.ILIKE.value,
            cls.STARTS_WITH.value,
            cls.ENDS_WITH.value,
            cls.CONTAINS.value,
            cls.IS_NULL.value,
            cls.IS_NOT_NULL.value,
        ]
    
    @classmethod
    def get_numeric_operators(cls) -> List[str]:
        """Get operators suitable for numeric fields"""
        return [
            cls.EQUALS.value,
            cls.NOT_EQUALS.value,
            cls.GREATER_THAN.value,
            cls.LESS_THAN.value,
            cls.GREATER_THAN_OR_EQUAL.value,
            cls.LESS_THAN_OR_EQUAL.value,
            cls.BETWEEN.value,
            cls.IN.value,
            cls.NOT_IN.value,
            cls.IS_NULL.value,
            cls.IS_NOT_NULL.value,
        ]
    
    @classmethod
    def get_date_operators(cls) -> List[str]:
        """Get operators suitable for date fields"""
        return [
            cls.EQUALS.value,
            cls.NOT_EQUALS.value,
            cls.GREATER_THAN.value,
            cls.LESS_THAN.value,
            cls.GREATER_THAN_OR_EQUAL.value,
            cls.LESS_THAN_OR_EQUAL.value,
            cls.BETWEEN.value,
            cls.IS_NULL.value,
            cls.IS_NOT_NULL.value,
        ]
    
    @classmethod
    def get_boolean_operators(cls) -> List[str]:
        """Get operators suitable for boolean fields"""
        return [
            cls.EQUALS.value,
            cls.NOT_EQUALS.value,
            cls.IS_NULL.value,
            cls.IS_NOT_NULL.value,
        ]
    
    def requires_value(self) -> bool:
        """Check if operator requires a value"""
        return self not in [self.IS_NULL, self.IS_NOT_NULL]
    
    def requires_list_value(self) -> bool:
        """Check if operator requires a list value"""
        return self in [self.IN, self.NOT_IN]
    
    def requires_range_value(self) -> bool:
        """Check if operator requires a range (tuple) value"""
        return self == self.BETWEEN