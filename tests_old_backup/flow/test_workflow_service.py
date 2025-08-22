#!/usr/bin/env python3
"""
Test script for the comprehensive workflow service.

This demonstrates how to use the workflow service API.
"""
import asyncio
import json
from datetime import datetime
from uuid import uuid4

from flow.workflow_service import (
    start_workflow,
    approve_workflow_step,
    get_workflow_run_status
)


async def test_workflow_service():
    """Test the workflow service with a sample CapEx workflow."""
    
    print("=" * 60)
    print("WORKFLOW SERVICE TEST")
    print("=" * 60)
    
    # 1. Define a sample CapEx workflow
    workflow_input = {
        "name": "CapEx Approval Workflow",
        "steps": [
            {
                "id": "validate",
                "name": "Validate Proposal",
                "uses": "validation",
                "type": "task",
                "inputs": {
                    "required_fields": ["amount", "department", "justification"],
                    "validate_budget_code": True
                }
            },
            {
                "id": "budget_check",
                "name": "Check Budget",
                "uses": "http_request",
                "type": "task",
                "inputs": {
                    "method": "GET",
                    "url": "/api/v1/budget/check",
                    "params": {
                        "department": "IT",
                        "amount": 50000
                    }
                }
            },
            {
                "id": "manager_approval",
                "name": "Manager Approval",
                "uses": "approval",
                "type": "approval",
                "inputs": {
                    "approver": "manager@company.com",
                    "timeout_hours": 24,
                    "auto_approve": False,
                    "threshold": 10000
                }
            },
            {
                "id": "finance_approval",
                "name": "Finance Approval",
                "uses": "approval",
                "type": "approval",
                "inputs": {
                    "approver": "finance@company.com",
                    "timeout_hours": 48,
                    "auto_approve": False
                }
            },
            {
                "id": "create_po",
                "name": "Create Purchase Order",
                "uses": "http_request",
                "type": "task",
                "inputs": {
                    "method": "POST",
                    "url": "/api/v1/purchase-orders",
                    "body": {
                        "vendor": "Tech Supplies Inc",
                        "amount": 50000
                    }
                }
            },
            {
                "id": "notify",
                "name": "Send Notifications",
                "uses": "notification",
                "type": "task",
                "inputs": {
                    "template": "capex_approved",
                    "recipients": ["user@company.com", "manager@company.com"]
                }
            }
        ],
        "groups": [
            {
                "name": "validation",
                "steps": ["validate", "budget_check"],
                "execution_type": "parallel",
                "stop_on_failure": True
            },
            {
                "name": "approvals",
                "steps": ["manager_approval", "finance_approval"],
                "execution_type": "sequential",
                "stop_on_failure": True
            },
            {
                "name": "completion",
                "steps": ["create_po", "notify"],
                "execution_type": "parallel",
                "stop_on_failure": False
            }
        ],
        "metadata": {
            "category": "IT Equipment",
            "priority": "high",
            "fiscal_year": "2024"
        }
    }
    
    # 2. Define execution context
    context = {
        "account_id": str(uuid4()),
        "user_id": "user123",
        "proposal_id": "CAPEX-2024-001",
        "amount": 50000,
        "currency": "USD",
        "department": "IT",
        "justification": "New servers for production environment",
        "budget_code": "IT-2024-INF-001"
    }
    
    # 3. Start the workflow
    print("\n1. Starting workflow...")
    result = await start_workflow(workflow_input, context)
    
    if result["status"] == "running":
        run_id = result["run_id"]
        print(f"   ✓ Workflow started successfully")
        print(f"   Run ID: {run_id}")
        print(f"   Total steps: {result['total_steps']}")
        print(f"   Message: {result['message']}")
    else:
        print(f"   ✗ Failed to start workflow: {result['message']}")
        return
    
    # 4. Check initial status
    print("\n2. Checking initial status...")
    await asyncio.sleep(2)  # Wait for workflow to initialize
    
    status = await get_workflow_run_status(run_id)
    print(f"   Status: {status['status']}")
    print(f"   Progress: {status['progress']['completed']}/{status['progress']['total']} steps")
    print(f"   Current step: {status.get('current_step', 'None')}")
    
    # 5. Display pending approvals
    if status.get("pending_approvals"):
        print("\n3. Pending approvals detected:")
        for approval in status["pending_approvals"]:
            print(f"   - Request ID: {approval['approval_request_id']}")
            print(f"     Approver: {approval['approver']}")
            print(f"     Amount: {approval['currency']} {approval['amount']}")
            print(f"     Timeout: {approval['timeout_at']}")
    
    # 6. Simulate approval (in production, this would be done via API)
    print("\n4. Simulating manager approval...")
    await asyncio.sleep(2)
    
    # Note: In a real scenario, you would get the actual approval_request_id
    # from the pending_approvals list
    approval_result = await approve_workflow_step(
        step_id="manager_approval",  # or use approval_request_id
        user_id="manager@company.com",
        decision=True,
        comment="Approved - within budget allocation"
    )
    
    if approval_result["success"]:
        print(f"   ✓ Approval processed successfully")
        print(f"   Decision: {'Approved' if approval_result['decision'] else 'Rejected'}")
    else:
        print(f"   ✗ Failed to process approval: {approval_result['message']}")
    
    # 7. Check status after approval
    print("\n5. Checking status after approval...")
    await asyncio.sleep(2)
    
    status = await get_workflow_run_status(run_id)
    print(f"   Status: {status['status']}")
    print(f"   Progress: {status['progress']['completed']}/{status['progress']['total']} steps")
    print(f"   Progress %: {status['progress']['percentage']}%")
    
    # 8. Display step details
    print("\n6. Step execution details:")
    for step in status["steps"]:
        status_symbol = {
            "completed": "✓",
            "approved": "✓",
            "running": "⟳",
            "pending": "○",
            "pending_approval": "⏸",
            "failed": "✗",
            "rejected": "✗"
        }.get(step["status"], "?")
        
        print(f"   {status_symbol} {step['name']}")
        print(f"     ID: {step['step_id']}")
        print(f"     Status: {step['status']}")
        if step["started_at"]:
            print(f"     Started: {step['started_at']}")
        if step["completed_at"]:
            print(f"     Completed: {step['completed_at']}")
    
    # 9. Final summary
    print("\n" + "=" * 60)
    print("TEST SUMMARY")
    print("=" * 60)
    print(f"Workflow Run ID: {run_id}")
    print(f"Final Status: {status['status']}")
    print(f"Total Duration: {status.get('completed_at', 'Still running')}")
    print(f"Steps Completed: {status['progress']['completed']}/{status['progress']['total']}")
    
    # Return the final status for verification
    return status


async def main():
    """Main test function."""
    try:
        # Run the test
        final_status = await test_workflow_service()
        
        # Display results
        print("\n✅ Test completed successfully!")
        
        # Pretty print the final status
        print("\nFinal workflow status (JSON):")
        print(json.dumps(final_status, indent=2, default=str))
        
    except Exception as e:
        print(f"\n❌ Test failed with error: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    # Run the async main function
    asyncio.run(main())