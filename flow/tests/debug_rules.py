#!/usr/bin/env python
"""Debug script to test rule evaluation."""
import asyncio
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent.parent))

from flow.framework.executor import execute_workflow, create_workflow
from flow.framework.step_executor import StepExecutor, StepRule
from flow.framework.runtime import StepRun

async def test_rules():
    # Create workflow with rules
    workflow_data = {
        "name": "Rule Debug Test",
        "workflow_id": "test-123",
        "steps": [
            {
                "id": "low-approval",
                "uses": "approval",
                "name": "Manager Approval",
                "inputs": {
                    "rules": [{
                        "id": "low_threshold",
                        "currency": "INR",
                        "min_amount": 0,
                        "max_amount": 100000
                    }]
                }
            },
            {
                "id": "high-approval",
                "uses": "approval",
                "name": "Director Approval",
                "inputs": {
                    "rules": [{
                        "id": "high_threshold",
                        "currency": "INR",
                        "min_amount": 100001,
                        "max_amount": None
                    }]
                }
            }
        ],
        "groups": [
            {
                "id": "approvals",
                "type": "sequential",
                "steps": ["low-approval", "high-approval"]
            }
        ],
        "flow": ["approvals"]
    }
    
    # Test with low amount
    print("Testing with amount: 50,000 INR")
    context_low = {
        "proposal": {
            "budget_requested": 50000,
            "currency": "INR"
        }
    }
    
    workflow_def = create_workflow(workflow_data)
    run_low, _ = await execute_workflow(workflow_def, context_low)
    
    print("\nResults for 50,000 INR:")
    for step in run_low.steps:
        print(f"  {step.name}: {step.status}")
        if step.status == "skipped" and step.outputs:
            print(f"    Reason: {step.outputs.get('reason', 'N/A')}")
    
    # Test with high amount
    print("\nTesting with amount: 500,000 INR")
    context_high = {
        "proposal": {
            "budget_requested": 500000,
            "currency": "INR"
        }
    }
    
    run_high, _ = await execute_workflow(workflow_def, context_high)
    
    print("\nResults for 500,000 INR:")
    for step in run_high.steps:
        print(f"  {step.name}: {step.status}")
        if step.status == "skipped" and step.outputs:
            print(f"    Reason: {step.outputs.get('reason', 'N/A')}")
    
    # Test direct rule evaluation
    print("\n" + "="*60)
    print("DIRECT RULE EVALUATION TEST")
    
    executor = StepExecutor()
    
    # Create rules
    low_rule = StepRule(
        id="low",
        currency="INR",
        min_amount=0,
        max_amount=100000
    )
    
    high_rule = StepRule(
        id="high",
        currency="INR",
        min_amount=100001,
        max_amount=None
    )
    
    # Test low amount with low rule
    mock_step = StepRun(
        step_id="test",
        name="Test",
        started_at=None,
        completed_at=None,
        status="pending",
        inputs={},
        outputs={}
    )
    
    should_exec, reason = executor.should_execute_step(
        mock_step,
        {"proposal": {"budget_requested": 50000, "currency": "INR"}},
        [low_rule]
    )
    print(f"\n50K with low rule (0-100K): should_exec={should_exec}, reason={reason}")
    
    should_exec, reason = executor.should_execute_step(
        mock_step,
        {"proposal": {"budget_requested": 50000, "currency": "INR"}},
        [high_rule]
    )
    print(f"50K with high rule (100K+): should_exec={should_exec}, reason={reason}")
    
    should_exec, reason = executor.should_execute_step(
        mock_step,
        {"proposal": {"budget_requested": 500000, "currency": "INR"}},
        [low_rule]
    )
    print(f"500K with low rule (0-100K): should_exec={should_exec}, reason={reason}")
    
    should_exec, reason = executor.should_execute_step(
        mock_step,
        {"proposal": {"budget_requested": 500000, "currency": "INR"}},
        [high_rule]
    )
    print(f"500K with high rule (100K+): should_exec={should_exec}, reason={reason}")

asyncio.run(test_rules())