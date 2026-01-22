"""
Condition Evaluator for Dynamic Workflow Steps

Evaluates conditional execution rules for workflow steps.

Usage:
    context = ConditionContext(
        requested_amount=500000,
        total_allocated=300000,
        request_type="internal"
    )

    evaluator = ConditionEvaluator()
    should_execute = evaluator.evaluate("shortfall_exists", context)
"""

from typing import Any, Dict, Optional
from dataclasses import dataclass, field
from decimal import Decimal

from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


# ========== Context ==========

@dataclass
class ConditionContext:
    """
    Context for condition evaluation.

    Contains all data needed to evaluate workflow step conditions.

    Attributes:
        requested_amount: Amount requested in cross-util request
        total_allocated: Total amount allocated so far
        request_type: Type of request ("internal" or "external")
        initiator_department_id: Requesting department ID
        donor_department_ids: List of donor department IDs
        custom_data: Additional context for custom conditions
    """
    # Cross-Util Request Data
    requested_amount: Decimal = Decimal(0)
    total_allocated: Decimal = Decimal(0)
    request_type: str = "internal"  # "internal" or "external"

    # Department Context
    initiator_department_id: Optional[str] = None
    donor_department_ids: list = field(default_factory=list)

    # Custom Context
    custom_data: Dict[str, Any] = field(default_factory=dict)

    @property
    def shortfall(self) -> Decimal:
        """Calculate shortfall amount."""
        return max(Decimal(0), self.requested_amount - self.total_allocated)

    @property
    def has_shortfall(self) -> bool:
        """Check if there's a shortfall."""
        return self.shortfall > 0

    def get(self, key: str, default: Any = None) -> Any:
        """
        Get context value by key (supports dot notation).

        Examples:
            context.get("request_type")  # → "internal"
            context.get("request.type")  # → "internal" (dot notation)
        """
        # Handle dot notation (e.g., "request.type")
        if "." in key:
            parts = key.split(".", 1)
            obj_name = parts[0]
            attr_name = parts[1]

            if obj_name == "request":
                # Map "request.type" → "request_type"
                mapped_attr = f"{obj_name}_{attr_name}".replace(".", "_")
                return getattr(self, mapped_attr, default)

        # Direct attribute access
        return getattr(self, key, default)


# ========== Evaluator ==========

