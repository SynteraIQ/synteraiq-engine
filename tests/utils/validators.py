"""
Validation utilities for testing.
"""

from typing import Any, Optional
from datetime import datetime
from uuid import UUID
import re


def validate_datetime(value: Any, format: str = "%Y-%m-%dT%H:%M:%S") -> bool:
    """
    Validate that a value is a valid datetime string.
    
    Args:
        value: Value to validate
        format: Expected datetime format
        
    Returns:
        True if valid, False otherwise
    """
    if not isinstance(value, str):
        return False
    
    try:
        # Handle ISO format with timezone
        if "T" in value:
            # Remove microseconds and timezone info for validation
            clean_value = value.split(".")[0].split("+")[0].split("Z")[0]
            datetime.strptime(clean_value, format)
        else:
            datetime.strptime(value, format)
        return True
    except (ValueError, AttributeError):
        return False


def validate_uuid(value: Any) -> bool:
    """
    Validate that a value is a valid UUID.
    
    Args:
        value: Value to validate
        
    Returns:
        True if valid, False otherwise
    """
    if not isinstance(value, str):
        return False
    
    try:
        UUID(value)
        return True
    except (ValueError, AttributeError):
        return False


def validate_email(value: Any) -> bool:
    """
    Validate that a value is a valid email address.
    
    Args:
        value: Value to validate
        
    Returns:
        True if valid, False otherwise
    """
    if not isinstance(value, str):
        return False
    
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return bool(re.match(pattern, value))


def validate_slug(value: Any) -> bool:
    """
    Validate that a value is a valid slug.
    
    Args:
        value: Value to validate
        
    Returns:
        True if valid, False otherwise
    """
    if not isinstance(value, str):
        return False
    
    pattern = r'^[a-z0-9]+(?:-[a-z0-9]+)*$'
    return bool(re.match(pattern, value))


def validate_url(value: Any) -> bool:
    """
    Validate that a value is a valid URL.
    
    Args:
        value: Value to validate
        
    Returns:
        True if valid, False otherwise
    """
    if not isinstance(value, str):
        return False
    
    pattern = r'^https?://[^\s/$.?#].[^\s]*$'
    return bool(re.match(pattern, value, re.IGNORECASE))


def validate_json_structure(
    data: dict,
    required_fields: list,
    optional_fields: Optional[list] = None
) -> tuple[bool, Optional[str]]:
    """
    Validate JSON structure has required and optional fields.
    
    Args:
        data: JSON data to validate
        required_fields: List of required field names
        optional_fields: List of optional field names
        
    Returns:
        Tuple of (is_valid, error_message)
    """
    if not isinstance(data, dict):
        return False, "Data must be a dictionary"
    
    # Check required fields
    missing = [f for f in required_fields if f not in data]
    if missing:
        return False, f"Missing required fields: {missing}"
    
    # Check for unexpected fields
    if optional_fields is not None:
        all_allowed = set(required_fields) | set(optional_fields)
        unexpected = [f for f in data.keys() if f not in all_allowed]
        if unexpected:
            return False, f"Unexpected fields: {unexpected}"
    
    return True, None


def validate_pagination(data: dict) -> tuple[bool, Optional[str]]:
    """
    Validate pagination response structure.
    
    Args:
        data: Response data
        
    Returns:
        Tuple of (is_valid, error_message)
    """
    required = ["items", "total", "page", "page_size", "total_pages"]
    missing = [f for f in required if f not in data]
    
    if missing:
        return False, f"Missing pagination fields: {missing}"
    
    # Validate types
    if not isinstance(data["items"], list):
        return False, "Items must be a list"
    
    if not isinstance(data["total"], int) or data["total"] < 0:
        return False, "Total must be a non-negative integer"
    
    if not isinstance(data["page"], int) or data["page"] < 1:
        return False, "Page must be a positive integer"
    
    if not isinstance(data["page_size"], int) or data["page_size"] < 1:
        return False, "Page size must be a positive integer"
    
    if not isinstance(data["total_pages"], int) or data["total_pages"] < 0:
        return False, "Total pages must be a non-negative integer"
    
    # Validate pagination math
    if data["total"] > 0:
        expected_pages = (data["total"] + data["page_size"] - 1) // data["page_size"]
        if data["total_pages"] != expected_pages:
            return False, f"Invalid total_pages: expected {expected_pages}, got {data['total_pages']}"
    
    # Validate items count
    items_count = len(data["items"])
    if data["page"] < data["total_pages"]:
        if items_count != data["page_size"]:
            return False, f"Expected {data['page_size']} items on non-last page, got {items_count}"
    elif data["page"] == data["total_pages"] and data["total"] > 0:
        expected_last_page_items = data["total"] % data["page_size"] or data["page_size"]
        if items_count != expected_last_page_items:
            return False, f"Expected {expected_last_page_items} items on last page, got {items_count}"
    
    return True, None


def validate_error_response(data: dict) -> tuple[bool, Optional[str]]:
    """
    Validate error response structure.
    
    Args:
        data: Response data
        
    Returns:
        Tuple of (is_valid, error_message)
    """
    if "detail" not in data:
        return False, "Missing 'detail' field in error response"
    
    detail = data["detail"]
    
    # Allow simple string errors
    if isinstance(detail, str):
        return True, None
    
    # Validate structured error
    if not isinstance(detail, dict):
        return False, "Detail must be string or dictionary"
    
    required = ["code", "message"]
    missing = [f for f in required if f not in detail]
    
    if missing:
        return False, f"Missing error fields: {missing}"
    
    return True, None