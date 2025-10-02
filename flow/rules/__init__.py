"""
Flow rules module for workflow engine.

This module provides rule evaluation capabilities for conditional workflow execution.
"""

# Models
from flow.rules.models import (
    RuleCondition,
    StepRule,
    RuleSet,
    RuleOperator,
    RuleAction,
    RuleLogic,
    # Convenience functions
    create_amount_rule,
    create_department_rule,
    create_field_exists_rule
)

# Evaluators
from flow.rules.evaluators import (
    evaluate_condition,
    evaluate_conditions,
    get_nested_value,
    UnsupportedOperatorError,
    EvaluationError
)

# Engine
from flow.rules.engine import (
    StepExecutor,
    RuleEngine,
    StepRunStatus,
    RuleCondition as EngineRuleCondition,  # Alias to avoid conflict
    StepRule as EngineStepRule  # Alias to avoid conflict
)

__all__ = [
    # Models
    "RuleCondition",
    "StepRule",
    "RuleSet",
    "RuleOperator",
    "RuleAction",
    "RuleLogic",
    "create_amount_rule",
    "create_department_rule",
    "create_field_exists_rule",
    
    # Evaluators
    "evaluate_condition",
    "evaluate_conditions",
    "get_nested_value",
    "UnsupportedOperatorError",
    "EvaluationError",
    
    # Engine
    "StepExecutor",
    "RuleEngine",
    "StepRunStatus"
]