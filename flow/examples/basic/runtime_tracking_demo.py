"""
Demonstration of the WorkflowRun and StepRun tracking system.

This example shows:
1. Full runtime tracking with WorkflowRun and StepRun
2. Status tracking for each step
3. Timing information capture
4. Error handling and tracking
5. Final summary output
"""
import asyncio
import json
from datetime import datetime
from typing import Dict, Any

# Add parent directory to path for imports
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent.parent.parent))

from flow.framework.executor import execute_workflow, create_workflow
from flow.framework.step_agents import agent_registry, BaseStepAgent, Step
from flow.framework.runtime import WorkflowRun, StepRun


# Create a mock agent that can simulate failures
class SimulatedAgent(BaseStepAgent):
    """Agent that can simulate success, failure, or delays."""
    
    def __init__(self, name: str = "SimulatedAgent"):
        super().__init__(name)
        self.execution_count = 0
    
    async def execute(self, step: Step, context: Dict[str, Any]) -> Dict[str, Any]:
        """Execute with configurable behavior."""
        self.execution_count += 1
        
        # Get configuration from step inputs
        delay_ms = step.inputs.get("delay_ms", 100)
        should_fail = step.inputs.get("should_fail", False)
        failure_rate = step.inputs.get("failure_rate", 0.0)
        
        # Simulate processing delay
        await asyncio.sleep(delay_ms / 1000)
        
        # Check if should fail
        if should_fail:
            raise Exception(f"Simulated failure in step {step.id}")
        
        # Random failure based on rate
        import random
        if random.random() < failure_rate:
            raise Exception(f"Random failure in step {step.id}")
        
        # Return successful output
        return {
            "result": f"Success from {step.id}",
            "execution_count": self.execution_count,
            "processed_at": datetime.now().isoformat(),
            "input_count": len(step.inputs)
        }


def create_test_workflow() -> Dict[str, Any]:
    """Create a test workflow with various scenarios."""
    return {
        "name": "Runtime Tracking Test Workflow",
        "steps": [
            # Initial validation steps (sequential)
            {
                "id": "validate-input",
                "uses": "simulated",
                "name": "Validate Input Data",
                "inputs": {
                    "delay_ms": 50,
                    "should_fail": False
                }
            },
            {
                "id": "check-permissions",
                "uses": "simulated",
                "name": "Check User Permissions",
                "inputs": {
                    "delay_ms": 30,
                    "should_fail": False
                }
            },
            
            # Parallel processing steps
            {
                "id": "process-data-1",
                "uses": "simulated",
                "name": "Process Data Stream 1",
                "inputs": {
                    "delay_ms": 200,
                    "should_fail": False
                }
            },
            {
                "id": "process-data-2",
                "uses": "simulated",
                "name": "Process Data Stream 2",
                "inputs": {
                    "delay_ms": 150,
                    "should_fail": False
                }
            },
            {
                "id": "process-data-3",
                "uses": "simulated",
                "name": "Process Data Stream 3",
                "inputs": {
                    "delay_ms": 180,
                    "failure_rate": 0.3  # 30% chance of failure
                }
            },
            
            # Approval steps
            {
                "id": "manager-approval",
                "uses": "approval",
                "name": "Manager Approval",
                "inputs": {
                    "approver": "manager@company.com",
                    "timeout_hours": 24,
                    "auto_approve": True
                }
            },
            {
                "id": "finance-approval",
                "uses": "approval",
                "name": "Finance Approval",
                "inputs": {
                    "approver": "finance@company.com",
                    "timeout_hours": 48,
                    "auto_approve": False  # May fail
                }
            },
            
            # Final steps
            {
                "id": "generate-report",
                "uses": "simulated",
                "name": "Generate Final Report",
                "inputs": {
                    "delay_ms": 100,
                    "should_fail": False
                }
            },
            {
                "id": "send-notification",
                "uses": "notification",
                "name": "Send Completion Notification",
                "inputs": {
                    "recipients": ["user@company.com", "manager@company.com"],
                    "template": "workflow_complete",
                    "channel": "email"
                }
            }
        ],
        
        "groups": [
            {
                "id": "validation",
                "name": "Input Validation",
                "type": "sequential",
                "steps": ["validate-input", "check-permissions"],
                "stop_on_failure": True
            },
            {
                "id": "parallel-processing",
                "name": "Parallel Data Processing",
                "type": "parallel",
                "steps": ["process-data-1", "process-data-2", "process-data-3"],
                "stop_on_failure": False  # Continue even if one fails
            },
            {
                "id": "approvals",
                "name": "Approval Chain",
                "type": "parallel",
                "steps": ["manager-approval", "finance-approval"],
                "stop_on_failure": False
            },
            {
                "id": "completion",
                "name": "Workflow Completion",
                "type": "sequential",
                "steps": ["generate-report", "send-notification"],
                "stop_on_failure": True
            }
        ],
        
        "flow": [
            "validation",
            "parallel-processing",
            "approvals",
            "completion"
        ]
    }


