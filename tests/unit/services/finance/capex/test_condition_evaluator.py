"""
Test Condition Evaluator for Dynamic Workflow Steps

Tests condition evaluation for cross-utilization workflows.
"""
import pytest
from decimal import Decimal

from core_platform.services.finance.capex.workflow.condition_evaluator import (
    ConditionEvaluator,
    ConditionContext
)


class TestConditionContext:
    """Test suite for ConditionContext."""

    def test_context_creation(self):
        """Test basic context creation."""
        context = ConditionContext(
            requested_amount=Decimal("500000"),
            total_allocated=Decimal("300000"),
            request_type="internal"
        )

        assert context.requested_amount == Decimal("500000")
        assert context.total_allocated == Decimal("300000")
        assert context.request_type == "internal"

    def test_shortfall_calculation(self):
        """Test shortfall calculation."""
        context = ConditionContext(
            requested_amount=Decimal("500000"),
            total_allocated=Decimal("300000")
        )

        assert context.shortfall == Decimal("200000")
        assert context.has_shortfall is True

    def test_no_shortfall(self):
        """Test no shortfall scenario."""
        context = ConditionContext(
            requested_amount=Decimal("500000"),
            total_allocated=Decimal("500000")
        )

        assert context.shortfall == Decimal("0")
        assert context.has_shortfall is False

    def test_over_allocation(self):
        """Test over-allocation scenario."""
        context = ConditionContext(
            requested_amount=Decimal("500000"),
            total_allocated=Decimal("600000")
        )

        # Shortfall should be 0 when over-allocated
        assert context.shortfall == Decimal("0")
        assert context.has_shortfall is False

    def test_get_direct_attribute(self):
        """Test get() method with direct attribute."""
        context = ConditionContext(request_type="external")

        assert context.get("request_type") == "external"
        assert context.get("nonexistent", "default") == "default"

    def test_get_dot_notation(self):
        """Test get() method with dot notation."""
        context = ConditionContext(request_type="external")

        assert context.get("request.type") == "external"


