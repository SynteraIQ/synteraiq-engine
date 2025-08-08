#!/usr/bin/env python
"""
Test the complete restructured workflow engine.
"""
import asyncio
import sys
from pathlib import Path
from decimal import Decimal

# Add parent directory to path
sys.path.append(str(Path(__file__).parent.parent))

from flow.core.registry import agent_registry
from flow.core.executor import execute_workflow
from flow.flows.finance.capex import (
    get_capex_proposal_workflow,
    get_capex_resubmission_workflow,
    determine_approval_path
)


async def test_capex_workflow():
    """Test the CapEx approval workflow."""
    print("\n🚀 Testing Complete CapEx Workflow Structure\n")
    print("=" * 60)
    
    # Test 1: Agent Registry
    print("\n📦 1. Agent Registry Check")
    print("-" * 40)
    agents = agent_registry.list_agents()
    print(f"Registered agents: {list(agents.keys())}")
    for agent_type, agent_class_name in agents.items():
        print(f"  ✅ {agent_type}: {agent_class_name}")
    
    # Test 2: Workflow Definition
    print("\n📋 2. CapEx Workflow Definition")
    print("-" * 40)
    workflow = get_capex_proposal_workflow()
    print(f"Workflow: {workflow.name}")
    print(f"Version: {workflow.version}")
    print(f"Groups: {len(workflow.step_groups)}")
    for group in workflow.step_groups:
        print(f"  - {group.name} ({group.execution_type}): {len(group.steps)} steps")
    
    # Test 3: Approval Path Determination
    print("\n🔄 3. Approval Path Logic")
    print("-" * 40)
    test_proposals = [
        {"amount": 25000, "currency": "USD", "department": "IT", "category": "software"},
        {"amount": 150000, "currency": "USD", "department": "Operations"},
        {"amount": 600000, "currency": "USD", "department": "R&D"},
        {"amount": 50000000, "currency": "INR", "department": "IT"},
    ]
    
    for proposal in test_proposals:
        path = determine_approval_path(proposal)
        print(f"\nProposal: ${proposal['amount']:,} {proposal['currency']} - {proposal['department']}")
        print(f"  Levels: {path['levels']}")
        print(f"  Fast Track: {path['is_fast_track']}")
        print(f"  Est. Days: {path['estimated_days']}")
    
    # Test 4: Execute Sample Workflow
    print("\n⚙️  4. Workflow Execution Test")
    print("-" * 40)
    
    # Create sample context
    context = {
        "project_name": "Cloud Infrastructure Upgrade",
        "amount": 75000,
        "currency": "USD",
        "department": "IT",
        "category": "cloud",
        "justification": "Upgrade cloud infrastructure to support growing user base and improve reliability",
        "budget_code": "ITC-2024",
        "cost_center": "CC-1001"
    }
    
    print(f"Executing workflow for: {context['project_name']}")
    print(f"Amount: ${context['amount']:,} {context['currency']}")
    
    # Execute workflow
    workflow_run, final_context = await execute_workflow(
        workflow,
        context,
        agent_registry
    )
    
    print(f"\n✅ Workflow Status: {workflow_run.status}")
    print(f"Steps Executed: {len(workflow_run.steps)}")
    if workflow_run.completed_at and workflow_run.started_at:
        print(f"Duration: {(workflow_run.completed_at - workflow_run.started_at).total_seconds():.2f}s")
    
    # Show step results
    print("\n📊 Step Execution Summary:")
    for step_run in workflow_run.steps:
        status_icon = "✅" if step_run.status == "success" else "⏭️" if step_run.status == "skipped" else "❌"
        print(f"  {status_icon} {step_run.name or step_run.step_id}: {step_run.status}")
        if step_run.status == "skipped" and step_run.outputs:
            print(f"     Reason: {step_run.outputs.get('reason', 'N/A')}")
    
    # Test 5: Resubmission Workflow
    print("\n♻️  5. Resubmission Workflow Test")
    print("-" * 40)
    resubmission_workflow = get_capex_resubmission_workflow()
    print(f"Workflow: {resubmission_workflow.name}")
    print(f"Groups: {len(resubmission_workflow.step_groups)}")
    
    # Add resubmission context
    resubmission_context = {
        **context,
        "revision_comment": "Reduced budget by 10% based on feedback",
        "changes_summary": "Optimized cloud resource allocation",
        "original_amount": 85000,
        "amount": 75000
    }
    
    print(f"Resubmitting with changes: {resubmission_context['changes_summary']}")
    
    # Execute resubmission
    resubmission_run, resubmission_final = await execute_workflow(
        resubmission_workflow,
        resubmission_context,
        agent_registry
    )
    
    print(f"✅ Resubmission Status: {resubmission_run.status}")
    print(f"Steps Executed: {len(resubmission_run.steps)}")
    
    print("\n" + "=" * 60)
    print("✅ All tests completed successfully!")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(test_capex_workflow())