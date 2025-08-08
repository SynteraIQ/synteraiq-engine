"""
Rule evaluation activities.

Clean, focused activities for evaluating workflow and step rules.
"""
from typing import Dict, Any, Optional, List, Union
from datetime import datetime
import logging
import json

from temporalio import activity

logger = logging.getLogger(__name__)


@activity.defn
async def evaluate_step_rules_activity(
    rules: List[Dict[str, Any]],
    context: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Evaluate rules to determine if a step should be executed.
    
    This activity evaluates a list of rules against the current context
    to determine whether a workflow step should be executed, skipped,
    or handled differently.
    
    Args:
        rules: List of rule definitions, each containing:
            - name: Rule name
            - conditions: List of conditions to evaluate
            - action: Action to take if conditions match (execute, skip, etc.)
            - logic: How to combine conditions (all, any, custom)
        context: Current execution context with workflow data
        
    Returns:
        Evaluation result:
            - should_execute: Boolean indicating if step should run
            - matched_rules: List of rules that matched
            - skipped_reason: Reason if step should be skipped
            - action: Recommended action based on rules
    """
    logger.info(f"[Rules] Evaluating {len(rules)} rules for step execution")
    
    if not rules:
        # No rules means execute by default
        return {
            "should_execute": True,
            "matched_rules": [],
            "action": "execute",
            "reason": "No rules defined"
        }
    
    try:
        # Import rule engine
        from flow.rules.engine import RuleEngine
        from flow.rules.models import StepRule
        
        # Initialize rule engine
        engine = RuleEngine()
        
        # Evaluate each rule
        matched_rules = []
        for rule_dict in rules:
            try:
                # Convert dict to StepRule
                rule = StepRule.from_dict(rule_dict)
                
                # Evaluate rule
                result = engine.evaluate(rule, context)
                
                if result.matched:
                    matched_rules.append({
                        "name": rule.name,
                        "action": rule.action.value if hasattr(rule.action, 'value') else str(rule.action),
                        "matched_conditions": result.matched_conditions,
                        "reason": result.reason or f"Rule '{rule.name}' matched"
                    })
                    
                    logger.debug(
                        f"[Rules] Rule '{rule.name}' matched with action '{rule.action}'"
                    )
                    
            except Exception as e:
                logger.error(f"[Rules] Error evaluating rule '{rule_dict.get('name')}': {str(e)}")
                # Continue with other rules
        
        # Determine final action based on matched rules
        if not matched_rules:
            # No rules matched - check default behavior
            return {
                "should_execute": True,  # Default to execute if no rules match
                "matched_rules": [],
                "action": "execute",
                "reason": "No rules matched, defaulting to execute"
            }
        
        # Priority of actions: skip > wait > execute
        # If any rule says skip, skip the step
        skip_rules = [r for r in matched_rules if r["action"] == "skip"]
        if skip_rules:
            return {
                "should_execute": False,
                "matched_rules": matched_rules,
                "action": "skip",
                "skipped_reason": skip_rules[0]["reason"]
            }
        
        # If any rule says wait, wait
        wait_rules = [r for r in matched_rules if r["action"] == "wait"]
        if wait_rules:
            return {
                "should_execute": False,
                "matched_rules": matched_rules,
                "action": "wait",
                "wait_reason": wait_rules[0]["reason"]
            }
        
        # Otherwise, execute
        return {
            "should_execute": True,
            "matched_rules": matched_rules,
            "action": "execute",
            "reason": f"{len(matched_rules)} rules matched with execute action"
        }
        
    except ImportError as e:
        logger.error(f"[Rules] Failed to import rule engine: {str(e)}")
        # If rule engine not available, default to execute
        return {
            "should_execute": True,
            "matched_rules": [],
            "action": "execute",
            "reason": "Rule engine not available, defaulting to execute",
            "error": str(e)
        }
        
    except Exception as e:
        logger.error(f"[Rules] Unexpected error during rule evaluation: {str(e)}")
        return {
            "should_execute": True,
            "matched_rules": [],
            "action": "execute",
            "reason": "Error during evaluation, defaulting to execute",
            "error": str(e)
        }


@activity.defn
async def evaluate_condition_activity(
    condition: Dict[str, Any],
    context: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Evaluate a single condition.
    
    Args:
        condition: Condition definition with field, operator, value
        context: Context to evaluate against
        
    Returns:
        Evaluation result with matched status and details
    """
    logger.debug(
        f"[Rules] Evaluating condition: {condition.get('field')} "
        f"{condition.get('operator')} {condition.get('value')}"
    )
    
    try:
        from flow.rules.evaluators import evaluate_condition
        
        field = condition.get("field")
        operator = condition.get("operator")
        target_value = condition.get("value")
        
        # Get field value from context (supports nested paths)
        field_value = _get_nested_value(context, field)
        
        # Evaluate condition
        matched = evaluate_condition(field_value, operator, target_value)
        
        return {
            "matched": matched,
            "field": field,
            "field_value": field_value,
            "operator": operator,
            "target_value": target_value,
            "reason": f"{field} {'matched' if matched else 'did not match'} condition"
        }
        
    except Exception as e:
        logger.error(f"[Rules] Error evaluating condition: {str(e)}")
        return {
            "matched": False,
            "error": str(e),
            "reason": f"Error evaluating condition: {str(e)}"
        }


@activity.defn
async def evaluate_workflow_rules_activity(
    workflow_id: str,
    context: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Evaluate workflow-level rules.
    
    Checks if a workflow can be started based on rules.
    
    Args:
        workflow_id: Workflow definition ID
        context: Initial workflow context
        
    Returns:
        Evaluation result with can_start flag
    """
    logger.info(f"[Rules] Evaluating workflow rules for '{workflow_id}'")
    
    # TODO: Load workflow rules from database or configuration
    # For now, return can_start=True
    
    # Example workflow rules:
    # - Check user permissions
    # - Check resource availability
    # - Check time-based restrictions
    # - Check quota limits
    
    return {
        "can_start": True,
        "workflow_id": workflow_id,
        "evaluated_at": datetime.utcnow().isoformat(),
        "matched_rules": [],
        "reason": "No workflow-level rules defined"
    }


@activity.defn
async def evaluate_branch_rules_activity(
    branches: List[Dict[str, Any]],
    context: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Evaluate branching rules to determine which path to take.
    
    Args:
        branches: List of branch definitions with conditions
        context: Current execution context
        
    Returns:
        Selected branch and evaluation details
    """
    logger.info(f"[Rules] Evaluating {len(branches)} branch rules")
    
    for i, branch in enumerate(branches):
        conditions = branch.get("conditions", [])
        
        if not conditions:
            # Branch with no conditions is the default
            return {
                "selected_branch": i,
                "branch_id": branch.get("id", f"branch_{i}"),
                "branch_name": branch.get("name", f"Branch {i}"),
                "reason": "Default branch (no conditions)"
            }
        
        # Evaluate all conditions for this branch
        all_matched = True
        matched_conditions = []
        
        for condition in conditions:
            result = await evaluate_condition_activity(condition, context)
            if result["matched"]:
                matched_conditions.append(condition)
            else:
                all_matched = False
                break
        
        if all_matched:
            return {
                "selected_branch": i,
                "branch_id": branch.get("id", f"branch_{i}"),
                "branch_name": branch.get("name", f"Branch {i}"),
                "matched_conditions": matched_conditions,
                "reason": f"All {len(conditions)} conditions matched"
            }
    
    # No branch matched
    return {
        "selected_branch": None,
        "branch_id": None,
        "branch_name": None,
        "reason": "No branch conditions matched"
    }


@activity.defn
async def evaluate_retry_rules_activity(
    step_id: str,
    error: str,
    attempt_number: int,
    context: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Evaluate if a step should be retried based on rules.
    
    Args:
        step_id: Step that failed
        error: Error message
        attempt_number: Current attempt number
        context: Execution context
        
    Returns:
        Retry decision with delay and max attempts
    """
    logger.info(
        f"[Rules] Evaluating retry rules for step '{step_id}' "
        f"(attempt {attempt_number})"
    )
    
    # Default retry policy
    default_policy = {
        "should_retry": attempt_number < 3,
        "delay_seconds": min(2 ** attempt_number, 60),  # Exponential backoff
        "max_attempts": 3,
        "reason": "Default retry policy"
    }
    
    # Check for step-specific retry rules
    # TODO: Load from configuration
    
    # Check for error-specific rules
    if "timeout" in error.lower():
        return {
            "should_retry": attempt_number < 5,
            "delay_seconds": 30,
            "max_attempts": 5,
            "reason": "Timeout error - extended retry policy"
        }
    elif "rate limit" in error.lower():
        return {
            "should_retry": True,
            "delay_seconds": 60,  # Wait longer for rate limits
            "max_attempts": 10,
            "reason": "Rate limit error - backing off"
        }
    elif "not found" in error.lower():
        return {
            "should_retry": False,
            "reason": "Resource not found - no retry"
        }
    
    return default_policy


@activity.defn
async def evaluate_permission_rules_activity(
    user_id: str,
    resource_type: str,
    resource_id: str,
    action: str,
    context: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Evaluate permission rules for a user action.
    
    Args:
        user_id: User attempting the action
        resource_type: Type of resource (workflow, step, etc.)
        resource_id: Resource identifier
        action: Action being attempted (execute, view, approve, etc.)
        context: Additional context
        
    Returns:
        Permission evaluation result
    """
    logger.info(
        f"[Rules] Evaluating permissions for user '{user_id}' "
        f"to {action} {resource_type} '{resource_id}'"
    )
    
    # TODO: Implement actual permission checking
    # This would typically:
    # 1. Load user roles and permissions
    # 2. Check resource-specific permissions
    # 3. Evaluate any conditional rules
    
    # For MVP, allow all actions
    return {
        "allowed": True,
        "user_id": user_id,
        "resource_type": resource_type,
        "resource_id": resource_id,
        "action": action,
        "reason": "MVP - all permissions granted"
    }


def _get_nested_value(obj: Dict[str, Any], path: str) -> Any:
    """
    Get a value from a nested dictionary using dot notation.
    
    Examples:
        _get_nested_value({"a": {"b": 1}}, "a.b") -> 1
        _get_nested_value({"items": [1, 2, 3]}, "items.0") -> 1
    """
    if not path:
        return obj
    
    parts = path.split(".")
    current = obj
    
    for part in parts:
        if current is None:
            return None
        
        # Handle array indexing
        if part.isdigit() and isinstance(current, (list, tuple)):
            index = int(part)
            if 0 <= index < len(current):
                current = current[index]
            else:
                return None
        # Handle dictionary access
        elif isinstance(current, dict):
            current = current.get(part)
        else:
            return None
    
    return current