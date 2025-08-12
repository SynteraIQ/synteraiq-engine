"""
Common validators for Pydantic schemas

Provides reusable validators for enum normalization and other common validations.
"""

from typing import Any, Optional
from pydantic import field_validator


def normalize_enum_validator(field_name: str):
    """
    Creates a field validator that normalizes enum values to lowercase.
    
    This handles cases where the database might have uppercase values
    but the Python enum expects lowercase.
    
    Args:
        field_name: Name of the field to validate
        
    Returns:
        A Pydantic field validator
    """
    @field_validator(field_name, mode='before')
    @classmethod
    def normalize(cls, v: Any) -> Any:
        """Normalize enum value to lowercase to handle case differences"""
        if isinstance(v, str):
            return v.lower()
        return v
    
    return normalize


def normalize_enum_uppercase_validator(field_name: str):
    """
    Creates a field validator that normalizes enum values to uppercase.
    
    This handles cases where the database might have lowercase values
    but the Python enum expects uppercase.
    
    Args:
        field_name: Name of the field to validate
        
    Returns:
        A Pydantic field validator
    """
    @field_validator(field_name, mode='before')
    @classmethod
    def normalize(cls, v: Any) -> Any:
        """Normalize enum value to uppercase to handle case differences"""
        if isinstance(v, str):
            return v.upper()
        return v
    
    return normalize