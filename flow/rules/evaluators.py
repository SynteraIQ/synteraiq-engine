"""
Reusable evaluators for rule conditions.

This module provides condition evaluation functions for the rule engine,
supporting various comparison operators and data types.
"""
from typing import Any, Union, List, Optional
from decimal import Decimal
from datetime import datetime, date
import re
import logging

logger = logging.getLogger(__name__)


class UnsupportedOperatorError(Exception):
    """Raised when an unsupported operator is used."""
    pass


class EvaluationError(Exception):
    """Raised when evaluation fails due to type or value issues."""
    pass


def evaluate_condition(
    field_value: Any,
    operator: str,
    target_value: Any
) -> bool:
    """
    Evaluate a single condition.
    
    Args:
        field_value: The actual value from context
        operator: The comparison operator
        target_value: The expected/target value from rule
        
    Returns:
        True if condition is met, False otherwise
        
    Raises:
        UnsupportedOperatorError: If operator is not supported
        EvaluationError: If evaluation fails due to type issues
    """
    # Normalize operator to lowercase
    operator = operator.lower().replace(" ", "_")
    
    # Log evaluation
    logger.debug(
        f"Evaluating: {field_value} {operator} {target_value} "
        f"(types: {type(field_value).__name__}, {type(target_value).__name__})"
    )
    
    try:
        # Handle None values
        if field_value is None:
            return _evaluate_none(field_value, operator, target_value)
        
        # Dispatch to appropriate evaluator
        if operator == "equals":
            result = _evaluate_equals(field_value, target_value)
        elif operator == "not_equals":
            result = _evaluate_not_equals(field_value, target_value)
        elif operator == "greater_than":
            result = _evaluate_greater_than(field_value, target_value)
        elif operator == "less_than":
            result = _evaluate_less_than(field_value, target_value)
        elif operator == "greater_than_or_equal":
            result = _evaluate_greater_than_or_equal(field_value, target_value)
        elif operator == "less_than_or_equal":
            result = _evaluate_less_than_or_equal(field_value, target_value)
        elif operator == "in":
            result = _evaluate_in(field_value, target_value)
        elif operator == "not_in":
            result = _evaluate_not_in(field_value, target_value)
        elif operator == "contains":
            result = _evaluate_contains(field_value, target_value)
        elif operator == "not_contains":
            result = _evaluate_not_contains(field_value, target_value)
        elif operator == "starts_with":
            result = _evaluate_starts_with(field_value, target_value)
        elif operator == "ends_with":
            result = _evaluate_ends_with(field_value, target_value)
        elif operator == "matches":
            result = _evaluate_matches(field_value, target_value)
        elif operator == "exists":
            result = _evaluate_exists(field_value, target_value)
        elif operator == "not_exists":
            result = _evaluate_not_exists(field_value, target_value)
        elif operator == "is_empty":
            result = _evaluate_is_empty(field_value, target_value)
        elif operator == "is_not_empty":
            result = _evaluate_is_not_empty(field_value, target_value)
        elif operator == "between":
            result = _evaluate_between(field_value, target_value)
        elif operator == "not_between":
            result = _evaluate_not_between(field_value, target_value)
        else:
            raise UnsupportedOperatorError(f"Unsupported operator: {operator}")
        
        logger.debug(f"Evaluation result: {result}")
        return result
        
    except (TypeError, ValueError) as e:
        raise EvaluationError(
            f"Failed to evaluate {field_value} {operator} {target_value}: {str(e)}"
        )


# ============================================================================
# Individual Evaluator Functions
# ============================================================================

def _evaluate_none(field_value: None, operator: str, target_value: Any) -> bool:
    """Handle None value evaluation."""
    if operator in ["exists", "not_exists"]:
        return operator == "not_exists"
    elif operator == "equals":
        return target_value is None
    elif operator == "not_equals":
        return target_value is not None
    elif operator in ["is_empty", "is_not_empty"]:
        return operator == "is_empty"
    else:
        # For comparison operators, None is treated as not meeting condition
        return False


def _evaluate_equals(field_value: Any, target_value: Any) -> bool:
    """Evaluate equality with type coercion."""
    # Try direct comparison first
    if field_value == target_value:
        return True
    
    # Try type coercion for common cases
    try:
        # String comparison (case-insensitive option)
        if isinstance(field_value, str) and isinstance(target_value, str):
            return field_value.lower() == target_value.lower()
        
        # Numeric comparison
        if _is_numeric(field_value) and _is_numeric(target_value):
            return _to_decimal(field_value) == _to_decimal(target_value)
        
        # Boolean comparison
        if isinstance(field_value, bool) or isinstance(target_value, bool):
            return _to_bool(field_value) == _to_bool(target_value)
            
    except (ValueError, TypeError):
        pass
    
    return False


