"""
Example usage of the enhanced StepWorkflow.

Demonstrates production-safe step execution with:
- Agent registry integration
- Rule evaluation
- Error handling and retries
- Status tracking
"""
import asyncio
from flow.temporal import get_temporal_client
from flow.temporal.workflows import (
    StepWorkflow,
    SimpleStepWorkflow,
    StepInput,
    StepResult,
    StepStatus
)


# Example 1: Simple step execution
async def run_simple_step():
    """Run a simple step without rule evaluation."""
    client = await get_temporal_client()
    
    # Simple step configuration
    step = {
        "id": "validate-data",
        "name": "Validate Input Data",
        "type": "validation",
        "uses": "validation",
        "inputs": {
            "schema": "proposal_schema",
            "strict_mode": True
        }
    }
    
    context = {
        "proposal_id": "PROP-001",
        "amount": 50000,
        "department": "IT"
    }
    
    # Execute using SimpleStepWorkflow
    result = await client.execute_workflow(
        SimpleStepWorkflow.run,
        args=[step, context, "workflow-001"],
        id="simple-step-001",
        task_queue="workflow-queue"
    )
    
    print(f"Step Status: {result.status}")
    print(f"Outputs: {result.outputs}")
    if result.error:
        print(f"Error: {result.error}")
    
    return result


# Example 2: Step with rule evaluation
async def run_step_with_rules():
    """Run a step that uses rule evaluation for conditional execution."""
    client = await get_temporal_client()
    
    # Step with rules for conditional execution
    step_input = StepInput(
        step_id="approval-001",
        step_name="Manager Approval",
        step_type="approval",
        agent_type="approval",
        inputs={
            "approver_role": "manager",
            "timeout_hours": 24
        },
        context={
            "amount": 150000,
            "department": "Finance",
            "priority": "high",
            "requester": "john.doe@example.com"
        },
        rules=[
            {
                "name": "high-value-rule",
                "conditions": [
                    {
                        "field": "amount",
                        "operator": "greater_than",
                        "value": 100000
                    }
                ],
                "action": "execute",
                "reason": "High value requires manager approval"
            },
            {
                "name": "department-rule",
                "conditions": [
                    {
                        "field": "department",
                        "operator": "equals",
                        "value": "IT"
                    }
                ],
                "action": "skip",
                "reason": "IT department has automated approval"
            }
        ],
        timeout_minutes=30,
        retry_attempts=3,
        skip_on_rule_failure=True,
        workflow_run_id="workflow-002"
    )
    
    # Execute with rule evaluation
    result = await client.execute_workflow(
        StepWorkflow.run,
        step_input,
        id="rule-step-001",
        task_queue="workflow-queue"
    )
    
    print(f"Step '{result.step_name}' Status: {result.status}")
    print(f"Duration: {result.duration_seconds:.2f} seconds")
    
    if result.status == StepStatus.SKIPPED:
        print(f"Skipped Reason: {result.skipped_reason}")
    elif result.status == StepStatus.COMPLETED:
        print(f"Outputs: {result.outputs}")
    elif result.status == StepStatus.FAILED:
        print(f"Error: {result.error}")
        print(f"Error Type: {result.error_type}")
        print(f"Retries: {result.retry_count}")
    
    return result


# Example 3: Step with retry configuration
async def run_step_with_retries():
    """Run a step with custom retry configuration."""
    client = await get_temporal_client()
    
    step_input = StepInput(
        step_id="external-api-001",
        step_name="Call External API",
        step_type="task",
        agent_type="http_request",
        inputs={
            "url": "https://api.example.com/data",
            "method": "POST",
            "headers": {"Content-Type": "application/json"},
            "body": {"request_id": "123"}
        },
        context={
            "workflow_id": "workflow-003",
            "user": "admin"
        },
        timeout_minutes=5,
        retry_attempts=5,  # More retries for external calls
        retry_backoff_seconds=5,  # Longer initial backoff
        critical=False  # Non-critical, workflow continues on failure
    )
    
    result = await client.execute_workflow(
        StepWorkflow.run,
        step_input,
        id="retry-step-001",
        task_queue="workflow-queue"
    )
    
    print(f"External API Call Status: {result.status}")
    print(f"Retry Count: {result.retry_count}")
    
    if result.status == StepStatus.TIMEOUT:
        print("Step timed out after configured duration")
    
    return result


