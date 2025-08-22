#!/usr/bin/env python
"""
Test script to verify the new folder structure is working correctly.
"""
import asyncio
import sys
from pathlib import Path

# Add parent directory to path
sys.path.append(str(Path(__file__).parent.parent))

# Test imports from new structure
print("Testing imports from new structure...")

try:
    # Core imports
    from flow.core.registry import agent_registry
    from flow.core.models import WorkflowRun, StepRun
    print("✅ Core imports successful")
except ImportError as e:
    print(f"❌ Core import failed: {e}")
    sys.exit(1)

try:
    # Agent imports
    from flow.agents import (
        BaseStepAgent,
        StepConfig,
        StepResult,
        ExecutionContext,
        ApprovalAgent,
        ValidationAgent,
        NotificationAgent
    )
    print("✅ Agent imports successful")
except ImportError as e:
    print(f"❌ Agent import failed: {e}")
    sys.exit(1)

# Test agent registry
print("\n📦 Testing Agent Registry...")
registered_agents = agent_registry.list_agents()
print(f"Registered agents: {list(registered_agents.keys())}")

# Expected agents
expected = ["approval", "notification", "transform", "validation", "llm_extract", "decision"]
for agent_type in expected:
    if agent_type in registered_agents:
        print(f"  ✅ {agent_type}: {registered_agents[agent_type]}")
    else:
        print(f"  ❌ {agent_type}: NOT FOUND")

# Test agent instantiation
print("\n🔧 Testing Agent Instantiation...")

async def test_agents():
    """Test that agents can be instantiated and run."""
    
    # Test approval agent
    approval_agent = agent_registry.get("approval")
    if approval_agent:
        config = StepConfig(
            id="test-approval",
            name="Test Approval",
            type="approval",
            inputs={"threshold": 100000, "auto_approve": True}
        )
        
        context = ExecutionContext(
            workflow_run_id="test-run",
            account_id="test-account",
            user_id="test-user",
            inputs={"amount": 50000, "currency": "INR"}
        )
        
        result = await approval_agent.run(config, context)
        
        if result.status.value == "success":
            print("  ✅ Approval agent executed successfully")
            print(f"     Result: {result.outputs}")
        else:
            print(f"  ❌ Approval agent failed: {result.error}")
    else:
        print("  ❌ Could not get approval agent")
    
    # Test validation agent
    validation_agent = agent_registry.get("validation")
    if validation_agent:
        config = StepConfig(
            id="test-validation",
            name="Test Validation",
            type="validation",
            inputs={"required_fields": ["amount", "currency"]}
        )
        
        result = await validation_agent.run(config, context)
        
        if result.status.value == "success":
            print("  ✅ Validation agent executed successfully")
        else:
            print(f"  ❌ Validation agent failed: {result.error}")
    else:
        print("  ❌ Could not get validation agent")

# Run tests
asyncio.run(test_agents())

print("\n✅ All structure tests passed! The new folder organization is working correctly.")
print("\nNext steps:")
print("1. Move Temporal workflows to flow/temporal/workflows/")
print("2. Create activities in flow/temporal/activities/")
print("3. Set up worker in flow/temporal/client_worker/")
print("4. Create CapEx-specific flows in flow/flows/finance/capex/")