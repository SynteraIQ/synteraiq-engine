#!/usr/bin/env python3
"""
Example usage of the CapEx workflow API.

Shows how to create and manage CapEx proposal workflows.
"""
import asyncio
import httpx
from decimal import Decimal
import json


async def create_capex_workflow_example():
    """
    Example of creating a CapEx workflow via API.
    """
    # API configuration
    base_url = "http://localhost:8000/api/v1"
    
    # Get auth token (in production, use proper auth flow)
    auth_token = "your-jwt-token-here"
    
    headers = {
        "Authorization": f"Bearer {auth_token}",
        "Content-Type": "application/json"
    }
    
    # Example 1: Small purchase (< 10K) - Single approval
    print("=" * 60)
    print("Example 1: Small IT Purchase")
    print("-" * 60)
    
    small_purchase = {
        "proposal_id": "CAPEX-2024-001",
        "user_id": "user-123",
        "title": "New Development Laptops",
        "description": "Purchase 5 MacBook Pro laptops for development team",
        "amount": "7500.00",
        "currency": "USD",
        "department": "IT",
        "priority": "medium",
        "budget_code": "IT-EQUIP-2024",
        "vendor": "Apple Inc.",
        "justification": "Replace aging equipment to improve developer productivity"
    }
    
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{base_url}/capex/proposals/workflow",
            json=small_purchase,
            headers=headers
        )
        
        if response.status_code == 201:
            result = response.json()
            print(f"✓ Workflow created: {result['workflow_run_id']}")
            print(f"  Status: {result['status']}")
            print(f"  Total steps: {result['total_steps']}")
            print(f"  Approvers: {', '.join(result['approvers'])}")
            print(f"  Temporal ID: {result.get('temporal_workflow_id', 'N/A')}")
        else:
            print(f"✗ Error: {response.status_code} - {response.text}")
    
    # Example 2: Medium purchase (10K-100K) - Multiple approvals
    print("\n" + "=" * 60)
    print("Example 2: Medium Operations Purchase")
    print("-" * 60)
    
    medium_purchase = {
        "proposal_id": "CAPEX-2024-002",
        "user_id": "user-456",
        "title": "Warehouse Equipment Upgrade",
        "description": "New conveyor system for warehouse",
        "amount": "45000.00",
        "currency": "USD",
        "department": "Operations",
        "priority": "high",
        "budget_code": "OPS-EQUIP-2024",
        "vendor": "Industrial Systems Corp",
        "justification": "Increase throughput by 30% and reduce manual handling",
        "expected_roi": "25.5"
    }
    
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{base_url}/capex/proposals/workflow",
            json=medium_purchase,
            headers=headers
        )
        
        if response.status_code == 201:
            result = response.json()
            print(f"✓ Workflow created: {result['workflow_run_id']}")
            print(f"  Requires {len(result['approvers'])} approvals")
            print(f"  Approvers: {', '.join(result['approvers'])}")
            workflow_id = result['workflow_run_id']
            
            # Check status
            await asyncio.sleep(2)
            status_response = await client.get(
                f"{base_url}/capex/workflows/{workflow_id}/status",
                headers=headers
            )
            
            if status_response.status_code == 200:
                status = status_response.json()
                print(f"\n  Current Status:")
                print(f"    Progress: {status['progress_percentage']}%")
                print(f"    Current step: {status.get('current_step', 'N/A')}")
                print(f"    Completed: {status['completed_steps']}/{status['total_steps']}")
    
    # Example 3: Large purchase (>100K) - CFO approval required
    print("\n" + "=" * 60)
    print("Example 3: Large Critical Purchase")
    print("-" * 60)
    
    large_purchase = {
        "proposal_id": "CAPEX-2024-003",
        "user_id": "user-789",
        "title": "Data Center Expansion",
        "description": "New server infrastructure for data center",
        "amount": "250000.00",
        "currency": "USD",
        "department": "IT",
        "priority": "critical",  # Will add VP approval
        "budget_code": "IT-INFRA-2024",
        "vendor": "Dell Technologies",
        "justification": "Support 200% growth in data processing needs",
        "expected_roi": "40.0",
        "attachments": [
            "https://docs.company.com/proposals/datacenter-expansion.pdf",
            "https://docs.company.com/quotes/dell-quote-2024.pdf"
        ],
        "metadata": {
            "project_code": "DC-EXP-2024",
            "cost_center": "CC-1000",
            "requires_board_approval": True
        }
    }
    
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{base_url}/capex/proposals/workflow",
            json=large_purchase,
            headers=headers
        )
        
        if response.status_code == 201:
            result = response.json()
            print(f"✓ Workflow created: {result['workflow_run_id']}")
            print(f"  Critical priority - expedited processing")
            print(f"  Requires {len(result['approvers'])} approvals:")
            for approver in result['approvers']:
                print(f"    - {approver}")
            print(f"  Estimated completion: {result.get('estimated_completion', 'N/A')}")


def print_workflow_structure():
    """
    Print the dynamic workflow structure for different amounts.
    """
    print("\n" + "=" * 60)
    print("DYNAMIC WORKFLOW STRUCTURE")
    print("=" * 60)
    
    print("\n1. Amount < $10,000:")
    print("   ├─ Validation & Budget Check (parallel)")
    print("   ├─ Department Manager Approval")
    print("   └─ Create PO & Notify (parallel)")
    
    print("\n2. Amount $10,000 - $100,000:")
    print("   ├─ Validation & Budget Check (parallel)")
    print("   ├─ Department Manager Approval")
    print("   ├─ Finance Manager Approval")
    print("   └─ Create PO & Notify (parallel)")
    
    print("\n3. Amount > $100,000:")
    print("   ├─ Validation & Budget Check (parallel)")
    print("   ├─ Department Manager Approval")
    print("   ├─ Finance Manager Approval")
    print("   ├─ CFO Approval")
    print("   └─ Create PO & Notify (parallel)")
    
    print("\n4. Critical Priority (any amount):")
    print("   └─ Add VP Operations Approval to chain")
    
    print("\nApproval Features:")
    print("  • Auto-approval for amounts < $5,000 (department manager)")
    print("  • 48-hour timeout (24 hours for critical)")
    print("  • Escalation paths defined per role")
    print("  • Parallel execution where possible")
    print("  • Temporal orchestration with retry logic")


async def main():
    """Run examples."""
    print_workflow_structure()
    print("\n" + "=" * 60)
    print("API EXAMPLES")
    print("=" * 60)
    await create_capex_workflow_example()


if __name__ == "__main__":
    asyncio.run(main())