"""
Example usage of the enhanced Conductor workflow.

This demonstrates how to use the Conductor workflow with:
- Workflow definitions containing step groups
- Parallel and sequential execution
- Child workflows for step isolation
- Database status tracking
"""
import asyncio
from flow.temporal import get_temporal_client
from flow.temporal.workflows import (
    ConductorWorkflow,
    ConductorInput,
    ConductorResult
)


# Example 1: Simple Sequential Workflow
simple_workflow_definition = {
    "id": "simple-workflow",
    "name": "Simple Sequential Workflow",
    "version": "1.0",
    "description": "A simple workflow with sequential steps",
    "groups": [
        {
            "id": "validation-group",
            "name": "Validation Steps",
            "mode": "sequential",
            "steps": [
                {
                    "id": "validate-input",
                    "name": "Validate Input Data",
                    "type": "task",
                    "uses": "validation",
                    "inputs": {"schema": "proposal_schema"},
                    "timeout_minutes": 5,
                    "retry_attempts": 2
                },
                {
                    "id": "check-budget",
                    "name": "Check Budget Availability",
                    "type": "task",
                    "uses": "budget_check",
                    "inputs": {"threshold": 0.8},
                    "critical": True
                }
            ]
        },
        {
            "id": "processing-group",
            "name": "Processing Steps",
            "mode": "sequential",
            "steps": [
                {
                    "id": "create-proposal",
                    "name": "Create Proposal",
                    "type": "task",
                    "uses": "proposal_creation",
                    "inputs": {}
                },
                {
                    "id": "notify-stakeholders",
                    "name": "Send Notifications",
                    "type": "notification",
                    "inputs": {"template": "proposal_created"}
                }
            ]
        }
    ]
}


# Example 2: Complex Parallel Workflow with Approvals
complex_workflow_definition = {
    "id": "capex-approval-workflow",
    "name": "CapEx Approval Workflow",
    "version": "2.0",
    "description": "Complex workflow with parallel execution and approvals",
    "metadata": {
        "category": "finance",
        "priority": "high"
    },
    "groups": [
        {
            "id": "parallel-validation",
            "name": "Parallel Validation",
            "mode": "parallel",  # Run all steps in parallel
            "continue_on_failure": False,
            "steps": [
                {
                    "id": "validate-proposal",
                    "name": "Validate Proposal Data",
                    "type": "task",
                    "uses": "validation",
                    "timeout_minutes": 10
                },
                {
                    "id": "check-compliance",
                    "name": "Check Compliance",
                    "type": "task",
                    "uses": "compliance_check",
                    "timeout_minutes": 15
                },
                {
                    "id": "budget-analysis",
                    "name": "Analyze Budget Impact",
                    "type": "task",
                    "uses": "budget_analysis",
                    "timeout_minutes": 20
                }
            ]
        },
        {
            "id": "approval-chain",
            "name": "Approval Chain",
            "mode": "sequential",  # Approvals must be sequential
            "steps": [
                {
                    "id": "manager-approval",
                    "name": "Manager Approval",
                    "type": "approval",
                    "uses": "approval",
                    "inputs": {
                        "approver_role": "manager",
                        "timeout_hours": 24
                    },
                    "critical": True
                },
                {
                    "id": "finance-approval",
                    "name": "Finance Team Approval",
                    "type": "approval",
                    "uses": "approval",
                    "inputs": {
                        "approver_role": "finance_manager",
                        "timeout_hours": 48
                    },
                    "critical": True
                },
                {
                    "id": "cfo-approval",
                    "name": "CFO Approval",
                    "type": "approval",
                    "uses": "approval",
                    "inputs": {
                        "approver_role": "cfo",
                        "timeout_hours": 72
                    },
                    "rules": [
                        {
                            "field": "amount",
                            "operator": "greater_than",
                            "value": 100000
                        }
                    ],
                    "critical": True
                }
            ]
        },
        {
            "id": "post-approval",
            "name": "Post Approval Actions",
            "mode": "parallel",
            "continue_on_failure": True,  # Continue even if some steps fail
            "steps": [
                {
                    "id": "create-po",
                    "name": "Create Purchase Order",
                    "type": "task",
                    "uses": "po_creation",
                    "critical": False
                },
                {
                    "id": "update-budget",
                    "name": "Update Budget System",
                    "type": "task",
                    "uses": "budget_update",
                    "critical": False
                },
                {
                    "id": "notify-all",
                    "name": "Notify All Stakeholders",
                    "type": "notification",
                    "uses": "notification",
                    "inputs": {
                        "template": "approval_complete",
                        "channels": ["email", "slack"]
                    },
                    "critical": False
                }
            ]
        }
    ]
}


