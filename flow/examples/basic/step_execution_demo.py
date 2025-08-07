"""
Demonstration of the MVP Step Execution Engine.

This example shows:
1. Creating a workflow with sequential and parallel steps
2. Using different types of step agents
3. Executing the workflow and collecting results
"""
import asyncio
import json
from datetime import datetime
from typing import Dict, Any

# Add parent directory to path for imports
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))

from flow.framework.executor import execute_workflow, create_workflow
from flow.framework.step_agents import agent_registry


def create_capex_approval_workflow():
    """Create a sample CapEx approval workflow."""
    return {
        "name": "CapEx Approval Workflow",
        "steps": [
            # Validation steps
            {
                "id": "extract-data",
                "uses": "llm_extract",
                "name": "Extract Proposal Data",
                "inputs": {
                    "source_field": "proposal_text",
                    "extract_fields": ["amount", "department", "justification", "risk_level"],
                    "model": "gpt-4"
                }
            },
            {
                "id": "validate-data",
                "uses": "validation",
                "name": "Validate Proposal",
                "inputs": {
                    "required_fields": ["amount", "department", "justification"],
                    "rules": {
                        "amount": {"min": 1000, "max": 5000000}
                    }
                }
            },
            
            # Approval steps (will run in parallel)
            {
                "id": "manager-approval",
                "uses": "approval",
                "name": "Manager Approval",
                "inputs": {
                    "approver": "dept_manager@company.com",
                    "timeout_hours": 24,
                    "auto_approve": True
                }
            },
            {
                "id": "finance-approval",
                "uses": "approval",
                "name": "Finance Team Approval",
                "inputs": {
                    "approver": "finance@company.com",
                    "timeout_hours": 48,
                    "auto_approve": True
                }
            },
            {
                "id": "compliance-check",
                "uses": "validation",
                "name": "Compliance Check",
                "inputs": {
                    "required_fields": ["risk_level"],
                    "rules": {}
                }
            },
            
            # Decision step
            {
                "id": "routing-decision",
                "uses": "decision",
                "name": "Route to Executive",
                "inputs": {
                    "conditions": {
                        "high_value": {
                            "field": "amount",
                            "operator": "gt",
                            "value": 1000000,
                            "route": "executive_required"
                        }
                    },
                    "default_route": "standard_process"
                }
            },
            
            # Executive approval (conditional)
            {
                "id": "executive-approval",
                "uses": "approval",
                "name": "Executive Approval",
                "inputs": {
                    "approver": "cfo@company.com",
                    "timeout_hours": 72,
                    "auto_approve": False  # 75% chance of approval
                }
            },
            
            # Completion steps
            {
                "id": "transform-data",
                "uses": "transform",
                "name": "Format for System",
                "inputs": {
                    "type": "json",
                    "source_fields": ["amount", "department"],
                    "target_format": {}
                }
            },
            {
                "id": "send-notifications",
                "uses": "notification",
                "name": "Notify Stakeholders",
                "inputs": {
                    "template": "approval_complete",
                    "recipients": ["submitter@company.com", "finance@company.com"],
                    "channel": "email"
                }
            }
        ],
        
        "groups": [
            {
                "id": "extraction",
                "name": "Data Extraction",
                "type": "sequential",
                "steps": ["extract-data"],
                "stop_on_failure": True
            },
            {
                "id": "validation",
                "name": "Initial Validation",
                "type": "sequential",
                "steps": ["validate-data"],
                "stop_on_failure": True
            },
            {
                "id": "parallel-approvals",
                "name": "Parallel Approvals",
                "type": "parallel",
                "steps": ["manager-approval", "finance-approval", "compliance-check"],
                "stop_on_failure": False
            },
            {
                "id": "routing",
                "name": "Routing Decision",
                "type": "sequential",
                "steps": ["routing-decision"],
                "stop_on_failure": False
            },
            {
                "id": "executive",
                "name": "Executive Review",
                "type": "sequential",
                "steps": ["executive-approval"],
                "stop_on_failure": False
            },
            {
                "id": "completion",
                "name": "Completion",
                "type": "sequential",
                "steps": ["transform-data", "send-notifications"],
                "stop_on_failure": False
            }
        ],
        
        "flow": [
            "extraction",
            "validation", 
            "parallel-approvals",
            "routing",
            # "executive",  # Conditional - based on routing decision
            "completion"
        ]
    }


