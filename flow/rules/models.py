"""
Rule models for the workflow engine.

This module defines dataclass models for rules and conditions,
providing a clean interface for rule definition and configuration.
"""
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Union, Tuple
from enum import Enum
import json


class RuleOperator(Enum):
    """Supported rule operators."""
    # Equality
    EQUALS = "equals"
    NOT_EQUALS = "not_equals"
    
    # Comparison
    GREATER_THAN = "greater_than"
    LESS_THAN = "less_than"
    GREATER_THAN_OR_EQUAL = "greater_than_or_equal"
    LESS_THAN_OR_EQUAL = "less_than_or_equal"
    
    # Membership
    IN = "in"
    NOT_IN = "not_in"
    
    # String operations
    CONTAINS = "contains"
    NOT_CONTAINS = "not_contains"
    STARTS_WITH = "starts_with"
    ENDS_WITH = "ends_with"
    MATCHES = "matches"  # Regex match
    
    # Existence
    EXISTS = "exists"
    NOT_EXISTS = "not_exists"
    IS_EMPTY = "is_empty"
    IS_NOT_EMPTY = "is_not_empty"
    
    # Range
    BETWEEN = "between"
    NOT_BETWEEN = "not_between"
    
    @classmethod
    def from_string(cls, value: str) -> 'RuleOperator':
        """Convert string to RuleOperator."""
        try:
            return cls(value.lower())
        except ValueError:
            # Try with underscores
            normalized = value.lower().replace(" ", "_").replace("-", "_")
            return cls(normalized)


class RuleAction(Enum):
    """Actions to take when rule conditions are met."""
    EXECUTE = "execute"
    SKIP = "skip"
    REQUIRE_APPROVAL = "require_approval"
    ESCALATE = "escalate"
    PAUSE = "pause"
    FAIL = "fail"
    
    @classmethod
    def from_string(cls, value: str) -> 'RuleAction':
        """Convert string to RuleAction."""
        return cls(value.lower())


class RuleLogic(Enum):
    """Logic for combining multiple conditions."""
    AND = "AND"
    OR = "OR"
    
    @classmethod
    def from_string(cls, value: str) -> 'RuleLogic':
        """Convert string to RuleLogic."""
        return cls(value.upper())


