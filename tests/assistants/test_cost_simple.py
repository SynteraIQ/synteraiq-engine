#!/usr/bin/env python3
"""
Simplified test for cost estimator - tests pattern matching directly
"""

import os
import sys

sys.path.append(os.path.dirname(__file__))

# Import the specific functions we want to test
from agents.common.cost_estimator import (
    _extract_costs_from_text,
    _get_fallback_costs,
    _infer_project_type,
)


def test_cost_extraction():
    """Test cost extraction from text patterns"""

    print("=== Testing Cost Extraction Patterns ===\n")

    test_cases = [
        (
            "The total project cost is $1,250,000 for this software implementation.",
            1250000,
        ),
        (
            "Budget: $500,000. Equipment cost: USD 150,000. Additional: 75000 dollars.",
            500000,
        ),
        ("Network infrastructure upgrade. Total cost estimate: $2,500,000.", 2500000),
        ("Manufacturing equipment purchase. Price: $850,000.", 850000),
        ("Development: $300,000, Testing: $50,000, Deployment: $25,000.", 300000),
        ("Office building renovation. Construction costs: $5,000,000.", 5000000),
        ("10 vehicles at $45,000 each. Total: $450,000.", 450000),
        ("Technology upgrade project for improving efficiency.", None),
        ("", None),
    ]

    for i, (text, expected) in enumerate(test_cases, 1):
        result = _extract_costs_from_text(text, "test.txt")
        extracted_cost = result["costs"]["estimated_cost"] if result else None

        status = "✓" if extracted_cost == expected else "✗"
        print(f"Test {i} {status}: Expected ${expected}, Got ${extracted_cost}")
        if len(text) > 50:
            print(f"  Text: {text[:50]}...")
        else:
            print(f"  Text: {text}")
        print()


def test_project_type_inference():
    """Test project type inference"""

    print("=== Testing Project Type Inference ===\n")

    test_cases = [
        ("software development platform application", "software"),
        ("manufacturing equipment purchase machinery", "equipment"),
        ("data center infrastructure network server", "infrastructure"),
        ("office building construction facility", "building"),
        ("company vehicle fleet car truck", "vehicle"),
        ("AI machine learning technology automation", "technology"),
        ("generic project with no specific keywords", "other"),
    ]

    for i, (description, expected_type) in enumerate(test_cases, 1):
        context = {"user_context_text": description}
        inferred_type = _infer_project_type(context)

        status = "✓" if inferred_type == expected_type else "✗"
        print(
            f"Test {i} {status}: '{description}' -> {inferred_type} (expected: {expected_type})"
        )


def test_fallback_costs():
    """Test fallback cost estimation"""

    print("\n=== Testing Fallback Cost Estimation ===\n")

    test_cases = [
        ("software development", "software", 200000),
        ("equipment purchase", "equipment", 100000),
        ("infrastructure upgrade", "infrastructure", 500000),
        ("building construction", "building", 2000000),
        ("vehicle fleet", "vehicle", 80000),
        ("technology implementation", "technology", 300000),
        ("random project", "other", 150000),
    ]

    for i, (description, expected_type, expected_cost) in enumerate(test_cases, 1):
        context = {"user_context_text": description}
        result = _get_fallback_costs(context)

        cost = result["estimated_cost"]
        project_type = result["project_type_inferred"]

        type_status = "✓" if project_type == expected_type else "✗"
        cost_status = "✓" if cost == expected_cost else "✗"

        print(f"Test {i} {type_status}{cost_status}: '{description}'")
        print(f"  Type: {project_type} (expected: {expected_type})")
        print(f"  Cost: ${cost:,} (expected: ${expected_cost:,})")
        print()


def test_complex_patterns():
    """Test complex cost patterns with multiple amounts"""

    print("=== Testing Complex Cost Patterns ===\n")

    text = """
    Project Proposal: Software Development Platform

    Phase 1 Development: $450,000
    Phase 2 Testing: $85,000
    Phase 3 Deployment: $65,000

    Total Project Cost: $600,000

    Additional contingency: $100,000
    Grand Total: $700,000
    """

    result = _extract_costs_from_text(text, "proposal.txt")

    if result:
        print(f"Primary Cost: ${result['costs']['estimated_cost']:,}")
        if "cost_breakdown" in result["costs"]:
            breakdown = result["costs"]["cost_breakdown"]
            print(
                f"All amounts found: {[f'${x:,.0f}' for x in breakdown['identified_amounts']]}"
            )
    else:
        print("No costs extracted")


if __name__ == "__main__":
    test_cost_extraction()
    test_project_type_inference()
    test_fallback_costs()
    test_complex_patterns()

    print("=== Testing Complete ===")