class ConditionEvaluator:
    """
    Evaluates workflow step conditions.

    Supports:
    - Built-in conditions: "always", "shortfall_exists"
    - Simple expressions: "request.type == 'external'"
    - Custom conditions via registration
    """

    # Built-in condition handlers
    _handlers: Dict[str, callable] = {}

    def __init__(self):
        """Initialize evaluator with built-in conditions."""
        # Register built-in conditions
        self._register_builtin_conditions()

    def evaluate(self, condition: str, context: ConditionContext) -> bool:
        """
        Evaluate a condition against context.

        Args:
            condition: Condition string (e.g., "always", "shortfall_exists", "request.type == 'external'")
            context: Condition context with request data

        Returns:
            True if condition passes, False otherwise
        """
        if not condition or not condition.strip():
            logger.warning("Empty condition - defaulting to True")
            return True

        # Normalize condition
        condition = condition.strip()

        # Check built-in conditions
        if condition in self._handlers:
            result = self._handlers[condition](context)
            logger.info(f"✅ Evaluated built-in condition '{condition}': {result}")
            return result

        # Try expression evaluation
        try:
            result = self._evaluate_expression(condition, context)
            logger.info(f"✅ Evaluated expression '{condition}': {result}")
            return result
        except Exception as e:
            logger.error(f"❌ Failed to evaluate condition '{condition}': {e}")
            # Safe default: skip step if condition fails
            return False

    def _evaluate_expression(self, expression: str, context: ConditionContext) -> bool:
        """
        Evaluate simple expression.

        Supported patterns:
        - "request.type == 'external'"
        - "request.type != 'internal'"
        - "shortfall > 100000"

        Args:
            expression: Expression string
            context: Condition context

        Returns:
            True if expression evaluates to True
        """
        # Parse expression
        expression = expression.strip()

        # Handle equality checks
        if "==" in expression:
            left, right = expression.split("==", 1)
            left_val = self._resolve_value(left.strip(), context)
            right_val = self._resolve_value(right.strip(), context)
            return left_val == right_val

        # Handle inequality checks
        if "!=" in expression:
            left, right = expression.split("!=", 1)
            left_val = self._resolve_value(left.strip(), context)
            right_val = self._resolve_value(right.strip(), context)
            return left_val != right_val

        # Handle greater than or equal (MUST check before >)
        if ">=" in expression:
            left, right = expression.split(">=", 1)
            left_val = self._resolve_value(left.strip(), context)
            right_val = self._resolve_value(right.strip(), context)
            return left_val >= right_val

        # Handle less than or equal (MUST check before <)
        if "<=" in expression:
            left, right = expression.split("<=", 1)
            left_val = self._resolve_value(left.strip(), context)
            right_val = self._resolve_value(right.strip(), context)
            return left_val <= right_val

        # Handle greater than
        if ">" in expression:
            left, right = expression.split(">", 1)
            left_val = self._resolve_value(left.strip(), context)
            right_val = self._resolve_value(right.strip(), context)
            return left_val > right_val

        # Handle less than
        if "<" in expression:
            left, right = expression.split("<", 1)
            left_val = self._resolve_value(left.strip(), context)
            right_val = self._resolve_value(right.strip(), context)
            return left_val < right_val

        logger.warning(f"Unsupported expression format: {expression}")
        return False

    def _resolve_value(self, value_str: str, context: ConditionContext) -> Any:
        """
        Resolve value from string.

        Args:
            value_str: Value string (e.g., "request.type", "'external'", "100000")
            context: Condition context

        Returns:
            Resolved value
        """
        value_str = value_str.strip()

        # String literal
        if value_str.startswith("'") and value_str.endswith("'"):
            return value_str[1:-1]

        if value_str.startswith('"') and value_str.endswith('"'):
            return value_str[1:-1]

        # Number literal
        try:
            if "." in value_str:
                return float(value_str)
            return int(value_str)
        except ValueError:
            pass

        # Context attribute (e.g., "request.type", "shortfall")
        return context.get(value_str)

    def _register_builtin_conditions(self):
        """Register built-in condition handlers."""

        # Condition: always
        def always(context: ConditionContext) -> bool:
            """Always execute."""
            return True

        # Condition: shortfall_exists
        def shortfall_exists(context: ConditionContext) -> bool:
            """Execute only if there's a shortfall (allocated < requested)."""
            return context.has_shortfall

        # Condition: no_shortfall
        def no_shortfall(context: ConditionContext) -> bool:
            """Execute only if there's NO shortfall (allocated >= requested)."""
            return not context.has_shortfall

        # Condition: external_request
        def external_request(context: ConditionContext) -> bool:
            """Execute only for external requests."""
            return context.request_type == "external"

        # Condition: internal_request
        def internal_request(context: ConditionContext) -> bool:
            """Execute only for internal requests."""
            return context.request_type == "internal"

        # Register all
        self._handlers["always"] = always
        self._handlers["shortfall_exists"] = shortfall_exists
        self._handlers["no_shortfall"] = no_shortfall
        self._handlers["external_request"] = external_request
        self._handlers["internal_request"] = internal_request

        logger.info(f"✅ Registered {len(self._handlers)} built-in conditions")

    @classmethod
    def register_condition(cls, name: str, handler: callable):
        """
        Register custom condition handler.

        Args:
            name: Condition name (e.g., "custom_check")
            handler: Callable that takes ConditionContext and returns bool

        Example:
            def custom_check(context: ConditionContext) -> bool:
                return context.requested_amount > 1000000

            ConditionEvaluator.register_condition("high_value", custom_check)
        """
        cls._handlers[name] = handler
        logger.info(f"📝 Registered custom condition: {name}")

    @classmethod
    def list_conditions(cls) -> list:
        """
        List all registered conditions.

        Returns:
            List of condition names
        """
        return list(cls._handlers.keys())
