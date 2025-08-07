#!/usr/bin/env python
"""Test rule extraction from steps."""
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent.parent))

from flow.framework.executor import _extract_step_rules
from flow.framework.step_agents import Step

# Create a step with rules
step = Step(
    id='low-approval',
    uses='approval',
    name='Manager Approval',
    inputs={
        'rules': [{
            'id': 'low_threshold',
            'currency': 'INR',
            'min_amount': 0,
            'max_amount': 100000
        }]
    }
)

context = {
    "proposal": {
        "budget_requested": 50000,
        "currency": "INR"
    }
}

rules = _extract_step_rules(step, context)
print(f"Step: {step.name}")
print(f"Rules extracted: {rules}")
if rules:
    print(f"Number of rules: {len(rules)}")
    for rule in rules:
        print(f"  Rule ID: {rule.id}")
        print(f"  Currency: {rule.currency}")
        print(f"  Min amount: {rule.min_amount}")
        print(f"  Max amount: {rule.max_amount}")
else:
    print("No rules found!")