def print_results(context: Dict):
    """Pretty print the execution results."""
    execution = context["_execution"]
    
    print("\n" + "=" * 80)
    print("WORKFLOW EXECUTION RESULTS")
    print("=" * 80)
    
    print(f"\n📋 Workflow: {execution['workflow_name']}")
    print(f"   Status: {execution['status'].upper()}")
    print(f"   Duration: {execution.get('total_duration_ms', 0):.2f}ms")
    print(f"   Started: {execution['started_at']}")
    print(f"   Completed: {execution['completed_at']}")
    
    # Step results summary
    print(f"\n📊 Step Results:")
    print("-" * 40)
    
    success_count = 0
    error_count = 0
    
    for result in execution["step_results"]:
        status_icon = "✅" if result["status"] == "success" else "❌"
        print(f"{status_icon} {result['step_id']:<25} {result['status']:<10} {result['duration_ms']:.2f}ms")
        
        if result["status"] == "success":
            success_count += 1
        else:
            error_count += 1
    
    print(f"\nSummary: {success_count} succeeded, {error_count} failed")
    
    # Show step outputs
    print(f"\n📦 Step Outputs:")
    print("-" * 40)
    
    for step_id, output in execution["step_outputs"].items():
        print(f"\n{step_id}:")
        # Pretty print the output
        for key, value in output.items():
            if isinstance(value, dict):
                print(f"  {key}:")
                for k, v in value.items():
                    print(f"    {k}: {v}")
            elif isinstance(value, list):
                print(f"  {key}: [{len(value)} items]")
            else:
                print(f"  {key}: {value}")
    
    # Show errors if any
    if execution["errors"]:
        print(f"\n⚠️  Errors:")
        print("-" * 40)
        for error in execution["errors"]:
            print(f"  Step: {error.get('step_id', 'unknown')}")
            print(f"  Error: {error['error']}")
            print(f"  Time: {error['timestamp']}")
    
    print("\n" + "=" * 80)


async def main():
    """Main demonstration function."""
    print("\n" + "=" * 80)
    print("MVP STEP EXECUTION ENGINE DEMONSTRATION")
    print("=" * 80)
    
    # Show registered agents
    print("\n📌 Registered Step Agents:")
    for agent_type in agent_registry.list_agents():
        print(f"   - {agent_type}")
    
    # Create workflow
    print("\n🔧 Creating CapEx Approval Workflow...")
    workflow_dict = create_capex_approval_workflow()
    workflow = create_workflow(workflow_dict)
    
    print(f"   Workflow: {workflow.name}")
    print(f"   Steps: {len(workflow.steps)}")
    print(f"   Groups: {len(workflow.groups)}")
    print(f"   Flow: {' → '.join(workflow.flow)}")
    
    # Show execution plan
    print("\n📋 Execution Plan:")
    print("-" * 40)
    
    plan = workflow.get_execution_plan()
    for i, group in enumerate(plan, 1):
        execution_type = "🔄 PARALLEL" if group.is_parallel else "➡️  SEQUENTIAL"
        print(f"\n{i}. {group.name} ({execution_type})")
        for step in group.steps:
            print(f"     • {step.name} (uses: {step.uses})")
    
    # Prepare initial context
    print("\n🚀 Starting Workflow Execution...")
    print("-" * 40)
    
    initial_context = {
        "proposal_text": "We need to purchase new servers for our data center. "
                        "The estimated cost is $250,000. This is critical for Q4 expansion.",
        "amount": 250000,
        "department": "IT Infrastructure",
        "justification": "Data center expansion for Q4",
        "submitter": "john.doe@company.com"
    }
    
    # Execute workflow
    start_time = datetime.now()
    final_context = await execute_workflow(workflow, initial_context)
    end_time = datetime.now()
    
    # Print results
    print_results(final_context)
    
    # Show parallel vs sequential timing
    print("\n⏱️  Execution Timing Analysis:")
    print("-" * 40)
    
    # Group timings
    group_timings = {}
    for result in final_context["_execution"]["step_results"]:
        # This is simplified - in real implementation we'd track by group
        step_id = result["step_id"]
        duration = result["duration_ms"]
        
        # Map to groups (simplified)
        if step_id in ["manager-approval", "finance-approval", "compliance-check"]:
            group = "parallel-approvals"
            if group not in group_timings:
                group_timings[group] = []
            group_timings[group].append(duration)
    
    if "parallel-approvals" in group_timings:
        parallel_times = group_timings["parallel-approvals"]
        print(f"\nParallel Group Execution:")
        print(f"  Individual step times: {[f'{t:.2f}ms' for t in parallel_times]}")
        print(f"  Sequential would take: {sum(parallel_times):.2f}ms")
        print(f"  Parallel actually took: ~{max(parallel_times):.2f}ms")
        print(f"  Time saved: {sum(parallel_times) - max(parallel_times):.2f}ms")
    
    print(f"\nTotal execution time: {(end_time - start_time).total_seconds() * 1000:.2f}ms")
    
    print("\n" + "=" * 80)
    print("DEMONSTRATION COMPLETE!")
    print("=" * 80)


if __name__ == "__main__":
    # Run the async main function
    asyncio.run(main())