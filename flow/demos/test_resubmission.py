#!/usr/bin/env python
"""
Demonstration of workflow resubmission functionality.

This script shows how the resubmission feature works:
1. Create and execute an initial workflow run
2. Resubmit it with updated context
3. Track revision history
4. Launch new Temporal workflow for resubmission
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
from flow.framework.runtime import WorkflowRun, StepRun


async def demonstrate_resubmission():
    """
    Demonstrate the complete workflow resubmission flow.
    """
    print("\n" + "=" * 80)
    print("WORKFLOW RESUBMISSION DEMONSTRATION")
    print("=" * 80)
    
    # 1. Create initial workflow definition
    print("\n1️⃣  CREATING INITIAL WORKFLOW")
    print("-" * 60)
    
    workflow_data = {
        "name": "CapEx Approval Workflow",
        "workflow_id": str(uuid4()),
        "steps": [
            {
                "id": "budget-validation",
                "uses": "validation",
                "name": "Validate Budget",
                "inputs": {"required_fields": ["amount", "department"]}
            },
            {
                "id": "manager-approval",
                "uses": "approval",
                "name": "Manager Approval",
                "inputs": {"threshold": 1000000}
            },
            {
                "id": "finance-approval",
                "uses": "approval",
                "name": "Finance Approval",
                "inputs": {"threshold": 5000000}
            },
            {
                "id": "notification",
                "uses": "notification",
                "name": "Send Notification",
                "inputs": {"template": "approval_complete"}
            }
        ],
        "groups": [
            {
                "id": "validation",
                "type": "sequential",
                "steps": ["budget-validation"]
            },
            {
                "id": "approvals",
                "type": "sequential",
                "steps": ["manager-approval", "finance-approval"],
                "stop_on_failure": True
            },
            {
                "id": "completion",
                "type": "sequential",
                "steps": ["notification"]
            }
        ],
        "flow": ["validation", "approvals", "completion"]
    }
    
    # Initial context with an error (amount too low)
    initial_context = {
        "account_id": "acc-123",
        "user_id": "usr-456",
        "amount": 500,  # Too low - will fail validation
        "department": "Engineering",
        "project_name": "Infrastructure Upgrade",
        "fiscal_year": 2024
    }
    
    print(f"Workflow: {workflow_data['name']}")
    print(f"Initial Context:")
    print(f"  - Amount: ${initial_context['amount']:,}")
    print(f"  - Department: {initial_context['department']}")
    print(f"  - Project: {initial_context['project_name']}")
    
    # 2. Execute initial workflow (will fail)
    print("\n2️⃣  EXECUTING INITIAL WORKFLOW")
    print("-" * 60)
    
    workflow_def = create_workflow(workflow_data)
    initial_run, final_context = await execute_workflow(workflow_def, initial_context)
    
    print(f"Initial Run ID: {initial_run.id}")
    print(f"Status: {initial_run.status}")
    print(f"Duration: {initial_run.total_duration_ms}ms")
    
    # Show step results
    print("\nStep Results:")
    for step in initial_run.steps:
        status_icon = "✅" if step.status == "success" else "❌"
        print(f"  {status_icon} {step.name}: {step.status}")
        if step.error:
            print(f"     Error: {step.error}")
    
    # 3. Prepare resubmission with corrected context
    print("\n3️⃣  PREPARING RESUBMISSION")
    print("-" * 60)
    
    # Updated context with correct amount
    updated_context = initial_context.copy()
    updated_context["amount"] = 2500000  # Corrected amount
    updated_context["justification"] = "Budget error corrected - actual amount is $2.5M"
    
    revision_comment = "Fixed budget amount error - was entered as $500 instead of $2,500,000"
    
    print(f"Revision Comment: {revision_comment}")
    print(f"Updated Context:")
    print(f"  - Amount: ${updated_context['amount']:,} (was ${initial_context['amount']:,})")
    print(f"  - Added Justification: {updated_context['justification']}")
    
    # 4. Simulate resubmission (in production, this would use WorkflowExecutionService)
    print("\n4️⃣  CREATING RESUBMISSION")
    print("-" * 60)
    
    # Mock resubmission data
    resubmission_data = {
        "new_workflow_run_id": str(uuid4()),
        "original_run_id": initial_run.id,
        "revision_number": 1,
        "revision_comment": revision_comment,
        "status": "pending",
        "created_at": datetime.now(timezone.utc),
        "context": updated_context,
        "metadata": {
            "is_resubmission": True,
            "original_run_id": initial_run.id,
            "resubmitted_by": "usr-456",
            "resubmission_reason": revision_comment
        }
    }
    
    print(f"New Workflow Run ID: {resubmission_data['new_workflow_run_id']}")
    print(f"Linked to Original: {resubmission_data['original_run_id']}")
    print(f"Revision Number: {resubmission_data['revision_number']}")
    
    # 5. Execute resubmitted workflow
    print("\n5️⃣  EXECUTING RESUBMITTED WORKFLOW")
    print("-" * 60)
    
    # Add resubmission metadata to context
    resubmission_context = updated_context.copy()
    resubmission_context["_workflow_metadata"] = {
        "workflow_run_id": resubmission_data["new_workflow_run_id"],
        "is_resubmission": True,
        "original_run_id": initial_run.id,
        "revision_comment": revision_comment,
        "revision_number": 1
    }
    
    resubmitted_run, resubmitted_context = await execute_workflow(workflow_def, resubmission_context)
    
    print(f"Resubmitted Run ID: {resubmitted_run.id}")
    print(f"Status: {resubmitted_run.status}")
    print(f"Duration: {resubmitted_run.total_duration_ms}ms")
    
    # Show step results
    print("\nStep Results:")
    for step in resubmitted_run.steps:
        status_icon = "✅" if step.status == "success" else "❌"
        print(f"  {status_icon} {step.name}: {step.status}")
        if step.outputs:
            print(f"     Output: {json.dumps(step.outputs, indent=8)[:100]}...")
    
    # 6. Show revision history
    print("\n6️⃣  REVISION HISTORY")
    print("-" * 60)
    
    revision_history = {
        "original_run": {
            "id": initial_run.id,
            "status": initial_run.status,
            "created_at": initial_run.started_at.isoformat() if initial_run.started_at else None,
            "amount": initial_context["amount"],
            "has_resubmissions": True
        },
        "resubmissions": [
            {
                "id": resubmitted_run.id,
                "revision_number": 1,
                "status": resubmitted_run.status,
                "created_at": resubmitted_run.started_at.isoformat() if resubmitted_run.started_at else None,
                "revision_comment": revision_comment,
                "amount": updated_context["amount"],
                "changes": {
                    "amount": f"${initial_context['amount']:,} → ${updated_context['amount']:,}",
                    "justification": "Added"
                }
            }
        ]
    }
    
    print("Workflow Run History:")
    print(f"  Original Run:")
    print(f"    - ID: {revision_history['original_run']['id']}")
    print(f"    - Status: {revision_history['original_run']['status']}")
    print(f"    - Amount: ${revision_history['original_run']['amount']:,}")
    
    print(f"\n  Resubmissions ({len(revision_history['resubmissions'])}):")
    for resub in revision_history["resubmissions"]:
        print(f"    Revision #{resub['revision_number']}:")
        print(f"      - ID: {resub['id']}")
        print(f"      - Status: {resub['status']}")
        print(f"      - Comment: {resub['revision_comment']}")
        print(f"      - Changes:")
        for field, change in resub['changes'].items():
            print(f"        • {field}: {change}")
    
    # 7. Demonstrate Temporal integration (mock)
    print("\n7️⃣  TEMPORAL WORKFLOW INTEGRATION")
    print("-" * 60)
    
    print("In production, the resubmission would:")
    print("  1. Create WorkflowRun in database with link to original")
    print("  2. Launch new Temporal workflow with ID: workflow-run-{new_id}")
    print("  3. Pass resubmission metadata in context")
    print("  4. Track execution with full persistence")
    print("  5. Update original run status to 'RESUBMITTED'")
    
    temporal_workflow_id = f"workflow-run-{resubmission_data['new_workflow_run_id']}"
    print(f"\nTemporal Workflow ID: {temporal_workflow_id}")
    print("Task Queue: agent-workflows")
    
    # 8. API endpoint demonstration
    print("\n8️⃣  API ENDPOINT USAGE")
    print("-" * 60)
    
    print("To resubmit via API:")
    print("```bash")
    print(f"curl -X POST http://localhost:8000/api/v1/workflows/runs/{initial_run.id}/resubmit \\")
    print("  -H 'Authorization: Bearer <token>' \\")
    print("  -H 'Content-Type: application/json' \\")
    print("  -d '{")
    print('    "updated_context": {')
    print('      "amount": 2500000,')
    print('      "justification": "Budget error corrected"')
    print('    },')
    print('    "revision_comment": "Fixed budget amount error"')
    print("  }'")
    print("```")
    
    print("\n" + "=" * 80)
    print("DEMONSTRATION COMPLETE")
    print("=" * 80)
    
    print("\n📊 Summary:")
    print(f"  • Original workflow failed with amount ${initial_context['amount']:,}")
    print(f"  • Resubmitted with corrected amount ${updated_context['amount']:,}")
    print(f"  • Revision tracked with comment and metadata")
    print(f"  • New workflow executed successfully")
    print(f"  • Full audit trail maintained")


async def demonstrate_multiple_resubmissions():
    """
    Demonstrate multiple resubmissions creating a revision chain.
    """
    print("\n" + "=" * 80)
    print("MULTIPLE RESUBMISSIONS DEMONSTRATION")
    print("=" * 80)
    
    original_id = str(uuid4())
    revisions = []
    
    # Simulate 3 resubmissions
    for i in range(1, 4):
        revision = {
            "id": str(uuid4()),
            "revision_number": i,
            "original_run_id": original_id,
            "revision_comment": f"Revision {i}: Updated based on feedback",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "status": "completed" if i < 3 else "running"
        }
        revisions.append(revision)
        
        print(f"\nRevision #{i}:")
        print(f"  ID: {revision['id']}")
        print(f"  Comment: {revision['revision_comment']}")
        print(f"  Status: {revision['status']}")
    
    print(f"\n📈 Revision Chain:")
    print(f"  Original → Rev 1 → Rev 2 → Rev 3 (current)")
    print(f"  Total Revisions: {len(revisions)}")


async def main():
    """Main entry point."""
    # Run demonstrations
    await demonstrate_resubmission()
    await demonstrate_multiple_resubmissions()


if __name__ == "__main__":
    # Run the demonstration
    asyncio.run(main())