def _evaluate_not_equals(field_value: Any, target_value: Any) -> bool:
    """Evaluate inequality."""
    return not _evaluate_equals(field_value, target_value)


def _evaluate_greater_than(field_value: Any, target_value: Any) -> bool:
    """Evaluate greater than comparison."""
    if not (_is_numeric(field_value) and _is_numeric(target_value)):
        # Try date comparison
        if _is_date_like(field_value) and _is_date_like(target_value):
            return _to_datetime(field_value) > _to_datetime(target_value)
        raise TypeError(f"Cannot compare {type(field_value).__name__} > {type(target_value).__name__}")
    
    return _to_decimal(field_value) > _to_decimal(target_value)


def _evaluate_less_than(field_value: Any, target_value: Any) -> bool:
    """Evaluate less than comparison."""
    if not (_is_numeric(field_value) and _is_numeric(target_value)):
        # Try date comparison
        if _is_date_like(field_value) and _is_date_like(target_value):
            return _to_datetime(field_value) < _to_datetime(target_value)
        raise TypeError(f"Cannot compare {type(field_value).__name__} < {type(target_value).__name__}")
    
    return _to_decimal(field_value) < _to_decimal(target_value)


def _evaluate_greater_than_or_equal(field_value: Any, target_value: Any) -> bool:
    """Evaluate greater than or equal comparison."""
    return _evaluate_greater_than(field_value, target_value) or _evaluate_equals(field_value, target_value)


def _evaluate_less_than_or_equal(field_value: Any, target_value: Any) -> bool:
    """Evaluate less than or equal comparison."""
    return _evaluate_less_than(field_value, target_value) or _evaluate_equals(field_value, target_value)


def _evaluate_in(field_value: Any, target_value: Any) -> bool:
    """Evaluate membership (field_value in target_value)."""
    if not isinstance(target_value, (list, tuple, set, str)):
        # Convert single value to list
        target_value = [target_value]
    
    # Handle string containment
    if isinstance(target_value, str):
        return str(field_value) in target_value
    
    # Handle collection membership
    for item in target_value:
        if _evaluate_equals(field_value, item):
            return True
    
    return False


def _evaluate_not_in(field_value: Any, target_value: Any) -> bool:
    """Evaluate non-membership."""
    return not _evaluate_in(field_value, target_value)


def _evaluate_contains(field_value: Any, target_value: Any) -> bool:
    """Evaluate if field_value contains target_value."""
    # Convert to string for substring check
    if isinstance(field_value, str):
        return str(target_value) in field_value
    
    # Check collection containment
    if isinstance(field_value, (list, tuple, set)):
        return target_value in field_value
    
    # Check dict key containment
    if isinstance(field_value, dict):
        return target_value in field_value
    
    return False


def _evaluate_not_contains(field_value: Any, target_value: Any) -> bool:
    """Evaluate if field_value does not contain target_value."""
    return not _evaluate_contains(field_value, target_value)


def _evaluate_starts_with(field_value: Any, target_value: Any) -> bool:
    """Evaluate if field_value starts with target_value."""
    return str(field_value).startswith(str(target_value))


def _evaluate_ends_with(field_value: Any, target_value: Any) -> bool:
    """Evaluate if field_value ends with target_value."""
    return str(field_value).endswith(str(target_value))


def _evaluate_matches(field_value: Any, target_value: Any) -> bool:
    """Evaluate regex match."""
    try:
        pattern = re.compile(str(target_value))
        return pattern.match(str(field_value)) is not None
    except re.error as e:
        raise EvaluationError(f"Invalid regex pattern: {target_value}: {e}")


def _evaluate_exists(field_value: Any, target_value: Any) -> bool:
    """Evaluate if field exists (not None)."""
    # target_value is typically True/False but we check existence regardless
    return field_value is not None


def _evaluate_not_exists(field_value: Any, target_value: Any) -> bool:
    """Evaluate if field does not exist (is None)."""
    return field_value is None


def _evaluate_is_empty(field_value: Any, target_value: Any) -> bool:
    """Evaluate if field is empty."""
    if field_value is None:
        return True
    if isinstance(field_value, (str, list, tuple, dict, set)):
        return len(field_value) == 0
    return False