class TestConditionEvaluator:
    """Test suite for ConditionEvaluator."""

    @pytest.fixture
    def evaluator(self):
        """Create a condition evaluator instance."""
        return ConditionEvaluator()

    @pytest.fixture
    def shortfall_context(self):
        """Create context with shortfall."""
        return ConditionContext(
            requested_amount=Decimal("500000"),
            total_allocated=Decimal("300000"),
            request_type="internal"
        )

    @pytest.fixture
    def no_shortfall_context(self):
        """Create context without shortfall."""
        return ConditionContext(
            requested_amount=Decimal("500000"),
            total_allocated=Decimal("500000"),
            request_type="internal"
        )

    @pytest.fixture
    def external_context(self):
        """Create context for external request."""
        return ConditionContext(
            requested_amount=Decimal("500000"),
            total_allocated=Decimal("300000"),
            request_type="external"
        )

    # ========== Built-in Conditions ==========

    def test_always_condition(self, evaluator, shortfall_context):
        """Test 'always' condition."""
        result = evaluator.evaluate("always", shortfall_context)
        assert result is True

    def test_shortfall_exists_true(self, evaluator, shortfall_context):
        """Test 'shortfall_exists' when there is a shortfall."""
        result = evaluator.evaluate("shortfall_exists", shortfall_context)
        assert result is True

    def test_shortfall_exists_false(self, evaluator, no_shortfall_context):
        """Test 'shortfall_exists' when there is no shortfall."""
        result = evaluator.evaluate("shortfall_exists", no_shortfall_context)
        assert result is False

    def test_no_shortfall_true(self, evaluator, no_shortfall_context):
        """Test 'no_shortfall' when fully allocated."""
        result = evaluator.evaluate("no_shortfall", no_shortfall_context)
        assert result is True

    def test_no_shortfall_false(self, evaluator, shortfall_context):
        """Test 'no_shortfall' when there is a shortfall."""
        result = evaluator.evaluate("no_shortfall", shortfall_context)
        assert result is False

    def test_external_request_true(self, evaluator, external_context):
        """Test 'external_request' for external request."""
        result = evaluator.evaluate("external_request", external_context)
        assert result is True

    def test_external_request_false(self, evaluator, shortfall_context):
        """Test 'external_request' for internal request."""
        result = evaluator.evaluate("external_request", shortfall_context)
        assert result is False

    def test_internal_request_true(self, evaluator, shortfall_context):
        """Test 'internal_request' for internal request."""
        result = evaluator.evaluate("internal_request", shortfall_context)
        assert result is True

    def test_internal_request_false(self, evaluator, external_context):
        """Test 'internal_request' for external request."""
        result = evaluator.evaluate("internal_request", external_context)
        assert result is False

    # ========== Expression Evaluation ==========

    def test_equality_expression_true(self, evaluator, shortfall_context):
        """Test equality expression that evaluates to True."""
        result = evaluator.evaluate("request.type == 'internal'", shortfall_context)
        assert result is True

    def test_equality_expression_false(self, evaluator, shortfall_context):
        """Test equality expression that evaluates to False."""
        result = evaluator.evaluate("request.type == 'external'", shortfall_context)
        assert result is False

    def test_inequality_expression_true(self, evaluator, shortfall_context):
        """Test inequality expression that evaluates to True."""
        result = evaluator.evaluate("request.type != 'external'", shortfall_context)
        assert result is True

    def test_inequality_expression_false(self, evaluator, shortfall_context):
        """Test inequality expression that evaluates to False."""
        result = evaluator.evaluate("request.type != 'internal'", shortfall_context)
        assert result is False

    def test_greater_than_expression_true(self, evaluator, shortfall_context):
        """Test greater than expression that evaluates to True."""
        result = evaluator.evaluate("shortfall > 100000", shortfall_context)
        assert result is True

    def test_greater_than_expression_false(self, evaluator, no_shortfall_context):
        """Test greater than expression that evaluates to False."""
        result = evaluator.evaluate("shortfall > 100000", no_shortfall_context)
        assert result is False

    def test_less_than_expression_true(self, evaluator, shortfall_context):
        """Test less than expression that evaluates to True."""
        result = evaluator.evaluate("shortfall < 300000", shortfall_context)
        assert result is True

    def test_less_than_expression_false(self, evaluator, shortfall_context):
        """Test less than expression that evaluates to False."""
        result = evaluator.evaluate("shortfall < 100000", shortfall_context)
        assert result is False

    def test_greater_equal_expression_true(self, evaluator, shortfall_context):
        """Test greater than or equal expression."""
        result = evaluator.evaluate("shortfall >= 200000", shortfall_context)
        assert result is True

    def test_less_equal_expression_true(self, evaluator, shortfall_context):
        """Test less than or equal expression."""
        result = evaluator.evaluate("shortfall <= 200000", shortfall_context)
        assert result is True

    # ========== Edge Cases ==========

    def test_empty_condition(self, evaluator, shortfall_context):
        """Test evaluation with empty condition string."""
        result = evaluator.evaluate("", shortfall_context)
        # Empty condition defaults to True
        assert result is True

    def test_whitespace_condition(self, evaluator, shortfall_context):
        """Test evaluation with whitespace condition."""
        result = evaluator.evaluate("   ", shortfall_context)
        # Whitespace-only defaults to True
        assert result is True

    def test_invalid_expression(self, evaluator, shortfall_context):
        """Test evaluation with invalid expression."""
        result = evaluator.evaluate("invalid expression syntax", shortfall_context)
        # Invalid expressions default to False (safe default)
        assert result is False

    def test_double_quotes_string_literal(self, evaluator, shortfall_context):
        """Test expression with double quotes."""
        result = evaluator.evaluate('request.type == "internal"', shortfall_context)
        assert result is True

    # ========== Custom Conditions ==========

    def test_register_custom_condition(self, evaluator, shortfall_context):
        """Test registering and using custom condition."""
        def high_value(context: ConditionContext) -> bool:
            return context.requested_amount > 1000000

        ConditionEvaluator.register_condition("high_value", high_value)

        # Test with low value (should be False)
        result = evaluator.evaluate("high_value", shortfall_context)
        assert result is False

        # Test with high value context
        high_value_context = ConditionContext(
            requested_amount=Decimal("2000000"),
            total_allocated=Decimal("0")
        )
        result = evaluator.evaluate("high_value", high_value_context)
        assert result is True

    def test_list_conditions(self, evaluator):
        """Test listing all registered conditions."""
        conditions = ConditionEvaluator.list_conditions()

        # Check built-in conditions are present
        assert "always" in conditions
        assert "shortfall_exists" in conditions
        assert "no_shortfall" in conditions
        assert "external_request" in conditions
        assert "internal_request" in conditions


class TestConditionEvaluatorIntegration:
    """Integration tests for real-world scenarios."""

    @pytest.fixture
    def evaluator(self):
        """Create a condition evaluator instance."""
        return ConditionEvaluator()

    def test_spg_allocation_scenario(self, evaluator):
        """
        Test SPG allocation step condition.

        SPG should only allocate if initiator HOD couldn't fulfill the full request.
        """
        # Scenario: HOD allocated ₹300K out of ₹500K requested
        context = ConditionContext(
            requested_amount=Decimal("500000"),
            total_allocated=Decimal("300000"),
            request_type="internal"
        )

        # SPG step should execute
        result = evaluator.evaluate("shortfall_exists", context)
        assert result is True

    def test_spg_skip_scenario(self, evaluator):
        """Test SPG step should be skipped when fully allocated."""
        # Scenario: HOD allocated full amount
        context = ConditionContext(
            requested_amount=Decimal("500000"),
            total_allocated=Decimal("500000"),
            request_type="internal"
        )

        # SPG step should NOT execute
        result = evaluator.evaluate("shortfall_exists", context)
        assert result is False

    def test_external_flow_scenario(self, evaluator):
        """Test external request flow."""
        context = ConditionContext(
            requested_amount=Decimal("500000"),
            total_allocated=Decimal("0"),
            request_type="external"
        )

        # External-specific steps should execute
        assert evaluator.evaluate("request.type == 'external'", context) is True
        assert evaluator.evaluate("external_request", context) is True

    def test_combined_conditions(self, evaluator):
        """Test workflow with multiple conditional steps."""
        # Scenario: External request with shortfall
        context = ConditionContext(
            requested_amount=Decimal("500000"),
            total_allocated=Decimal("200000"),
            request_type="external"
        )

        # Both conditions should be True
        assert evaluator.evaluate("shortfall_exists", context) is True
        assert evaluator.evaluate("external_request", context) is True
        assert evaluator.evaluate("request.type == 'external'", context) is True
