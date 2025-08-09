"""
Example of using Workflow entity as the single source of truth.

This demonstrates how to work with workflows using only the entity,
without needing separate model classes.
"""
import asyncio
from uuid import uuid4
from datetime import datetime, timezone

# In production, these would be proper imports
# from core_platform.entities.core.workflow_types import Workflow, WorkflowRun
# from core_platform.services.workflow_service import WorkflowService


def create_sample_workflow():
    """
    Create a sample workflow using the entity structure.
    
    In production, this would use the Workflow entity from SQLAlchemy.
    """
    workflow_data = {
        "id": str(uuid4()),
        "name": "CapEx Approval Workflow",
        "version": "1.0.0",
        "description": "Multi-stage approval workflow for capital expenditure proposals",
        
        # Steps are stored as JSON in the database
        "steps": [
            {
                "id": "validate-proposal",
                "uses": "validation",
                "name": "Validate Proposal",
                "inputs": {
                    "required_fields": ["amount", "justification", "department"],
                    "max_amount": 10000000
                }
            },
            {
                "id": "budget-check", 
                "uses": "validation",
                "name": "Check Budget Availability",
                "inputs": {
                    "check_type": "department_budget"
                }
            },
            {
                "id": "manager-approval",
                "uses": "approval",
                "name": "Manager Approval",
                "inputs": {
                    "approver_role": "department_manager",
                    "timeout_hours": 24
                }
            },
            {
                "id": "finance-approval",
                "uses": "approval", 
                "name": "Finance Team Approval",
                "inputs": {
                    "approver_role": "finance_team",
                    "timeout_hours": 48
                }
            },
            {
                "id": "executive-approval",
                "uses": "approval",
                "name": "Executive Approval",
                "inputs": {
                    "approver_role": "cfo",
                    "timeout_hours": 72,
                    "required_for_amount_above": 1000000
                }
            },
            {
                "id": "notify-stakeholders",
                "uses": "notification",
                "name": "Notify Stakeholders",
                "inputs": {
                    "template": "approval_complete",
                    "recipients": ["submitter", "finance", "manager"]
                }
            }
        ],
        
        # Groups define how steps are executed
        "groups": [
            {
                "id": "validation",
                "name": "Initial Validation",
                "type": "sequential",
                "steps": ["validate-proposal", "budget-check"],
                "stop_on_failure": True
            },
            {
                "id": "parallel-approvals",
                "name": "Department and Finance Approvals",
                "type": "parallel",
                "steps": ["manager-approval", "finance-approval"],
                "stop_on_failure": False
            },
            {
                "id": "executive-review",
                "name": "Executive Review",
                "type": "sequential",
                "steps": ["executive-approval"],
                "stop_on_failure": True
            },
            {
                "id": "completion",
                "name": "Completion",
                "type": "sequential",
                "steps": ["notify-stakeholders"],
                "stop_on_failure": False
            }
        ],
        
        # Flow defines the execution order of groups
        "flow": ["validation", "parallel-approvals", "executive-review", "completion"],
        
        # Metadata
        "created_by": str(uuid4()),
        "tenant_id": str(uuid4()),
        "is_active": True
    }
    
    return workflow_data


def demonstrate_workflow_entity_usage():
    """
    Demonstrate how to use the Workflow entity directly.
    """
    print("=" * 60)
    print("WORKFLOW ENTITY AS SINGLE SOURCE OF TRUTH")
    print("=" * 60)
    
    # Create workflow (in production, this would be saved to database)
    workflow = create_sample_workflow()
    print(f"\n✅ Created Workflow: {workflow['name']}")
    print(f"   Version: {workflow['version']}")
    print(f"   Steps: {len(workflow['steps'])}")
    print(f"   Groups: {len(workflow['groups'])}")
    
    # Simulate entity methods (these would be on the Workflow entity class)
    def get_execution_plan(workflow_data):
        """Simulate Workflow.get_execution_plan() method."""
        plan = []
        for group_id in workflow_data["flow"]:
            group = next((g for g in workflow_data["groups"] if g["id"] == group_id), None)
            if not group:
                continue
                
            # Resolve step IDs to full step definitions
            resolved_steps = []
            for step_id in group.get("steps", []):
                step = next((s for s in workflow_data["steps"] if s["id"] == step_id), None)
                if step:
                    resolved_steps.append(step)
            
            plan.append({
                "id": group["id"],
                "name": group.get("name", group["id"]),
                "type": group.get("type", "sequential"),
                "steps": resolved_steps,
                "stop_on_failure": group.get("stop_on_failure", True)
            })
        
        return plan
    
    # Get execution plan
    print("\n📋 EXECUTION PLAN:")
    print("-" * 40)
    
    execution_plan = get_execution_plan(workflow)
    
    for i, group in enumerate(execution_plan, 1):
        print(f"\n{i}. {group['name']}")
        print(f"   Type: {group['type'].upper()}")
        print(f"   Stop on Failure: {group['stop_on_failure']}")
        print(f"   Steps:")
        
        for step in group['steps']:
            print(f"     • {step['name']} (uses: {step['uses']})")
            if step.get('inputs'):
                for key, value in step['inputs'].items():
                    print(f"       - {key}: {value}")
    
    # Simulate workflow execution tracking
    print("\n" + "=" * 60)
    print("WORKFLOW EXECUTION (using WorkflowRun entity)")
    print("=" * 60)
    
    workflow_run = {
        "id": str(uuid4()),
        "workflow_id": workflow["id"],
        "target_entity_type": "CapExProposal",
        "target_entity_id": str(uuid4()),
        "status": "running",
        "context": {
            "proposal_amount": 2500000,
            "department": "Engineering",
            "submitter": "john.doe@example.com"
        },
        "created_at": datetime.now(timezone.utc).isoformat()
    }
    
    print(f"\n🚀 Started Workflow Run: {workflow_run['id']}")
    print(f"   Target: {workflow_run['target_entity_type']}")
    print(f"   Context: {workflow_run['context']}")
    
    # Benefits of this approach
    print("\n" + "=" * 60)
    print("BENEFITS OF ENTITY-ONLY APPROACH")
    print("=" * 60)
    print("\n✅ Single Source of Truth - Workflow entity owns everything")
    print("✅ No Duplication - One definition, not two")
    print("✅ Database-Backed - Persistence built-in")
    print("✅ Simpler Codebase - Fewer files to maintain")
    print("✅ Clear Ownership - Entity owns data and behavior")
    print("✅ Production Ready - Uses actual database entities")
    
    print("\n" + "=" * 60)
    print("NO SEPARATE MODELS NEEDED!")
    print("=" * 60)


if __name__ == "__main__":
    demonstrate_workflow_entity_usage()