@dataclass
class RuleCondition:
    """
    Represents a single rule condition.
    
    Attributes:
        field: The field path to evaluate (supports dot notation)
        operator: The comparison operator
        value: The expected value
        description: Optional human-readable description
    """
    field: str
    operator: Union[str, RuleOperator]
    value: Any
    description: Optional[str] = None
    
    def __post_init__(self):
        """Validate and normalize the condition."""
        # Convert operator to RuleOperator if string
        if isinstance(self.operator, str):
            try:
                self.operator = RuleOperator.from_string(self.operator)
            except (ValueError, KeyError):
                # Keep as string if not a valid enum value
                pass
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'RuleCondition':
        """
        Create a RuleCondition from a dictionary.
        
        Args:
            data: Dictionary with condition data
            
        Returns:
            RuleCondition instance
            
        Example:
            >>> condition = RuleCondition.from_dict({
            ...     "field": "amount",
            ...     "operator": "greater_than",
            ...     "value": 10000
            ... })
        """
        return cls(
            field=data["field"],
            operator=data["operator"],
            value=data["value"],
            description=data.get("description")
        )
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary representation."""
        operator_value = (
            self.operator.value if isinstance(self.operator, RuleOperator)
            else self.operator
        )
        
        result = {
            "field": self.field,
            "operator": operator_value,
            "value": self.value
        }
        
        if self.description:
            result["description"] = self.description
        
        return result
    
    def __repr__(self) -> str:
        """String representation."""
        op = self.operator.value if isinstance(self.operator, RuleOperator) else self.operator
        return f"RuleCondition({self.field} {op} {self.value})"


@dataclass
class StepRule:
    """
    Represents a rule for step execution.
    
    Attributes:
        name: Rule name/identifier
        conditions: List of conditions to evaluate
        action: Action to take when conditions are met
        reason: Human-readable reason for the rule
        logic: How to combine multiple conditions (AND/OR)
        priority: Rule evaluation priority (higher = first)
        enabled: Whether the rule is active
        metadata: Additional rule metadata
    """
    name: str
    conditions: List[RuleCondition] = field(default_factory=list)
    action: Union[str, RuleAction] = RuleAction.EXECUTE
    reason: Optional[str] = None
    logic: Union[str, RuleLogic] = RuleLogic.AND
    priority: int = 0
    enabled: bool = True
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def __post_init__(self):
        """Validate and normalize the rule."""
        # Convert action to RuleAction if string
        if isinstance(self.action, str):
            try:
                self.action = RuleAction.from_string(self.action)
            except (ValueError, KeyError):
                pass
        
        # Convert logic to RuleLogic if string
        if isinstance(self.logic, str):
            try:
                self.logic = RuleLogic.from_string(self.logic)
            except (ValueError, KeyError):
                pass
        
        # Generate default reason if not provided
        if not self.reason:
            self.reason = self._generate_reason()
    
    def _generate_reason(self) -> str:
        """Generate a default reason based on conditions."""
        if not self.conditions:
            return f"Rule '{self.name}': No conditions"
        
        logic_str = self.logic.value if isinstance(self.logic, RuleLogic) else self.logic
        action_str = self.action.value if isinstance(self.action, RuleAction) else self.action
        
        if len(self.conditions) == 1:
            cond = self.conditions[0]
            op = cond.operator.value if isinstance(cond.operator, RuleOperator) else cond.operator
            return f"Rule '{self.name}': {action_str} when {cond.field} {op} {cond.value}"
        else:
            return f"Rule '{self.name}': {action_str} when {len(self.conditions)} conditions are met ({logic_str})"
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'StepRule':
        """
        Create a StepRule from a dictionary.
        
        Supports both simple and complex rule formats.
        
        Args:
            data: Dictionary with rule data
            
        Returns:
            StepRule instance
            
        Examples:
            Simple rule:
            >>> rule = StepRule.from_dict({
            ...     "name": "high_value_approval",
            ...     "conditions": [
            ...         {"field": "amount", "operator": "greater_than", "value": 100000}
            ...     ],
            ...     "action": "require_approval",
            ...     "reason": "High value requires additional approval"
            ... })
            
            Complex rule with metadata:
            >>> rule = StepRule.from_dict({
            ...     "name": "department_budget_check",
            ...     "conditions": [
            ...         {"field": "department", "operator": "equals", "value": "IT"},
            ...         {"field": "amount", "operator": "less_than", "value": 50000}
            ...     ],
            ...     "logic": "AND",
            ...     "action": "execute",
            ...     "priority": 10,
            ...     "metadata": {
            ...         "category": "budget",
            ...         "owner": "finance_team"
            ...     }
            ... })
        """
        # Handle conditions
        conditions = []
        if "conditions" in data:
            for cond_data in data["conditions"]:
                if isinstance(cond_data, RuleCondition):
                    conditions.append(cond_data)
                elif isinstance(cond_data, dict):
                    conditions.append(RuleCondition.from_dict(cond_data))
        
        # Support legacy format with direct field conditions
        elif any(key in data for key in ["min_amount", "max_amount", "department", "category"]):
            conditions = cls._legacy_to_conditions(data)
        
        return cls(
            name=data.get("name", data.get("id", "unnamed_rule")),
            conditions=conditions,
            action=data.get("action", RuleAction.EXECUTE),
            reason=data.get("reason"),
            logic=data.get("logic", RuleLogic.AND),
            priority=data.get("priority", 0),
            enabled=data.get("enabled", True),
            metadata=data.get("metadata", {})
        )
    
    @staticmethod
    def _legacy_to_conditions(data: Dict[str, Any]) -> List[RuleCondition]:
        """Convert legacy rule format to conditions."""
        conditions = []
        
        if "min_amount" in data and data["min_amount"] is not None:
            conditions.append(RuleCondition(
                field="amount",
                operator=RuleOperator.GREATER_THAN_OR_EQUAL,
                value=data["min_amount"],
                description="Minimum amount threshold"
            ))
        
        if "max_amount" in data and data["max_amount"] is not None:
            conditions.append(RuleCondition(
                field="amount",
                operator=RuleOperator.LESS_THAN_OR_EQUAL,
                value=data["max_amount"],
                description="Maximum amount threshold"
            ))
        
        if "department" in data and data["department"]:
            conditions.append(RuleCondition(
                field="department",
                operator=RuleOperator.EQUALS,
                value=data["department"],
                description="Department match"
            ))
        
        if "category" in data and data["category"]:
            conditions.append(RuleCondition(
                field="category",
                operator=RuleOperator.EQUALS,
                value=data["category"],
                description="Category match"
            ))
        
        return conditions
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary representation."""
        action_value = (
            self.action.value if isinstance(self.action, RuleAction)
            else self.action
        )
        logic_value = (
            self.logic.value if isinstance(self.logic, RuleLogic)
            else self.logic
        )
        
        result = {
            "name": self.name,
            "conditions": [cond.to_dict() for cond in self.conditions],
            "action": action_value,
            "logic": logic_value,
            "priority": self.priority,
            "enabled": self.enabled
        }
        
        if self.reason:
            result["reason"] = self.reason
        
        if self.metadata:
            result["metadata"] = self.metadata
        
        return result
    
    def to_json(self, indent: Optional[int] = 2) -> str:
        """Convert to JSON string."""
        return json.dumps(self.to_dict(), indent=indent, default=str)
    
    @classmethod
    def from_json(cls, json_str: str) -> 'StepRule':
        """Create from JSON string."""
        return cls.from_dict(json.loads(json_str))
    
    def matches(self, context: Dict[str, Any]) -> bool:
        """
        Check if rule conditions match the given context.
        
        This is a convenience method that uses the evaluators module.
        
        Args:
            context: The context to evaluate against
            
        Returns:
            True if conditions are met
        """
        from flow.rules.evaluators import evaluate_conditions
        
        if not self.conditions:
            return True
        
        # Convert conditions to evaluator format
        eval_conditions = [
            (cond.field, cond.operator.value if isinstance(cond.operator, RuleOperator) else cond.operator, cond.value)
            for cond in self.conditions
        ]
        
        logic = self.logic.value if isinstance(self.logic, RuleLogic) else self.logic
        result, _ = evaluate_conditions(eval_conditions, context, logic)
        return result
    
    def __repr__(self) -> str:
        """String representation."""
        action_str = self.action.value if isinstance(self.action, RuleAction) else self.action
        return f"StepRule(name='{self.name}', conditions={len(self.conditions)}, action={action_str})"


