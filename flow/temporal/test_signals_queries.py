"""
Test script demonstrating Temporal workflow signals and queries.

This script shows how to:
1. Start a workflow
2. Query its status while running
3. Send signals to control execution
4. Handle long-running approval workflows
"""
import asyncio
import json
from datetime import datetime
from typing import Dict, Any
from uuid import uuid4
import time

# Add parent directory to path
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent.parent))

from flow.temporal.agent_workflow_runner_with_signals import (
    AgentWorkflowRunnerWithSignals,
    LongRunningApprovalWorkflow
)


async def demonstrate_workflow_signals():
    """
    Demonstrate workflow signals and queries.
    
    This simulates how a client would interact with the workflow.
    """
    print("\n" + "=" * 80)
    print("TEMPORAL WORKFLOW SIGNALS & QUERIES DEMONSTRATION")
    print("=" * 80)
    
    # In production, this would use the actual Temporal client:
    # client = await Client.connect("localhost:7233")
    
    # For demonstration, we'll simulate the workflow execution
    print("\n1️⃣  STARTING WORKFLOW WITH SIGNALS SUPPORT")
    print("-" * 60)
    
    workflow_data = {
        "name": "Signal-Enabled Workflow",
        "workflow_id": str(uuid4()),
        "steps": [
            {"id": "step-1", "uses": "validation", "name": "Validate Input", "inputs": {}},
            {"id": "step-2", "uses": "approval", "name": "Manager Approval", "inputs": {}},
            {"id": "step-3", "uses": "approval", "name": "Director Approval", "inputs": {}},
            {"id": "step-4", "uses": "notification", "name": "Send Notification", "inputs": {}},
            {"id": "step-5", "uses": "transform", "name": "Process Data", "inputs": {}},
        ],
        "groups": [
            {"id": "validation", "steps": ["step-1"], "type": "sequential"},
            {"id": "approvals", "steps": ["step-2", "step-3"], "type": "sequential"},
            {"id": "completion", "steps": ["step-4", "step-5"], "type": "sequential"}
        ],
        "flow": ["validation", "approvals", "completion"]
    }
    
    context_data = {
        "account_id": "acc-123",
        "user_id": "usr-456",
        "amount": 500000,
        "department": "Engineering"
    }
    
    # Create workflow instance
    workflow = AgentWorkflowRunnerWithSignals()
    
    # Start workflow execution in background
    print("✅ Starting workflow execution...")
    execution_task = asyncio.create_task(
        workflow.run(workflow_data, context_data)
    )
    
    # Wait a moment for workflow to start
    await asyncio.sleep(0.1)
    
    print("\n2️⃣  QUERYING WORKFLOW STATUS")
    print("-" * 60)
    
    # Query initial status
    status = workflow.status()
    print(f"Initial Status: {json.dumps(status, indent=2)}")
    
    # Query step status
    step_status = workflow.step_status()
    print(f"\nStep Status: {json.dumps(step_status, indent=2)}")
    
    print("\n3️⃣  DEMONSTRATING PAUSE/RESUME")
    print("-" * 60)
    
    # Wait for some steps to complete
    await asyncio.sleep(0.2)
    
    # Send pause signal
    print("⏸️  Sending PAUSE signal...")
    await workflow.pause("Testing pause functionality")
    
    # Query status while paused
    status = workflow.status()
    print(f"Status while paused: {status['status']}")
    print(f"Pause reason: {status['pause_reason']}")
    
    # Wait a moment
    await asyncio.sleep(0.5)
    
    # Send resume signal
    print("\n▶️  Sending RESUME signal...")
    await workflow.resume()
    
    # Query status after resume
    await asyncio.sleep(0.1)
    status = workflow.status()
    print(f"Status after resume: {status['status']}")
    
    print("\n4️⃣  DEMONSTRATING CANCELLATION")
    print("-" * 60)
    
    # Create another workflow for cancellation demo
    cancel_workflow = AgentWorkflowRunnerWithSignals()
    cancel_task = asyncio.create_task(
        cancel_workflow.run(workflow_data, context_data)
    )
    
    # Wait for it to start
    await asyncio.sleep(0.1)
    
    # Query progress
    status = cancel_workflow.status()
    print(f"Progress before cancel: {status['progress']['completed_steps']}/{status['progress']['total_steps']} steps")
    
    # Send cancel signal
    print("\n🛑 Sending CANCEL signal...")
    await cancel_workflow.cancel("User requested cancellation")
    
    # Wait for cancellation to process
    await asyncio.sleep(0.1)
    
    # Query final status
    status = cancel_workflow.status()
    print(f"Final status: {status['status']}")
    print(f"Cancel reason: {status['cancel_reason']}")
    print(f"Completed steps: {status['progress']['completed_steps']}/{status['progress']['total_steps']}")
    
    # Get final result
    try:
        cancel_result = await cancel_task
        print(f"\nCancelled workflow result: {json.dumps(cancel_result, indent=2)}")
    except:
        pass
    
    print("\n5️⃣  LONG-RUNNING APPROVAL WORKFLOW")
    print("-" * 60)
    
    # Create approval workflow
    approval_workflow = LongRunningApprovalWorkflow()
    
    approval_request = {
        "title": "CapEx Approval Request",
        "amount": 2500000,
        "department": "IT Infrastructure",
        "justification": "Data center expansion",
        "timeout_hours": 72
    }
    
    print(f"Starting approval workflow for: {approval_request['title']}")
    
    # Start approval workflow
    approval_task = asyncio.create_task(
        approval_workflow.run(approval_request)
    )
    
    # Wait a moment
    await asyncio.sleep(0.1)
    
    # Query approval status
    approval_status = approval_workflow.status()
    print(f"\nApproval status: {approval_status['status']}")
    
    # Simulate approval decision
    print("\n✅ Sending APPROVE signal...")
    await approval_workflow.approve(
        approver="director@company.com",
        comments="Approved for Q4 budget"
    )
    
    # Wait for approval to process
    await asyncio.sleep(0.1)
    
    # Query final status
    approval_status = approval_workflow.status()
    print(f"Final approval status: {json.dumps(approval_status, indent=2)}")
    
    # Get approval result
    approval_result = await approval_task
    print(f"\nApproval workflow result: {json.dumps(approval_result, indent=2)}")
    
    # Wait for original workflow to complete
    print("\n6️⃣  WAITING FOR ORIGINAL WORKFLOW TO COMPLETE")
    print("-" * 60)
    
    result = await execution_task
    print(f"Original workflow completed with status: {result['status']}")
    
    # Query final outputs
    outputs = workflow.outputs()
    print(f"\nFinal outputs: {len(outputs['outputs'])} items")
    
    print("\n" + "=" * 80)
    print("DEMONSTRATION COMPLETE")
    print("=" * 80)
    
    print("\n📝 Summary of Features Demonstrated:")
    print("   ✅ Started workflows with signal support")
    print("   ✅ Queried live status during execution")
    print("   ✅ Paused and resumed workflow execution")
    print("   ✅ Cancelled running workflow")
    print("   ✅ Handled long-running approval with signals")
    print("   ✅ Retrieved outputs and final status")


