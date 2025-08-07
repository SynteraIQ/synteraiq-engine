#!/usr/bin/env python
"""
Demonstration of StepRule evaluation for conditional step execution.

This script shows how steps can be conditionally executed or skipped
based on budget thresholds, currency, and other rules.
"""
import asyncio
import json
from datetime import datetime, timezone
from uuid import uuid4
from typing import Dict, Any
import sys
from pathlib import Path

# Add parent directories to path
sys.path.append(str(Path(__file__).parent.parent.parent))

from flow.framework.executor import execute_workflow, create_workflow
from flow.framework.step_executor import StepExecutor, StepRule
from flow.framework.runtime import StepRun


async def demonstrate_budget_threshold_rules():
    """
    Demonstrate step skipping based on budget thresholds.
    """
    print("\n" + "=" * 80)
    print("BUDGET THRESHOLD RULE DEMONSTRATION")
    print("=" * 80)
    
    # Create workflow with approval steps that have different thresholds
    workflow_data = {
        "name": "Multi-Level Approval Workflow",
        "workflow_id": str(uuid4()),
        "steps": [
            {
                "id": "validation",
                "uses": "validation",
                "name": "Validate Proposal",
                "inputs": {}
            },
            {
                "id": "manager-approval",
                "uses": "approval",
                "name": "Manager Approval",
                "inputs": {
                    "rules": [
                        {
                            "id": "manager_threshold",
                            "currency": "INR",
                            "min_amount": 0,
                            "max_amount": 1000000  # Manager approves up to 1M INR
                        }
                    ]
                }
            },
            {
                "id": "director-approval",
                "uses": "approval",
                "name": "Director Approval",
                "inputs": {
                    "rules": [
                        {
                            "id": "director_threshold",
                            "currency": "INR",
                            "min_amount": 1000001,
                            "max_amount": 5000000  # Director approves 1M-5M INR
                        }
                    ]
                }
            },
            {
                "id": "ceo-approval",
                "uses": "approval",
                "name": "CEO Approval",
                "inputs": {
                    "rules": [
                        {
                            "id": "ceo_threshold",
                            "currency": "INR",
                            "min_amount": 5000001,
                            "max_amount": None  # CEO approves above 5M INR
                        }
                    ]
                }
            },
            {
                "id": "notification",
                "uses": "notification",
                "name": "Send Notification",
                "inputs": {}
            }
        ],
        "groups": [
            {
                "id": "validation-group",
                "type": "sequential",
                "steps": ["validation"]
            },
            {
                "id": "approval-chain",
                "type": "sequential",
                "steps": ["manager-approval", "director-approval", "ceo-approval"]
            },
            {
                "id": "completion",
                "type": "sequential",
                "steps": ["notification"]
            }
        ],
        "flow": ["validation-group", "approval-chain", "completion"]
    }
    
    # Test Case 1: Small budget (500K INR) - Only manager approval needed
    print("\n1️⃣  TEST CASE 1: Small Budget (₹500,000)")
    print("-" * 60)
    
    context_small = {
        "proposal": {
            "budget_requested": 500000,
            "currency": "INR",
            "department": "Engineering",
            "project_name": "Minor Infrastructure Update"
        },
        "account_id": "acc-123",
        "user_id": "usr-456"
    }
    
    workflow_def = create_workflow(workflow_data)
    run1, _ = await execute_workflow(workflow_def, context_small)
    
    print(f"Budget: ₹{context_small['proposal']['budget_requested']:,}")
    print("\nStep Execution Results:")
    for step in run1.steps:
        icon = "✅" if step.status == "success" else "⏭️" if step.status == "skipped" else "❌"
        print(f"  {icon} {step.name}: {step.status}")
        if step.status == "skipped" and step.outputs:
            print(f"     Reason: {step.outputs.get('reason', 'N/A')}")
    
    # Test Case 2: Medium budget (3M INR) - Manager skipped, Director approves
    print("\n2️⃣  TEST CASE 2: Medium Budget (₹3,000,000)")
    print("-" * 60)
    
    context_medium = {
        "proposal": {
            "budget_requested": 3000000,
            "currency": "INR",
            "department": "IT",
            "project_name": "Data Center Expansion"
        },
        "account_id": "acc-123",
        "user_id": "usr-456"
    }
    
    run2, _ = await execute_workflow(workflow_def, context_medium)
    
    print(f"Budget: ₹{context_medium['proposal']['budget_requested']:,}")
    print("\nStep Execution Results:")
    for step in run2.steps:
        icon = "✅" if step.status == "success" else "⏭️" if step.status == "skipped" else "❌"
        print(f"  {icon} {step.name}: {step.status}")
        if step.status == "skipped" and step.outputs:
            print(f"     Reason: {step.outputs.get('reason', 'N/A')}")
    
    # Test Case 3: Large budget (10M INR) - Only CEO approval needed
    print("\n3️⃣  TEST CASE 3: Large Budget (₹10,000,000)")
    print("-" * 60)
    
    context_large = {
        "proposal": {
            "budget_requested": 10000000,
            "currency": "INR",
            "department": "Operations",
            "project_name": "New Manufacturing Facility"
        },
        "account_id": "acc-123",
        "user_id": "usr-456"
    }
    
    run3, _ = await execute_workflow(workflow_def, context_large)
    
    print(f"Budget: ₹{context_large['proposal']['budget_requested']:,}")
    print("\nStep Execution Results:")
    for step in run3.steps:
        icon = "✅" if step.status == "success" else "⏭️" if step.status == "skipped" else "❌"
        print(f"  {icon} {step.name}: {step.status}")
        if step.status == "skipped" and step.outputs:
            print(f"     Reason: {step.outputs.get('reason', 'N/A')}")