# Example 4: Batch execution with different configurations
async def run_batch_steps():
    """Run multiple steps with different configurations."""
    client = await get_temporal_client()
    
    steps = [
        StepInput(
            step_id="step-1",
            step_name="Quick Validation",
            step_type="validation",
            timeout_minutes=1,
            retry_attempts=1
        ),
        StepInput(
            step_id="step-2",
            step_name="Long Running Process",
            step_type="processing",
            timeout_minutes=60,
            retry_attempts=3,
            critical=True
        ),
        StepInput(
            step_id="step-3",
            step_name="Optional Notification",
            step_type="notification",
            timeout_minutes=5,
            critical=False,
            skip_on_rule_failure=True
        )
    ]
    
    results = []
    for step_input in steps:
        # Add common context
        step_input.context = {
            "batch_id": "batch-001",
            "timestamp": "2024-01-01T00:00:00Z"
        }
        step_input.workflow_run_id = "batch-workflow-001"
        
        # Execute step
        handle = await client.start_workflow(
            StepWorkflow.run,
            step_input,
            id=f"batch-{step_input.step_id}",
            task_queue="workflow-queue"
        )
        
        results.append(handle)
    
    # Wait for all steps to complete
    print("\n=== Batch Execution Results ===")
    for i, handle in enumerate(results):
        result = await handle.result()
        print(f"\nStep {i+1} - {result.step_name}:")
        print(f"  Status: {result.status}")
        print(f"  Duration: {result.duration_seconds:.2f}s")
        if result.error:
            print(f"  Error: {result.error}")
    
    return results


# Example 5: Error handling demonstration
async def demonstrate_error_handling():
    """Demonstrate different error scenarios and handling."""
    client = await get_temporal_client()
    
    # Scenario 1: Validation error (non-retryable)
    validation_step = StepInput(
        step_id="validation-error",
        step_name="Schema Validation",
        step_type="validation",
        agent_type="strict_validator",
        inputs={"invalid": "data"},
        retry_attempts=3  # Won't retry on validation errors
    )
    
    # Scenario 2: Temporary error (retryable)
    temporary_step = StepInput(
        step_id="temp-error",
        step_name="Database Connection",
        step_type="database",
        agent_type="db_query",
        retry_attempts=5,
        retry_backoff_seconds=10
    )
    
    # Scenario 3: Timeout error
    timeout_step = StepInput(
        step_id="timeout-error",
        step_name="Long Process",
        step_type="processing",
        timeout_minutes=1,  # Very short timeout
        inputs={"duration_seconds": 120}  # Process takes 2 minutes
    )
    
    scenarios = [
        ("Validation Error", validation_step),
        ("Temporary Error", temporary_step),
        ("Timeout Error", timeout_step)
    ]
    
    print("\n=== Error Handling Demonstration ===")
    for scenario_name, step_input in scenarios:
        print(f"\n{scenario_name}:")
        
        try:
            result = await client.execute_workflow(
                StepWorkflow.run,
                step_input,
                id=f"error-demo-{step_input.step_id}",
                task_queue="workflow-queue"
            )
            
            print(f"  Status: {result.status}")
            if result.error:
                print(f"  Error: {result.error}")
                print(f"  Error Type: {result.error_type}")
                print(f"  Retries: {result.retry_count}")
            
        except Exception as e:
            print(f"  Workflow failed: {str(e)}")


if __name__ == "__main__":
    # Run examples
    asyncio.run(run_simple_step())
    # asyncio.run(run_step_with_rules())
    # asyncio.run(run_step_with_retries())
    # asyncio.run(run_batch_steps())
    # asyncio.run(demonstrate_error_handling())