@dataclass
class RuleSet:
    """
    Collection of rules with evaluation strategy.
    
    Attributes:
        name: RuleSet name
        rules: List of StepRules
        strategy: Evaluation strategy (first_match, all_match, any_match, priority)
        description: Optional description
        metadata: Additional metadata
    """
    name: str
    rules: List[StepRule] = field(default_factory=list)
    strategy: str = "first_match"
    description: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'RuleSet':
        """Create from dictionary."""
        rules = []
        for rule_data in data.get("rules", []):
            if isinstance(rule_data, StepRule):
                rules.append(rule_data)
            elif isinstance(rule_data, dict):
                rules.append(StepRule.from_dict(rule_data))
        
        return cls(
            name=data["name"],
            rules=rules,
            strategy=data.get("strategy", "first_match"),
            description=data.get("description"),
            metadata=data.get("metadata", {})
        )
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        result = {
            "name": self.name,
            "rules": [rule.to_dict() for rule in self.rules],
            "strategy": self.strategy
        }
        
        if self.description:
            result["description"] = self.description
        
        if self.metadata:
            result["metadata"] = self.metadata
        
        return result
    
    def add_rule(self, rule: StepRule) -> None:
        """Add a rule to the set."""
        self.rules.append(rule)
    
    def remove_rule(self, rule_name: str) -> bool:
        """Remove a rule by name."""
        initial_count = len(self.rules)
        self.rules = [r for r in self.rules if r.name != rule_name]
        return len(self.rules) < initial_count
    
    def get_rule(self, rule_name: str) -> Optional[StepRule]:
        """Get a rule by name."""
        for rule in self.rules:
            if rule.name == rule_name:
                return rule
        return None
    
    def evaluate(self, context: Dict[str, Any]) -> Tuple[bool, str, List[Dict[str, Any]]]:
        """
        Evaluate all rules in the set.
        
        Args:
            context: The context to evaluate against
            
        Returns:
            Tuple of (result, explanation, rule_results)
        """
        from flow.rules.engine import RuleEngine
        
        engine = RuleEngine()
        return engine.evaluate_rules(self.rules, context, self.strategy)


