"""
Condition Evaluator - Step Execution Rules & Branching Logic

Evaluates step conditions to determine if a step should execute.
Supports complex conditional logic with multiple operators and rules.
"""

from typing import Any, Dict
from temporalio import workflow

from flow.core.models import Step


async def evaluate_step_conditions(step: Step, workflow_state: Any) -> bool:
    """
    Evaluate whether a step should execute based on conditions.

    Args:
        step: Step with potential rules/conditions
        workflow_state: Workflow state object containing context

    Returns:
        True if step should execute, False if should skip
    """
    # If no conditions, always execute
    if not hasattr(step, 'rules') or not step.rules:
        return True

    # Evaluate all rule conditions
    for rule in step.rules:
        if not hasattr(rule, 'conditions') or not rule.conditions:
            continue

        # All conditions must be true for rule to match
        all_conditions_met = True
        for condition in rule.conditions:
            # Get value from context
            field_value = get_context_value(workflow_state.context, condition.field)
            expected_value = condition.value
            operator = condition.operator

            # Evaluate condition
            if not evaluate_condition(field_value, operator, expected_value):
                all_conditions_met = False
                break

        # If all conditions met, check rule action
        if all_conditions_met:
            if hasattr(rule, 'action') and rule.action == "SKIP":
                return False
            return True

    return True


def get_context_value(context: Dict[str, Any], field_path: str) -> Any:
    """
    Get value from context using dot notation.

    Args:
        context: Workflow context dictionary
        field_path: Dot-notation path (e.g., "entity.amount")

    Returns:
        Value at path, or None if not found
    """
    parts = field_path.split('.')
    value = context

    for part in parts:
        if isinstance(value, dict) and part in value:
            value = value[part]
        else:
            return None

    return value


def evaluate_condition(actual_value: Any, operator: str, expected_value: Any) -> bool:
    """
    Evaluate a single condition.

    Args:
        actual_value: Actual value from context
        operator: Comparison operator (equals, greater_than, etc.)
        expected_value: Expected value to compare against

    Returns:
        True if condition is met
    """
    if operator == "equals":
        return actual_value == expected_value
    elif operator == "not_equals":
        return actual_value != expected_value
    elif operator == "greater_than":
        return actual_value > expected_value
    elif operator == "less_than":
        return actual_value < expected_value
    elif operator == "greater_than_or_equal":
        return actual_value >= expected_value
    elif operator == "less_than_or_equal":
        return actual_value <= expected_value
    elif operator == "contains":
        return expected_value in actual_value
    elif operator == "not_contains":
        return expected_value not in actual_value
    else:
        workflow.logger.warning(f"Unknown operator: {operator}")
        return False
