"""
Step executor with rule evaluation for conditional execution.

This module provides the StepExecutor class that evaluates StepRules
to determine whether a step should be executed based on workflow context.
"""
from typing import Dict, Any, Optional, List
from datetime import datetime, timezone
from uuid import UUID
from enum import Enum
import logging
from decimal import Decimal

from flow.core.models import StepRun
from flow.agents.base import StepResult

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


class StepRule:
    """Represents a rule for step execution."""
    
    def __init__(
        self,
        id: str,
        currency: str = "INR",
        min_amount: Optional[float] = None,
        max_amount: Optional[float] = None,
        department: Optional[str] = None,
        category: Optional[str] = None,
        required_fields: Optional[List[str]] = None,
        conditions: Optional[Dict[str, Any]] = None
    ):
        """
        Initialize a step rule.
        
        Args:
            id: Rule identifier
            currency: Currency for amount rules (default: INR)
            min_amount: Minimum amount threshold
            max_amount: Maximum amount threshold
            department: Required department (future)
            category: Required category (future)
            required_fields: List of required fields in context
            conditions: Additional custom conditions
        """
        self.id = id
        self.currency = currency
        self.min_amount = min_amount
        self.max_amount = max_amount
        self.department = department
        self.category = category
        self.required_fields = required_fields or []
        self.conditions = conditions or {}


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
        Evaluate a single condition.
        
        Args:
            value: The actual value
            operator: The comparison operator
            expected: The expected value
            
        Returns:
            True if condition is met
        """
        # Handle None values for comparison operators
        if value is None and operator in ["greater_than", "less_than", "less_than_or_equal", "greater_than_or_equal"]:
            # Treat None as not meeting numeric comparisons
            return False
        
        if operator == "equals":
            return value == expected
        elif operator == "not_equals":
            return value != expected
        elif operator == "greater_than":
            return value > expected
        elif operator == "less_than":
            return value < expected
        elif operator == "less_than_or_equal":
            return value <= expected
        elif operator == "greater_than_or_equal":
            return value >= expected
        elif operator == "in":
            return value in expected if expected is not None else False
        elif operator == "not_in":
            return value not in expected if expected is not None else True
        elif operator == "contains":
            return expected in str(value) if value is not None else False
        elif operator == "exists":
            return value is not None
        elif operator == "not_exists":
            return value is None
        else:
            # Unknown operator, default to false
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
        keys = path.split('.')
        value = data
        
        for key in keys:
            if isinstance(value, dict):
                value = value.get(key)
            else:
                return None
            
            if value is None:
                return None
        
        return value
    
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


