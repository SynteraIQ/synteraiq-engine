"""
Step executor with rule evaluation for conditional execution.

This module provides the StepExecutor class that evaluates StepRules
to determine whether a step should be executed based on workflow context.

Enhanced features:
- Support for complex rule conditions with multiple operators
- Rule action support (execute/skip)
- Detailed logging for rule evaluation
- Support for nested field access with dot notation
"""
from typing import Dict, Any, Optional, List, Union, Tuple
from datetime import datetime, timezone
from uuid import UUID
from enum import Enum
import logging
from decimal import Decimal
import re
from dataclasses import dataclass

from flow.core.models import StepRun
from flow.agents.base import StepResult
from flow.rules.evaluators import (
    evaluate_condition,
    evaluate_conditions,
    get_nested_value,
    UnsupportedOperatorError,
    EvaluationError
)

logger = logging.getLogger(__name__)


class StepRunStatus(Enum):
    """Status values for step runs."""
    PENDING = "pending"
    RUNNING = "running"
    APPROVED = "approved"
    REJECTED = "rejected"
    SKIPPED = "skipped"
    ERROR = "error"
    COMPLETED = "completed"


@dataclass
class RuleCondition:
    """
    Represents a single rule condition.
    
    Attributes:
        field: The field path to evaluate (supports dot notation)
        operator: The comparison operator
        value: The expected value
    """
    field: str
    operator: str
    value: Any
    
    def __repr__(self):
        return f"RuleCondition({self.field} {self.operator} {self.value})"


class RuleAction(Enum):
    """Actions to take when rule conditions are met."""
    EXECUTE = "execute"
    SKIP = "skip"
    REQUIRE_APPROVAL = "require_approval"
    ESCALATE = "escalate"


class StepRule:
    """
    Represents a rule for step execution.
    
    Supports both legacy format (min/max amounts) and new condition-based format.
    """
    
    def __init__(
        self,
        id: str,
        conditions: Optional[Union[List[RuleCondition], Dict[str, Any]]] = None,
        action: Union[str, RuleAction] = RuleAction.EXECUTE,
        reason: Optional[str] = None,
        priority: int = 0,
        # Legacy fields for backward compatibility
        currency: str = "INR",
        min_amount: Optional[float] = None,
        max_amount: Optional[float] = None,
        department: Optional[str] = None,
        category: Optional[str] = None,
        required_fields: Optional[List[str]] = None
    ):
        """
        Initialize a step rule.
        
        Args:
            id: Rule identifier
            conditions: List of RuleCondition objects or dict (legacy)
            action: Action to take when conditions match
            reason: Human-readable reason for the rule
            priority: Rule priority (higher = evaluated first)
            currency: Currency for amount rules (legacy)
            min_amount: Minimum amount threshold (legacy)
            max_amount: Maximum amount threshold (legacy)
            department: Required department (legacy)
            category: Required category (legacy)
            required_fields: List of required fields in context (legacy)
        """
        self.id = id
        self.conditions = conditions or []
        self.action = action if isinstance(action, RuleAction) else RuleAction(action)
        self.reason = reason or f"Rule {id}"
        self.priority = priority
        
        # Legacy fields
        self.currency = currency
        self.min_amount = min_amount
        self.max_amount = max_amount
        self.department = department
        self.category = category
        self.required_fields = required_fields or []
        
        # Convert legacy conditions to new format if needed
        if isinstance(conditions, dict) and conditions:
            self._convert_legacy_conditions(conditions)
    
    def _convert_legacy_conditions(self, conditions_dict: Dict[str, Any]):
        """Convert legacy dict conditions to RuleCondition list."""
        new_conditions = []
        for field, value in conditions_dict.items():
            new_conditions.append(RuleCondition(field, "equals", value))
        self.conditions = new_conditions
    
    def __repr__(self):
        return f"StepRule(id={self.id}, action={self.action}, conditions={len(self.conditions)})"