async def demonstrate_real_temporal_usage():
    """
    Show how to use signals and queries with actual Temporal client.
    
    This is example code for production use.
    """
    print("\n📚 EXAMPLE: Real Temporal Client Usage")
    print("-" * 60)
    
    example_code = '''
# Import Temporal client
from temporalio.client import Client

# Connect to Temporal
client = await Client.connect("localhost:7233")

# Start a workflow
handle = await client.start_workflow(
    AgentWorkflowRunnerWithSignals.run,
    workflow_data,
    context_data,
    id=f"workflow-{uuid4()}",
    task_queue="agent-workflows"
)

# Query workflow status
status = await handle.query(AgentWorkflowRunnerWithSignals.status)
print(f"Current status: {status}")

# Send pause signal
await handle.signal(AgentWorkflowRunnerWithSignals.pause, "Pausing for review")

# Send resume signal
await handle.signal(AgentWorkflowRunnerWithSignals.resume)

# Send cancel signal
await handle.signal(AgentWorkflowRunnerWithSignals.cancel, "Cancelled by user")

# Query step status
step_status = await handle.query(AgentWorkflowRunnerWithSignals.step_status)
print(f"Step progress: {step_status}")

# Query outputs
outputs = await handle.query(AgentWorkflowRunnerWithSignals.outputs)
print(f"Current outputs: {outputs}")

# Wait for workflow to complete
result = await handle.result()
print(f"Final result: {result}")
'''
    
    print(example_code)
    
    print("\n🔗 Integration Points:")
    print("   - REST API endpoints can send signals")
    print("   - UI dashboards can query status")
    print("   - Admin tools can cancel workflows")
    print("   - Monitoring systems can track progress")


async def main():
    """Main entry point."""
    # Run demonstrations
    await demonstrate_workflow_signals()
    await demonstrate_real_temporal_usage()


if __name__ == "__main__":
    # Run the demonstrations
    asyncio.run(main())