async def demonstrate_currency_rules():
    """
    Demonstrate step execution based on currency rules.
    """
    print("\n" + "=" * 80)
    print("CURRENCY-BASED RULE DEMONSTRATION")
    print("=" * 80)
    
    # Create workflow with currency-specific approval steps
    workflow_data = {
        "name": "Multi-Currency Approval Workflow",
        "workflow_id": str(uuid4()),
        "steps": [
            {
                "id": "inr-approval",
                "uses": "approval",
                "name": "INR Approval Team",
                "inputs": {
                    "rules": [
                        {
                            "id": "inr_only",
                            "currency": "INR",
                            "min_amount": 0,
                            "max_amount": None
                        }
                    ]
                }
            },
            {
                "id": "usd-approval",
                "uses": "approval",
                "name": "USD Approval Team",
                "inputs": {
                    "rules": [
                        {
                            "id": "usd_only",
                            "currency": "USD",
                            "min_amount": 0,
                            "max_amount": None
                        }
                    ]
                }
            },
            {
                "id": "eur-approval",
                "uses": "approval",
                "name": "EUR Approval Team",
                "inputs": {
                    "rules": [
                        {
                            "id": "eur_only",
                            "currency": "EUR",
                            "min_amount": 0,
                            "max_amount": None
                        }
                    ]
                }
            }
        ],
        "groups": [
            {
                "id": "currency-approvals",
                "type": "sequential",
                "steps": ["inr-approval", "usd-approval", "eur-approval"]
            }
        ],
        "flow": ["currency-approvals"]
    }
    
    # Test with INR proposal
    print("\n1️⃣  INR Proposal")
    print("-" * 60)
    
    context_inr = {
        "proposal": {
            "budget_requested": 5000000,
            "currency": "INR",
            "project": "Mumbai Office Renovation"
        }
    }
    
    workflow_def = create_workflow(workflow_data)
    run_inr, _ = await execute_workflow(workflow_def, context_inr)
    
    print(f"Currency: {context_inr['proposal']['currency']}")
    print(f"Amount: {context_inr['proposal']['currency']} {context_inr['proposal']['budget_requested']:,}")
    print("\nStep Results:")
    for step in run_inr.steps:
        icon = "✅" if step.status == "success" else "⏭️"
        print(f"  {icon} {step.name}: {step.status}")
    
    # Test with USD proposal
    print("\n2️⃣  USD Proposal")
    print("-" * 60)
    
    context_usd = {
        "proposal": {
            "budget_requested": 75000,
            "currency": "USD",
            "project": "US Market Expansion"
        }
    }
    
    run_usd, _ = await execute_workflow(workflow_def, context_usd)
    
    print(f"Currency: {context_usd['proposal']['currency']}")
    print(f"Amount: {context_usd['proposal']['currency']} {context_usd['proposal']['budget_requested']:,}")
    print("\nStep Results:")
    for step in run_usd.steps:
        icon = "✅" if step.status == "success" else "⏭️"
        print(f"  {icon} {step.name}: {step.status}")


