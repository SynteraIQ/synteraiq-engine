"""
Custom assertion utilities for testing.
"""

from typing import Any, Dict, List, Optional, Type
from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, ValidationError


def assert_response_schema(data: Dict[str, Any], schema_class: Type[BaseModel]) -> BaseModel:
    """
    Assert that data matches a Pydantic schema.
    
    Args:
        data: Response data dictionary
        schema_class: Pydantic model class
        
    Returns:
        Validated model instance
        
    Raises:
        AssertionError: If validation fails
    """
    try:
        return schema_class.model_validate(data)
    except ValidationError as e:
        raise AssertionError(f"Schema validation failed: {e}")


def assert_error_response(
    data: Dict[str, Any],
    status_code: int,
    error_code: str,
    field: Optional[str] = None,
    message_contains: Optional[str] = None
):
    """
    Assert error response structure.
    
    Args:
        data: Response data
        status_code: Expected HTTP status code
        error_code: Expected error code
        field: Optional field that caused error
        message_contains: Optional substring that should be in message
    """
    detail = data.get("detail", {})
    
    if isinstance(detail, str):
        assert error_code in detail or (message_contains and message_contains in detail), \
            f"Expected error code '{error_code}' or message containing '{message_contains}' in '{detail}'"
    else:
        assert detail.get("code") == error_code, \
            f"Expected error code '{error_code}', got '{detail.get('code')}'"
        
        if field:
            assert detail.get("field") == field, \
                f"Expected field '{field}', got '{detail.get('field')}'"
        
        if message_contains:
            assert message_contains in detail.get("message", ""), \
                f"Expected message to contain '{message_contains}', got '{detail.get('message')}'"


def assert_datetime_format(value: str, format: str = "%Y-%m-%dT%H:%M:%S"):
    """
    Assert that a string is a valid datetime in the expected format.
    
    Args:
        value: DateTime string
        format: Expected format (default ISO format)
    """
    try:
        datetime.strptime(value.split(".")[0], format)  # Remove microseconds
    except ValueError as e:
        raise AssertionError(f"Invalid datetime format: {e}")


def assert_uuid_format(value: str):
    """
    Assert that a string is a valid UUID.
    
    Args:
        value: UUID string
    """
    try:
        UUID(value)
    except ValueError as e:
        raise AssertionError(f"Invalid UUID format: {e}")


def assert_pagination_response(
    data: Dict[str, Any],
    expected_page: int = 1,
    expected_page_size: Optional[int] = None,
    min_items: Optional[int] = None,
    max_items: Optional[int] = None
):
    """
    Assert pagination response structure.
    
    Args:
        data: Response data
        expected_page: Expected page number
        expected_page_size: Expected page size
        min_items: Minimum number of items
        max_items: Maximum number of items
    """
    assert "items" in data, "Missing 'items' in pagination response"
    assert "total" in data, "Missing 'total' in pagination response"
    assert "page" in data, "Missing 'page' in pagination response"
    assert "page_size" in data, "Missing 'page_size' in pagination response"
    assert "total_pages" in data, "Missing 'total_pages' in pagination response"
    
    assert data["page"] == expected_page, f"Expected page {expected_page}, got {data['page']}"
    
    if expected_page_size:
        assert data["page_size"] == expected_page_size, \
            f"Expected page_size {expected_page_size}, got {data['page_size']}"
    
    items_count = len(data["items"])
    
    if min_items is not None:
        assert items_count >= min_items, \
            f"Expected at least {min_items} items, got {items_count}"
    
    if max_items is not None:
        assert items_count <= max_items, \
            f"Expected at most {max_items} items, got {items_count}"
    
    # Validate pagination math
    if data["total"] > 0:
        expected_pages = (data["total"] + data["page_size"] - 1) // data["page_size"]
        assert data["total_pages"] == expected_pages, \
            f"Invalid total_pages calculation: expected {expected_pages}, got {data['total_pages']}"


def assert_contains_fields(data: Dict[str, Any], required_fields: List[str]):
    """
    Assert that all required fields are present in data.
    
    Args:
        data: Data dictionary
        required_fields: List of required field names
    """
    missing_fields = [field for field in required_fields if field not in data]
    assert not missing_fields, f"Missing required fields: {missing_fields}"


def assert_field_type(data: Dict[str, Any], field: str, expected_type: type):
    """
    Assert that a field has the expected type.
    
    Args:
        data: Data dictionary
        field: Field name
        expected_type: Expected Python type
    """
    assert field in data, f"Field '{field}' not found in data"
    assert isinstance(data[field], expected_type), \
        f"Field '{field}' expected type {expected_type.__name__}, got {type(data[field]).__name__}"


def assert_enum_value(value: str, allowed_values: List[str]):
    """
    Assert that a value is one of the allowed enum values.
    
    Args:
        value: Value to check
        allowed_values: List of allowed values
    """
    assert value in allowed_values, \
        f"Value '{value}' not in allowed values: {allowed_values}"