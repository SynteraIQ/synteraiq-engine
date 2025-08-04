#!/usr/bin/env python3
"""
Test script for the enhanced cost estimator
"""

import os
import sys

sys.path.append(os.path.dirname(__file__))

from agents.common.cost_estimator import extract_cost_details


def test_cost_patterns():
    """Test various cost pattern recognition"""

    print("=== Testing Cost Pattern Recognition ===\n")

    # Test cases with different cost formats
    test_cases = [
        {
            "name": "Dollar amounts with commas",
            "context": {
                "files": [
                    {
                        "content": "The total project cost is $1,250,000 for this software implementation.",
                        "filename": "project_doc.txt",
                    }
                ],
                "user_context_text": "The total project cost is $1,250,000 for this software implementation.",
            },
        },
        {
            "name": "Multiple cost formats",
            "context": {
                "files": [],
                "user_context_text": "Budget: $500,000. Equipment cost: USD 150,000. Additional expenses: 75000 dollars.",
            },
        },
        {
            "name": "Infrastructure project with costs",
            "context": {
                "files": [],
                "user_context_text": "Network infrastructure upgrade. Total cost estimate: $2,500,000. This includes servers, switches, and installation.",
            },
        },
        {
            "name": "Equipment purchase",
            "context": {
                "files": [],
                "user_context_text": "Manufacturing equipment purchase. Price: $850,000. Heavy machinery for production line.",
            },
        },
        {
            "name": "Software project with breakdown",
            "context": {
                "files": [],
                "user_context_text": "Custom software development project. Development: $300,000, Testing: $50,000, Deployment: $25,000.",
            },
        },
        {
            "name": "Building renovation",
            "context": {
                "files": [],
                "user_context_text": "Office building renovation project. Construction costs estimated at $5,000,000. Includes HVAC, electrical, and interior work.",
            },
        },
        {
            "name": "Vehicle fleet",
            "context": {
                "files": [],
                "user_context_text": "Company vehicle fleet expansion. 10 vehicles at $45,000 each. Total: $450,000.",
            },
        },
        {
            "name": "No clear costs",
            "context": {
                "files": [],
                "user_context_text": "Technology upgrade project for improving efficiency and productivity.",
            },
        },
        {"name": "Empty context", "context": {}},
    ]

    for i, test_case in enumerate(test_cases, 1):
        print(f"Test {i}: {test_case['name']}")
        print("-" * 50)

        costs, provenance, explanation, confidence, snippets = extract_cost_details(
            test_case["context"]
        )

        print(f"Estimated Cost: ${costs.get('estimated_cost', 'N/A'):,}")
        if "cost_breakdown" in costs:
            print(f"Cost Breakdown: {costs['cost_breakdown']}")
        if "project_type_inferred" in costs:
            print(f"Inferred Project Type: {costs['project_type_inferred']}")
        print(f"Confidence: {confidence:.2f}")
        print(f"Explanation: {explanation}")
        if provenance:
            print(f"Sources: {', '.join(provenance)}")
        print()


def test_project_type_inference():
    """Test project type inference"""

    print("=== Testing Project Type Inference ===\n")

    test_cases = [
        ("software development platform", "software"),
        ("manufacturing equipment purchase", "equipment"),
        ("data center infrastructure", "infrastructure"),
        ("office building construction", "building"),
        ("company vehicle fleet", "vehicle"),
        ("AI and machine learning technology", "technology"),
        ("generic project with no keywords", "other"),
    ]

    for i, (description, expected_type) in enumerate(test_cases, 1):
        context = {
            "files": [],
            "user_context_text": f"Project description: {description}. Cost: $100,000.",
        }

        costs, _, _, _, _ = extract_cost_details(context)
        inferred_type = costs.get("project_type_inferred", "unknown")

        status = "✓" if inferred_type == expected_type else "✗"
        print(
            f"Test {i} {status}: '{description}' -> {inferred_type} (expected: {expected_type})"
        )


def test_error_handling():
    """Test error handling scenarios"""

    print("\n=== Testing Error Handling ===\n")

    test_cases = [
        {"name": "None context", "context": None},
        {"name": "Missing files key", "context": {"user_context_text": "test"}},
        {"name": "Empty files list", "context": {"files": []}},
    ]

    for i, test_case in enumerate(test_cases, 1):
        print(f"Test {i}: {test_case['name']}")
        try:
            costs, provenance, explanation, confidence, snippets = extract_cost_details(
                test_case["context"]
            )
            print(
                f"  Result: ${costs.get('estimated_cost', 'N/A'):,}, Confidence: {confidence:.2f}"
            )
            if "error" in costs:
                print(f"  Error handled: {costs['error']}")
        except Exception as e:
            print(f"  Unexpected error: {e}")
        print()


if __name__ == "__main__":
    test_cost_patterns()
    test_project_type_inference()
    test_error_handling()

    print("=== Testing Complete ===")