async def demonstrate_department_rules():
    """
    Demonstrate future enhancement: department-based rules.
    """
    print("\n" + "=" * 80)
    print("DEPARTMENT-BASED RULE DEMONSTRATION (Future Enhancement)")
    print("=" * 80)
    
    # Create workflow with department-specific approval steps
    workflow_data = {
        "name": "Department-Specific Approval Workflow",
        "workflow_id": str(uuid4()),
        "steps": [
            {
                "id": "it-approval",
                "uses": "approval",
                "name": "IT Department Head",
                "inputs": {
                    "rules": [
                        {
                            "id": "it_dept",
                            "department": "IT",
                            "min_amount": 0,
                            "max_amount": 10000000
                        }
                    ]
                }
            },
            {
                "id": "hr-approval",
                "uses": "approval",
                "name": "HR Department Head",
                "inputs": {
                    "rules": [
                        {
                            "id": "hr_dept",
                            "department": "HR",
                            "min_amount": 0,
                            "max_amount": 5000000
                        }
                    ]
                }
            },
            {
                "id": "operations-approval",
                "uses": "approval",
                "name": "Operations Head",
                "inputs": {
                    "rules": [
                        {
                            "id": "ops_dept",
                            "department": "Operations",
                            "min_amount": 0,
                            "max_amount": None
                        }
                    ]
                }
            }
        ],
        "groups": [
            {
                "id": "dept-approvals",
                "type": "sequential",
                "steps": ["it-approval", "hr-approval", "operations-approval"]
            }
        ],
        "flow": ["dept-approvals"]
    }
    
    print("\n1️⃣  IT Department Proposal")
    print("-" * 60)
    
    context_it = {
        "proposal": {
            "budget_requested": 2000000,
            "currency": "INR",
            "department": "IT",
            "project": "Cloud Migration"
        }
    }
    
    workflow_def = create_workflow(workflow_data)
    run_it, _ = await execute_workflow(workflow_def, context_it)
    
    print(f"Department: {context_it['proposal']['department']}")
    print(f"Budget: ₹{context_it['proposal']['budget_requested']:,}")
    print("\nStep Results:")
    for step in run_it.steps:
        icon = "✅" if step.status == "success" else "⏭️"
        print(f"  {icon} {step.name}: {step.status}")


async def demonstrate_direct_rule_evaluation():
    """
    Demonstrate direct use of StepExecutor for rule evaluation.
    """
    print("\n" + "=" * 80)
    print("DIRECT RULE EVALUATION DEMONSTRATION")
    print("=" * 80)
    
    executor = StepExecutor()
    
    # Create test rules
    rules = [
        StepRule(
            id="budget_low",
            currency="INR",
            min_amount=0,
            max_amount=1000000
        ),
        StepRule(
            id="budget_medium",
            currency="INR",
            min_amount=1000001,
            max_amount=5000000
        ),
        StepRule(
            id="budget_high",
            currency="INR",
            min_amount=5000001,
            max_amount=None
        )
    ]
    
    # Test different budget amounts
    test_cases = [
        {"amount": 500000, "currency": "INR", "expected": "budget_low"},
        {"amount": 2500000, "currency": "INR", "expected": "budget_medium"},
        {"amount": 10000000, "currency": "INR", "expected": "budget_high"},
        {"amount": 1000000, "currency": "USD", "expected": "none"},
    ]
    
    print("\nEvaluating Budget Rules:")
    print("-" * 60)
    
    for test in test_cases:
        context = {
            "proposal": {
                "budget_requested": test["amount"],
                "currency": test["currency"]
            }
        }
        
        mock_step = StepRun(
            step_id="test-step",
            name="Test Step",
            started_at=datetime.now(timezone.utc),
            completed_at=None,
            status="pending",
            inputs={},
            outputs={}
        )
        
        should_execute, reason = executor.should_execute_step(
            mock_step,
            context,
            rules
        )
        
        print(f"\nAmount: {test['currency']} {test['amount']:,}")
        print(f"Should Execute: {'Yes' if should_execute else 'No'}")
        print(f"Reason: {reason}")
        print(f"Expected Rule: {test['expected']}")


async def main():
    """Main entry point."""
    # Run all demonstrations
    await demonstrate_budget_threshold_rules()
    await demonstrate_currency_rules()
    await demonstrate_department_rules()
    await demonstrate_direct_rule_evaluation()
    
    print("\n" + "=" * 80)
    print("DEMONSTRATION COMPLETE")
    print("=" * 80)
    
    print("\n📊 Summary of Features Demonstrated:")
    print("  ✅ Budget threshold-based step execution")
    print("  ✅ Currency-specific approval routing")
    print("  ✅ Department-based approvals (future)")
    print("  ✅ Automatic step skipping based on rules")
    print("  ✅ Rule evaluation with detailed reasoning")
    print("  ✅ Support for min/max amount thresholds")
    print("  ✅ Multi-rule evaluation (ANY match executes)")


if __name__ == "__main__":
    # Run the demonstrations
    asyncio.run(main())