async def main():
    """Main demonstration function."""
    print("\n" + "=" * 80)
    print("WORKFLOW RUNTIME TRACKING DEMONSTRATION")
    print("=" * 80)
    
    # Register the simulated agent
    print("\n📌 Registering agents...")
    agent_registry.register("simulated", SimulatedAgent())
    print(f"   Registered agents: {agent_registry.list_agents()}")
    
    # Create workflow
    print("\n🔧 Creating test workflow...")
    workflow_dict = create_test_workflow()
    workflow = create_workflow(workflow_dict)
    
    print(f"   Workflow: {workflow.name}")
    print(f"   Total steps: {len(workflow.steps)}")
    print(f"   Groups: {len(workflow.groups)}")
    print(f"   Execution flow: {' → '.join(workflow.flow)}")
    
    # Prepare initial context
    print("\n🚀 Starting workflow execution with runtime tracking...")
    print("-" * 40)
    
    initial_context = {
        "user_id": "user-123",
        "request_id": "req-456",
        "amount": 250000,
        "department": "Engineering",
        "timestamp": datetime.now().isoformat()
    }
    
    # Execute workflow with runtime tracking
    start_time = datetime.now()
    workflow_run, final_context = await execute_workflow(workflow, initial_context)
    end_time = datetime.now()
    
    # Print the WorkflowRun summary
    print("\n" + "=" * 80)
    workflow_run.print_summary()
    
    # Print detailed step information
    print("\n📊 DETAILED STEP INFORMATION")
    print("-" * 80)
    
    for step_run in workflow_run.steps:
        print(f"\nStep: {step_run.step_id}")
        print(f"  Name: {step_run.name}")
        print(f"  Status: {step_run.status}")
        print(f"  Duration: {step_run.duration_ms:.2f}ms" if step_run.duration_ms else "  Duration: N/A")
        
        if step_run.outputs:
            print(f"  Outputs: {len(step_run.outputs)} fields")
            for key in list(step_run.outputs.keys())[:3]:  # Show first 3 output keys
                print(f"    - {key}")
        
        if step_run.error:
            print(f"  ❌ Error: {step_run.error}")
    
    # Print execution statistics
    print("\n📈 EXECUTION STATISTICS")
    print("-" * 80)
    
    summary = workflow_run.get_summary()
    success_rate = (summary["successful_steps"] / summary["total_steps"] * 100) if summary["total_steps"] > 0 else 0
    
    print(f"Total execution time: {(end_time - start_time).total_seconds() * 1000:.2f}ms")
    print(f"Workflow duration: {workflow_run.total_duration_ms:.2f}ms" if workflow_run.total_duration_ms else "Workflow duration: N/A")
    print(f"Success rate: {success_rate:.1f}%")
    print(f"Steps executed: {summary['total_steps']}")
    print(f"  ✅ Successful: {summary['successful_steps']}")
    print(f"  ❌ Failed: {summary['failed_steps']}")
    print(f"  ⏭️  Skipped: {summary['skipped_steps']}")
    
    # Export to JSON
    print("\n💾 WORKFLOW RUN JSON EXPORT")
    print("-" * 80)
    
    workflow_run_json = json.dumps(workflow_run.to_dict(), indent=2)
    print(f"JSON size: {len(workflow_run_json)} bytes")
    print("Sample JSON structure:")
    
    # Print simplified JSON structure
    simplified = {
        "id": workflow_run.id,
        "workflow_name": workflow_run.workflow_name,
        "status": workflow_run.status,
        "total_duration_ms": workflow_run.total_duration_ms,
        "step_count": len(workflow_run.steps),
        "has_errors": workflow_run.has_errors()
    }
    print(json.dumps(simplified, indent=2))
    
    print("\n" + "=" * 80)
    print("RUNTIME TRACKING DEMONSTRATION COMPLETE!")
    print("=" * 80)
    
    return workflow_run


if __name__ == "__main__":
    # Run the async main function
    workflow_run = asyncio.run(main())
    
    # The workflow_run object is now available for further processing
    # In a real system, this would be saved to a database
    print(f"\n✅ WorkflowRun object available with ID: {workflow_run.id}")
    print("   This can be saved to database for audit, resubmission, and status display.")