class StepExecutor:
    """
    Executes workflow steps with rule evaluation.
    
    This class handles:
    - Rule evaluation before step execution
    - Conditional step skipping
    - Budget threshold checks
    - Currency matching
    - Future: department and category filtering
    """
    
    def __init__(self, session=None):
        """
        Initialize the step executor.
        
        Args:
            session: Optional database session for persistence
        """
        self.session = session
    
    def should_execute_step(
        self,
        step_run: StepRun,
        workflow_context: Dict[str, Any],
        rules: Optional[List[StepRule]] = None
    ) -> tuple[bool, str]:
        """
        Evaluate whether a step should be executed based on its rules.
        
        Args:
            step_run: The step run to evaluate
            workflow_context: The workflow execution context
            rules: Optional list of rules (if not embedded in step_run)
            
        Returns:
            Tuple of (should_execute, reason)
            - should_execute: True if step should run, False if it should be skipped
            - reason: Explanation of the decision
        """
        # Get rules from step_run or use provided rules
        step_rules = rules or getattr(step_run, 'rules', None)
        
        # No rules = unconditional step, always execute
        if not step_rules:
            return True, "No rules defined - unconditional execution"
        
        # Extract context values for evaluation
        # Support both direct context and nested proposal structure
        proposal = workflow_context.get("proposal", workflow_context)
        
        # Get budget amount - try multiple possible field names
        budget_amount = (
            proposal.get("budget_requested") or
            proposal.get("amount") or
            proposal.get("budget_amount") or
            proposal.get("total_amount") or
            0
        )
        
        # Convert to Decimal for precise comparison
        if budget_amount:
            budget_amount = float(budget_amount)
        
        # Get currency
        currency = (
            proposal.get("currency") or
            workflow_context.get("currency") or
            "INR"
        )
        
        # Get department and category for future use
        department = (
            proposal.get("department") or
            workflow_context.get("department")
        )
        
        category = (
            proposal.get("category") or
            workflow_context.get("category")
        )
        
        logger.info(
            f"Evaluating rules for step {step_run.step_id}",
            extra={
                "budget_amount": budget_amount,
                "currency": currency,
                "department": department,
                "num_rules": len(step_rules)
            }
        )
        
        # Evaluate each rule
        matching_rules = []
        non_matching_reasons = []
        
        for rule in step_rules:
            match, reason = self._evaluate_single_rule(
                rule,
                budget_amount,
                currency,
                department,
                category,
                workflow_context
            )
            
            rule_id = getattr(rule, 'id', None) or getattr(rule, 'name', 'unnamed')
            
            if match:
                matching_rules.append(rule)
                logger.debug(f"Rule {rule_id} matched: {reason}")
            else:
                non_matching_reasons.append(f"Rule {rule_id}: {reason}")
                logger.debug(f"Rule {rule_id} not matched: {reason}")
        
        # If any rule matches, execute the step
        if matching_rules:
            return True, f"Matched {len(matching_rules)} rule(s)"
        
        # No rules matched - skip the step
        skip_reason = f"No rules matched. Reasons: {'; '.join(non_matching_reasons)}"
        return False, skip_reason
    
    def _evaluate_single_rule(
        self,
        rule,
        budget_amount: float,
        currency: str,
        department: Optional[str],
        category: Optional[str],
        context: Dict[str, Any]
    ) -> tuple[bool, str]:
        """
        Evaluate a single rule against the context.
        
        Args:
            rule: The rule to evaluate (can be from models.py or rules/engine.py)
            budget_amount: Budget amount from context
            currency: Currency from context
            department: Department from context
            category: Category from context
            context: Full workflow context
            
        Returns:
            Tuple of (matches, reason)
        """
        # Check if this is a new-style rule from models.py (has conditions as list)
        if hasattr(rule, 'conditions') and isinstance(rule.conditions, list):
            # New style rule from models.py
            # Check the action to determine logic
            if rule.action == "skip":
                # If conditions match, skip (return False)
                all_match = True
                for condition in rule.conditions:
                    value = self._get_nested_value(context, condition.field)
                    if not self._evaluate_condition(value, condition.operator, condition.value):
                        all_match = False
                        break
                
                if all_match:
                    return False, rule.reason or "Rule conditions met for skip"
                else:
                    return True, "Skip conditions not met, execute step"
            else:
                # action == "execute" - if conditions match, execute
                all_match = True
                for condition in rule.conditions:
                    value = self._get_nested_value(context, condition.field)
                    if not self._evaluate_condition(value, condition.operator, condition.value):
                        all_match = False
                        break
                
                if all_match:
                    return True, rule.reason or "Rule conditions met for execution"
                else:
                    return False, "Execute conditions not met"
        
        # Old style rule from rules/engine.py
        # Check currency match
        if hasattr(rule, 'currency') and rule.currency and rule.currency != currency:
            return False, f"Currency mismatch: expected {rule.currency}, got {currency}"
        
        # Check minimum amount threshold
        if hasattr(rule, 'min_amount') and rule.min_amount is not None and budget_amount < rule.min_amount:
            return False, f"Amount {budget_amount} below minimum {rule.min_amount}"
        
        # Check maximum amount threshold
        if hasattr(rule, 'max_amount') and rule.max_amount is not None and budget_amount > rule.max_amount:
            return False, f"Amount {budget_amount} above maximum {rule.max_amount}"
        
        # Check department match (future enhancement)
        if hasattr(rule, 'department') and rule.department and department != rule.department:
            return False, f"Department mismatch: expected {rule.department}, got {department}"
        
        # Check category match (future enhancement)
        if hasattr(rule, 'category') and rule.category and category != rule.category:
            return False, f"Category mismatch: expected {rule.category}, got {category}"
        
        # Check required fields
        if hasattr(rule, 'required_fields') and rule.required_fields:
            missing_fields = []
            for field in rule.required_fields:
                if not self._get_nested_value(context, field):
                    missing_fields.append(field)
            
            if missing_fields:
                return False, f"Missing required fields: {', '.join(missing_fields)}"
        
        # Check custom conditions (old style - dict)
        if hasattr(rule, 'conditions') and isinstance(rule.conditions, dict):
            for field, expected_value in rule.conditions.items():
                actual_value = self._get_nested_value(context, field)
                if actual_value != expected_value:
                    return False, f"Condition failed: {field} expected {expected_value}, got {actual_value}"
        
        # All checks passed
        return True, "All conditions met"
    
    def _evaluate_condition(self, value: Any, operator: str, expected: Any) -> bool:
        """
        Evaluate a single condition using the evaluators module.
        
        Args:
            value: The actual value
            operator: The comparison operator
            expected: The expected value
            
        Returns:
            True if condition is met
        """
        try:
            # Use the evaluators module for consistent evaluation
            return evaluate_condition(value, operator, expected)
        except (UnsupportedOperatorError, EvaluationError) as e:
            logger.warning(f"Condition evaluation failed: {str(e)}")
            return False
    
    def _get_nested_value(self, data: Dict[str, Any], path: str) -> Any:
        """
        Get a value from nested dictionary using dot notation.
        
        Args:
            data: The dictionary to search
            path: Dot-separated path (e.g., "proposal.budget_requested")
            
        Returns:
            The value at the path, or None if not found
        """
        # Use the evaluators module for consistent nested value access
        return get_nested_value(data, path)
    
    async def execute(
        self,
        step_run: StepRun,
        context: Dict[str, Any],
        rules: Optional[List[StepRule]] = None
    ) -> StepResult:
        """
        Execute a step with rule evaluation.
        
        Args:
            step_run: The step run to execute
            context: Workflow execution context
            rules: Optional list of rules for the step
            
        Returns:
            StepResult indicating execution outcome
        """
        # First, check if step should be executed based on rules
        should_execute, reason = self.should_execute_step(step_run, context, rules)
        
        if not should_execute:
            # Skip the step
            logger.info(
                f"Skipping step {step_run.step_id}: {reason}",
                extra={"step_id": step_run.step_id, "reason": reason}
            )
            
            step_run.status = StepRunStatus.SKIPPED.value
            step_run.completed_at = datetime.now(timezone.utc)
            step_run.outputs = {"skipped": True, "reason": reason}
            
            # Persist if we have a session
            if self.session:
                await self._update_step_run(step_run)
            
            return StepResult(
                step_id=step_run.step_id,
                status="skipped",
                output={"skipped": True, "reason": reason},
                error=None
            )
        
        # Execute the step (mock execution for now)
        logger.info(
            f"Executing step {step_run.step_id}",
            extra={"step_id": step_run.step_id, "reason": reason}
        )
        
        try:
            # Mark as running
            step_run.status = StepRunStatus.RUNNING.value
            step_run.started_at = datetime.now(timezone.utc)
            
            # Mock step execution - in production, this would call the actual step agent
            await self._execute_step_logic(step_run, context)
            
            # Mark as completed
            step_run.status = StepRunStatus.COMPLETED.value
            step_run.completed_at = datetime.now(timezone.utc)
            step_run.outputs = {
                "executed": True,
                "rule_evaluation": reason,
                "timestamp": datetime.now(timezone.utc).isoformat()
            }
            
            # Persist if we have a session
            if self.session:
                await self._update_step_run(step_run)
            
            return StepResult(
                step_id=step_run.step_id,
                status="success",
                output=step_run.outputs,
                error=None
            )
            
        except Exception as e:
            logger.error(f"Step execution failed: {str(e)}")
            
            step_run.status = StepRunStatus.ERROR.value
            step_run.completed_at = datetime.now(timezone.utc)
            step_run.error = str(e)
            
            # Persist if we have a session
            if self.session:
                await self._update_step_run(step_run)
            
            return StepResult(
                step_id=step_run.step_id,
                status="error",
                output={},
                error=str(e)
            )
    
    async def _execute_step_logic(self, step_run: StepRun, context: Dict[str, Any]):
        """
        Execute the actual step logic.
        
        In production, this would:
        1. Look up the step agent based on step type
        2. Execute the agent with the context
        3. Return the results
        
        Args:
            step_run: The step run being executed
            context: Execution context
        """
        # Mock execution delay
        import asyncio
        await asyncio.sleep(0.1)
        
        # In production, dispatch to appropriate agent
        # agent = self.get_agent(step_run.step_type)
        # result = await agent.execute(context)
        # return result
    
    async def _update_step_run(self, step_run: StepRun):
        """
        Update step run in database.
        
        Args:
            step_run: The step run to update
        """
        if self.session:
            # In production, update via repository
            # await self.step_repository.update(step_run)
            await self.session.commit()