async def run_simple_workflow():
    """Run the simple sequential workflow."""
    client = await get_temporal_client()
    
    # Prepare input
    conductor_input = ConductorInput(
        workflow_definition=simple_workflow_definition,
        context={
            "proposal_id": "PROP-2024-001",
            "amount": 50000,
            "department": "IT",
            "requester": "john.doe@example.com"
        },
        workflow_run_id="simple-run-001",
        account_id="account-123",
        user_id="user-456"
    )
    
    # Execute workflow
    result = await client.execute_workflow(
        ConductorWorkflow.run,
        conductor_input,
        id="simple-workflow-001",
        task_queue="workflow-queue"
    )
    
    print(f"Workflow Status: {result.status}")
    print(f"Completed Steps: {result.completed_steps}/{result.total_steps}")
    print(f"Duration: {result.duration_seconds:.2f} seconds")
    print(f"Outputs: {result.outputs}")
    
    return result


async def run_complex_workflow():
    """Run the complex workflow with parallel execution and approvals."""
    client = await get_temporal_client()
    
    # Prepare input
    conductor_input = ConductorInput(
        workflow_definition=complex_workflow_definition,
        context={
            "proposal_id": "CAPEX-2024-100",
            "amount": 250000,
            "currency": "USD",
            "department": "Operations",
            "requester": "jane.smith@example.com",
            "project_name": "Factory Automation",
            "business_case": "Increase production efficiency by 40%"
        },
        workflow_run_id="capex-run-100",
        account_id="account-123",
        user_id="user-789"
    )
    
    # Start workflow (non-blocking)
    handle = await client.start_workflow(
        ConductorWorkflow.run,
        conductor_input,
        id="capex-workflow-100",
        task_queue="workflow-queue"
    )
    
    print(f"Started workflow: {handle.id}")
    
    # Query progress periodically
    for _ in range(5):
        await asyncio.sleep(10)
        progress = await handle.query(ConductorWorkflow.get_progress)
        print(f"Progress: {progress}")
    
    # Wait for completion
    result = await handle.result()
    
    print(f"\n=== Workflow Completed ===")
    print(f"Status: {result.status}")
    print(f"Groups: {result.completed_groups}/{result.total_groups}")
    print(f"Steps: {result.completed_steps}/{result.total_steps}")
    print(f"Duration: {result.duration_seconds:.2f} seconds")
    
    if result.errors:
        print(f"Errors: {result.errors}")
    
    return result


async def cancel_workflow_example():
    """Example of cancelling a running workflow."""
    client = await get_temporal_client()
    
    # Start a long-running workflow
    conductor_input = ConductorInput(
        workflow_definition=complex_workflow_definition,
        context={"test": True},
        workflow_run_id="cancel-test-001"
    )
    
    handle = await client.start_workflow(
        ConductorWorkflow.run,
        conductor_input,
        id="cancel-workflow-001",
        task_queue="workflow-queue"
    )
    
    print(f"Started workflow: {handle.id}")
    
    # Wait a bit then cancel
    await asyncio.sleep(5)
    
    print("Sending cancel signal...")
    await handle.signal(ConductorWorkflow.cancel)
    
    # Wait for workflow to complete (with cancelled status)
    result = await handle.result()
    print(f"Final status: {result.status}")
    
    return result


if __name__ == "__main__":
    # Run examples
    asyncio.run(run_simple_workflow())
    # asyncio.run(run_complex_workflow())
    # asyncio.run(cancel_workflow_example())