def _evaluate_is_not_empty(field_value: Any, target_value: Any) -> bool:
    """Evaluate if field is not empty."""
    return not _evaluate_is_empty(field_value, target_value)


def _evaluate_between(field_value: Any, target_value: Any) -> bool:
    """
    Evaluate if field_value is between two values.
    
    target_value should be a list/tuple of [min, max].
    """
    if not isinstance(target_value, (list, tuple)) or len(target_value) != 2:
        raise EvaluationError(f"'between' operator requires [min, max] as target_value, got {target_value}")
    
    min_val, max_val = target_value
    return _evaluate_greater_than_or_equal(field_value, min_val) and \
           _evaluate_less_than_or_equal(field_value, max_val)


def _evaluate_not_between(field_value: Any, target_value: Any) -> bool:
    """Evaluate if field_value is not between two values."""
    return not _evaluate_between(field_value, target_value)


# ============================================================================
# Helper Functions
# ============================================================================

def _is_numeric(value: Any) -> bool:
    """Check if value is numeric."""
    return isinstance(value, (int, float, Decimal)) or \
           (isinstance(value, str) and _can_convert_to_decimal(value))


def _can_convert_to_decimal(value: str) -> bool:
    """Check if string can be converted to decimal."""
    try:
        Decimal(value)
        return True
    except (ValueError, TypeError):
        return False


def _to_decimal(value: Any) -> Decimal:
    """Convert value to Decimal for comparison."""
    if isinstance(value, Decimal):
        return value
    if isinstance(value, (int, float)):
        return Decimal(str(value))
    if isinstance(value, str):
        return Decimal(value)
    raise ValueError(f"Cannot convert {type(value).__name__} to Decimal")


def _to_bool(value: Any) -> bool:
    """Convert value to boolean."""
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.lower() in ("true", "yes", "1", "on")
    if isinstance(value, (int, float)):
        return value != 0
    return bool(value)


def _is_date_like(value: Any) -> bool:
    """Check if value is date-like."""
    return isinstance(value, (datetime, date)) or \
           (isinstance(value, str) and _can_parse_datetime(value))


def _can_parse_datetime(value: str) -> bool:
    """Check if string can be parsed as datetime."""
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
        return True
    except (ValueError, AttributeError):
        return False


def _to_datetime(value: Any) -> datetime:
    """Convert value to datetime for comparison."""
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime.combine(value, datetime.min.time())
    if isinstance(value, str):
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    raise ValueError(f"Cannot convert {type(value).__name__} to datetime")


# ============================================================================
# Batch Evaluation
# ============================================================================

def evaluate_conditions(
    conditions: List[tuple],
    context: dict,
    logic: str = "AND"
) -> tuple[bool, str]:
    """
    Evaluate multiple conditions with AND/OR logic.
    
    Args:
        conditions: List of (field_path, operator, target_value) tuples
        context: Dictionary containing field values
        logic: "AND" or "OR" logic for combining conditions
        
    Returns:
        Tuple of (result, explanation)
    """
    if not conditions:
        return True, "No conditions to evaluate"
    
    results = []
    explanations = []
    
    for field_path, operator, target_value in conditions:
        # Get field value from context using dot notation
        field_value = get_nested_value(context, field_path)
        
        try:
            result = evaluate_condition(field_value, operator, target_value)
            results.append(result)
            status = "✓" if result else "✗"
            explanations.append(f"{status} {field_path} {operator} {target_value}")
        except Exception as e:
            results.append(False)
            explanations.append(f"✗ {field_path}: {str(e)}")
    
    # Combine results based on logic
    if logic.upper() == "AND":
        final_result = all(results)
        logic_desc = "All conditions must match"
    else:  # OR
        final_result = any(results)
        logic_desc = "At least one condition must match"
    
    explanation = f"{logic_desc}: {', '.join(explanations)}"
    return final_result, explanation


def get_nested_value(data: dict, path: str, default: Any = None) -> Any:
    """
    Get value from nested dictionary using dot notation.
    
    Args:
        data: Dictionary to search
        path: Dot-separated path (e.g., "user.profile.age")
        default: Default value if path not found
        
    Returns:
        Value at path or default
    """
    keys = path.split(".")
    value = data
    
    for key in keys:
        if isinstance(value, dict):
            value = value.get(key)
        else:
            return default
        
        if value is None:
            return default
    
    return value