class RuleEngine:
    """
    High-level rule engine for evaluating business rules.
    
    This engine provides a simplified interface for rule evaluation,
    integrating with the evaluators module for condition processing.
    """
    
    def __init__(self, logger: Optional[logging.Logger] = None):
        """
        Initialize the rule engine.
        
        Args:
            logger: Optional logger instance
        """
        self.logger = logger or logging.getLogger(__name__)
        self._rule_cache = {}  # Cache compiled rules for performance
    
    def evaluate_rule(
        self,
        rule: Union[StepRule, Dict[str, Any]],
        context: Dict[str, Any]
    ) -> Tuple[bool, str, Dict[str, Any]]:
        """
        Evaluate a single rule against context.
        
        Args:
            rule: Rule to evaluate (StepRule or dict)
            context: Evaluation context
            
        Returns:
            Tuple of (matches, reason, metadata)
            - matches: True if rule conditions are met
            - reason: Human-readable explanation
            - metadata: Additional evaluation details
        """
        metadata = {
            "rule_id": None,
            "evaluated_at": datetime.now(timezone.utc).isoformat(),
            "conditions_evaluated": 0,
            "conditions_matched": 0
        }
        
        try:
            # Handle dict-based rules
            if isinstance(rule, dict):
                rule_id = rule.get("id", "unknown")
                conditions = rule.get("conditions", [])
                action = rule.get("action", "execute")
                logic = rule.get("logic", "AND")
            else:
                # StepRule object
                rule_id = rule.id
                conditions = rule.conditions
                action = rule.action.value if hasattr(rule.action, 'value') else rule.action
                logic = getattr(rule, 'logic', 'AND')
            
            metadata["rule_id"] = rule_id
            
            # No conditions means always match
            if not conditions:
                return True, f"Rule {rule_id}: No conditions (always matches)", metadata
            
            # Convert conditions to evaluator format
            eval_conditions = []
            for condition in conditions:
                if isinstance(condition, dict):
                    field = condition.get("field")
                    operator = condition.get("operator", "equals")
                    value = condition.get("value")
                elif hasattr(condition, 'field'):
                    # RuleCondition object
                    field = condition.field
                    operator = condition.operator
                    value = condition.value
                else:
                    continue
                
                eval_conditions.append((field, operator, value))
            
            metadata["conditions_evaluated"] = len(eval_conditions)
            
            # Evaluate conditions using evaluators module
            result, explanation = evaluate_conditions(
                eval_conditions,
                context,
                logic
            )
            
            # Count matched conditions
            if result:
                metadata["conditions_matched"] = len(eval_conditions) if logic == "AND" else 1
            
            # Apply action logic
            if action == "skip":
                # For skip action, invert the result
                final_result = not result if result else True
                if final_result:
                    explanation = f"Rule {rule_id}: Skip conditions not met, execute step"
                else:
                    explanation = f"Rule {rule_id}: Skip conditions met, skip step"
            else:
                final_result = result
                explanation = f"Rule {rule_id}: {explanation}"
            
            return final_result, explanation, metadata
            
        except (UnsupportedOperatorError, EvaluationError) as e:
            self.logger.error(f"Rule evaluation error: {str(e)}")
            return False, f"Rule {rule_id}: Evaluation error - {str(e)}", metadata
        except Exception as e:
            self.logger.error(f"Unexpected error evaluating rule: {str(e)}")
            return False, f"Rule {rule_id}: Unexpected error - {str(e)}", metadata
    
    def evaluate_rules(
        self,
        rules: List[Union[StepRule, Dict[str, Any]]],
        context: Dict[str, Any],
        strategy: str = "first_match"
    ) -> Tuple[bool, str, List[Dict[str, Any]]]:
        """
        Evaluate multiple rules with a specified strategy.
        
        Args:
            rules: List of rules to evaluate
            context: Evaluation context
            strategy: Evaluation strategy
                - "first_match": Stop at first matching rule
                - "all_match": All rules must match
                - "any_match": At least one rule must match
                - "priority": Evaluate by priority, stop at first match
                
        Returns:
            Tuple of (result, explanation, rule_results)
            - result: Overall evaluation result
            - explanation: Summary explanation
            - rule_results: List of individual rule results
        """
        if not rules:
            return True, "No rules to evaluate", []
        
        # Sort by priority if using priority strategy
        if strategy == "priority":
            rules = sorted(
                rules,
                key=lambda r: getattr(r, 'priority', 0) if not isinstance(r, dict) else r.get('priority', 0),
                reverse=True
            )
        
        rule_results = []
        matched_rules = []
        
        for rule in rules:
            matches, reason, metadata = self.evaluate_rule(rule, context)
            
            rule_results.append({
                "rule_id": metadata.get("rule_id"),
                "matches": matches,
                "reason": reason,
                "metadata": metadata
            })
            
            if matches:
                matched_rules.append(metadata.get("rule_id"))
                
                if strategy in ["first_match", "priority"]:
                    return True, f"Matched rule: {metadata.get('rule_id')}", rule_results
            
            if strategy == "all_match" and not matches:
                return False, f"Rule {metadata.get('rule_id')} did not match", rule_results
        
        # Process results based on strategy
        if strategy == "all_match":
            return True, f"All {len(rules)} rules matched", rule_results
        elif strategy == "any_match":
            if matched_rules:
                return True, f"Matched {len(matched_rules)} rule(s): {', '.join(matched_rules)}", rule_results
            else:
                return False, "No rules matched", rule_results
        else:  # first_match or priority with no matches
            return False, "No rules matched", rule_results
    
    def create_rule(
        self,
        rule_id: str,
        conditions: List[Tuple[str, str, Any]],
        action: str = "execute",
        priority: int = 0,
        metadata: Optional[Dict[str, Any]] = None
    ) -> StepRule:
        """
        Helper to create a rule programmatically.
        
        Args:
            rule_id: Rule identifier
            conditions: List of (field, operator, value) tuples
            action: Rule action (execute/skip)
            priority: Rule priority
            metadata: Optional metadata
            
        Returns:
            StepRule instance
        """
        rule_conditions = []
        for field, operator, value in conditions:
            rule_conditions.append(RuleCondition(field, operator, value))
        
        return StepRule(
            id=rule_id,
            conditions=rule_conditions,
            action=action,
            priority=priority,
            reason=metadata.get("reason") if metadata else None
        )
    
    def validate_rule(self, rule: Union[StepRule, Dict[str, Any]]) -> Tuple[bool, List[str]]:
        """
        Validate a rule structure.
        
        Args:
            rule: Rule to validate
            
        Returns:
            Tuple of (is_valid, errors)
        """
        errors = []
        
        # Check for required fields
        if isinstance(rule, dict):
            if "id" not in rule:
                errors.append("Missing required field: id")
            if "conditions" not in rule and not rule.get("min_amount") and not rule.get("max_amount"):
                errors.append("Rule must have conditions or amount thresholds")
        else:
            if not hasattr(rule, 'id'):
                errors.append("Rule must have an id")
        
        # Validate conditions
        conditions = rule.get("conditions", []) if isinstance(rule, dict) else getattr(rule, 'conditions', [])
        
        for i, condition in enumerate(conditions):
            if isinstance(condition, dict):
                if "field" not in condition:
                    errors.append(f"Condition {i}: Missing field")
                if "operator" not in condition:
                    errors.append(f"Condition {i}: Missing operator")
                if "value" not in condition:
                    errors.append(f"Condition {i}: Missing value")
            elif hasattr(condition, 'field'):
                # Validate operator
                valid_operators = [
                    "equals", "not_equals", "greater_than", "less_than",
                    "greater_than_or_equal", "less_than_or_equal",
                    "in", "not_in", "contains", "not_contains",
                    "starts_with", "ends_with", "matches",
                    "exists", "not_exists", "is_empty", "is_not_empty",
                    "between", "not_between"
                ]
                if condition.operator not in valid_operators:
                    errors.append(f"Condition {i}: Invalid operator '{condition.operator}'")
        
        return len(errors) == 0, errors
    
    def explain_rule(self, rule: Union[StepRule, Dict[str, Any]]) -> str:
        """
        Generate human-readable explanation of a rule.
        
        Args:
            rule: Rule to explain
            
        Returns:
            Human-readable rule explanation
        """
        if isinstance(rule, dict):
            rule_id = rule.get("id", "unknown")
            conditions = rule.get("conditions", [])
            action = rule.get("action", "execute")
            logic = rule.get("logic", "AND")
        else:
            rule_id = rule.id
            conditions = rule.conditions
            action = rule.action.value if hasattr(rule.action, 'value') else rule.action
            logic = getattr(rule, 'logic', 'AND')
        
        explanation = [f"Rule '{rule_id}':"]
        
        if not conditions:
            explanation.append("  - Always matches (no conditions)")
        else:
            explanation.append(f"  - Logic: {logic}")
            explanation.append("  - Conditions:")
            
            for condition in conditions:
                if isinstance(condition, dict):
                    field = condition.get("field")
                    operator = condition.get("operator", "equals")
                    value = condition.get("value")
                else:
                    field = condition.field
                    operator = condition.operator
                    value = condition.value
                
                explanation.append(f"    • {field} {operator} {value}")
        
        explanation.append(f"  - Action: {action}")
        
        return "\n".join(explanation)