# Convenience functions for creating common rules

def create_amount_rule(
    name: str,
    min_amount: Optional[float] = None,
    max_amount: Optional[float] = None,
    action: Union[str, RuleAction] = RuleAction.EXECUTE,
    priority: int = 0
) -> StepRule:
    """
    Create a rule based on amount thresholds.
    
    Args:
        name: Rule name
        min_amount: Minimum amount (inclusive)
        max_amount: Maximum amount (inclusive)
        action: Action to take
        priority: Rule priority
        
    Returns:
        StepRule instance
    """
    conditions = []
    
    if min_amount is not None:
        conditions.append(RuleCondition(
            field="amount",
            operator=RuleOperator.GREATER_THAN_OR_EQUAL,
            value=min_amount
        ))
    
    if max_amount is not None:
        conditions.append(RuleCondition(
            field="amount",
            operator=RuleOperator.LESS_THAN_OR_EQUAL,
            value=max_amount
        ))
    
    return StepRule(
        name=name,
        conditions=conditions,
        action=action,
        logic=RuleLogic.AND,
        priority=priority
    )


def create_department_rule(
    name: str,
    departments: Union[str, List[str]],
    action: Union[str, RuleAction] = RuleAction.EXECUTE,
    priority: int = 0
) -> StepRule:
    """
    Create a rule based on department.
    
    Args:
        name: Rule name
        departments: Department(s) to match
        action: Action to take
        priority: Rule priority
        
    Returns:
        StepRule instance
    """
    if isinstance(departments, str):
        operator = RuleOperator.EQUALS
        value = departments
    else:
        operator = RuleOperator.IN
        value = departments
    
    return StepRule(
        name=name,
        conditions=[
            RuleCondition(
                field="department",
                operator=operator,
                value=value
            )
        ],
        action=action,
        priority=priority
    )


def create_field_exists_rule(
    name: str,
    field_path: str,
    must_exist: bool = True,
    action: Union[str, RuleAction] = RuleAction.EXECUTE,
    priority: int = 0
) -> StepRule:
    """
    Create a rule that checks field existence.
    
    Args:
        name: Rule name
        field_path: Dot-notation path to field
        must_exist: True if field must exist, False if must not exist
        action: Action to take
        priority: Rule priority
        
    Returns:
        StepRule instance
    """
    operator = RuleOperator.EXISTS if must_exist else RuleOperator.NOT_EXISTS
    
    return StepRule(
        name=name,
        conditions=[
            RuleCondition(
                field=field_path,
                operator=operator,
                value=True  # Value doesn't matter for existence checks
            )
        ],
        action=action,
        priority=priority
    )