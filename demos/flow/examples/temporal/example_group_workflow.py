"""
Example usage of GroupWorkflow for step group execution.

Demonstrates how to use GroupWorkflow as a clean abstraction
for executing groups of steps in parallel or sequential mode.
"""
import asyncio
from flow.temporal import get_temporal_client
from flow.temporal.workflows import (
    GroupWorkflow,
    SimpleGroupWorkflow,
    GroupInput,
    GroupResult,
    GroupMode,
    GroupStepDefinition,
    StepStatus
)


# Example 1: Sequential Group Execution
async def run_sequential_group():
    """Execute a group of steps sequentially with output accumulation."""
    client = await get_temporal_client()
    
    # Define steps for data processing pipeline
    steps = [
        GroupStepDefinition(
            id="fetch-data",
            name="Fetch Data from API",
            type="task",
            agent_type="http_request",
            inputs={"endpoint": "/api/data"},
            timeout_minutes=5
        ),
        GroupStepDefinition(
            id="validate-data",
            name="Validate Data Format",
            type="validation",
            agent_type="validator",
            inputs={"schema": "data_schema_v2"},
            critical=True  # Must pass validation
        ),
        GroupStepDefinition(
            id="transform-data",
            name="Transform Data",
            type="task",
            agent_type="transformer",
            inputs={"format": "normalized"},
            timeout_minutes=10
        ),
        GroupStepDefinition(
            id="save-data",
            name="Save to Database",
            type="task",
            agent_type="database",
            inputs={"table": "processed_data"},
            retry_attempts=5  # More retries for DB operations
        )
    ]
    
    # Create group input
    group_input = GroupInput(
        group_id="data-pipeline-001",
        group_name="Data Processing Pipeline",
        mode=GroupMode.SEQUENTIAL,
        steps=steps,
        context={
            "batch_id": "batch-2024-001",
            "source": "external_api",
            "timestamp": "2024-01-01T00:00:00Z"
        },
        workflow_run_id="pipeline-run-001",
        accumulate_outputs=True  # Pass outputs between steps
    )
    
    # Execute group
    result = await client.execute_workflow(
        GroupWorkflow.run,
        group_input,
        id="sequential-group-001",
        task_queue="workflow-queue"
    )
    
    print(f"\n=== Sequential Group Results ===")
    print(f"Group: {result.group_name}")
    print(f"Status: {result.status}")
    print(f"Completed: {result.completed_steps}/{result.total_steps}")
    print(f"Duration: {result.duration_seconds:.2f} seconds")
    
    # Show individual step results
    for step_result in result.step_results:
        print(f"\n  Step: {step_result.step_name}")
        print(f"    Status: {step_result.status}")
        if step_result.error:
            print(f"    Error: {step_result.error}")
        elif step_result.outputs:
            print(f"    Outputs: {list(step_result.outputs.keys())}")
    
    return result


# Example 2: Parallel Group Execution
async def run_parallel_group():
    """Execute multiple validation checks in parallel."""
    client = await get_temporal_client()
    
    # Define parallel validation steps
    steps = [
        GroupStepDefinition(
            id="check-budget",
            name="Budget Validation",
            type="validation",
            agent_type="budget_validator",
            inputs={"threshold": 0.9},
            timeout_minutes=2
        ),
        GroupStepDefinition(
            id="check-compliance",
            name="Compliance Check",
            type="validation",
            agent_type="compliance_validator",
            inputs={"standards": ["SOC2", "ISO27001"]},
            timeout_minutes=5
        ),
        GroupStepDefinition(
            id="check-security",
            name="Security Scan",
            type="validation",
            agent_type="security_scanner",
            inputs={"level": "strict"},
            timeout_minutes=10
        ),
        GroupStepDefinition(
            id="check-approvals",
            name="Approval Status Check",
            type="validation",
            agent_type="approval_validator",
            inputs={"required_approvals": ["manager", "finance"]},
            timeout_minutes=1
        )
    ]
    
    # Create group input for parallel execution
    group_input = GroupInput(
        group_id="validation-group-001",
        group_name="Parallel Validation Checks",
        mode=GroupMode.PARALLEL,
        steps=steps,
        context={
            "proposal_id": "PROP-2024-001",
            "amount": 150000,
            "department": "Engineering"
        },
        workflow_run_id="validation-run-001",
        continue_on_failure=True  # Continue even if some checks fail
    )
    
    # Execute group
    result = await client.execute_workflow(
        GroupWorkflow.run,
        group_input,
        id="parallel-group-001",
        task_queue="workflow-queue"
    )
    
    print(f"\n=== Parallel Group Results ===")
    print(f"Group: {result.group_name}")
    print(f"Status: {result.status}")
    print(f"Completed: {result.completed_steps}/{result.total_steps}")
    print(f"Failed: {result.failed_steps}")
    print(f"Duration: {result.duration_seconds:.2f} seconds")
    
    # Show validation results
    print("\nValidation Results:")
    for step_result in result.step_results:
        status_icon = "✓" if step_result.status == StepStatus.COMPLETED else "✗"
        print(f"  {status_icon} {step_result.step_name}: {step_result.status.value}")
    
    return result


# Example 3: Group with Rules
async def run_group_with_rules():
    """Execute a group where some steps have conditional execution rules."""
    client = await get_temporal_client()
    
    steps = [
        GroupStepDefinition(
            id="initial-check",
            name="Initial Assessment",
            type="task",
            agent_type="assessor",
            inputs={"quick_check": True}
        ),
        GroupStepDefinition(
            id="detailed-analysis",
            name="Detailed Analysis",
            type="task",
            agent_type="analyzer",
            rules=[
                {
                    "name": "high-value-rule",
                    "conditions": [
                        {"field": "amount", "operator": "greater_than", "value": 100000}
                    ],
                    "action": "execute",
                    "reason": "High value requires detailed analysis"
                }
            ],
            skip_on_rule_failure=True,  # Skip if rules don't match
            timeout_minutes=30
        ),
        GroupStepDefinition(
            id="quick-approval",
            name="Quick Approval",
            type="approval",
            agent_type="auto_approver",
            rules=[
                {
                    "name": "low-value-rule",
                    "conditions": [
                        {"field": "amount", "operator": "less_than", "value": 10000}
                    ],
                    "action": "execute"
                }
            ],
            skip_on_rule_failure=True
        ),
        GroupStepDefinition(
            id="final-processing",
            name="Final Processing",
            type="task",
            agent_type="processor",
            critical=False  # Non-critical, continue on failure
        )
    ]
    
    # Test with different amounts
    test_cases = [
        {"amount": 5000, "case": "Low Value"},
        {"amount": 150000, "case": "High Value"}
    ]
    
    for test_context in test_cases:
        print(f"\n=== Testing {test_context['case']} (${test_context['amount']}) ===")
        
        group_input = GroupInput(
            group_id=f"rule-group-{test_context['amount']}",
            group_name=f"Conditional Execution - {test_context['case']}",
            mode=GroupMode.SEQUENTIAL,
            steps=steps,
            context=test_context,
            accumulate_outputs=True
        )
        
        result = await client.execute_workflow(
            GroupWorkflow.run,
            group_input,
            id=f"rule-group-{test_context['amount']}",
            task_queue="workflow-queue"
        )
        
        print(f"Executed Steps:")
        for step_result in result.step_results:
            if step_result.status == StepStatus.COMPLETED:
                print(f"  ✓ {step_result.step_name}")
            elif step_result.status == StepStatus.SKIPPED:
                print(f"  ⊘ {step_result.step_name} (skipped: {step_result.skipped_reason})")
            else:
                print(f"  ✗ {step_result.step_name} ({step_result.status.value})")


# Example 4: Simple Group Execution
async def run_simple_group():
    """Use SimpleGroupWorkflow for basic execution without complex features."""
    client = await get_temporal_client()
    
    steps = [
        {"id": "step1", "name": "First Step", "type": "task"},
        {"id": "step2", "name": "Second Step", "type": "task"},
        {"id": "step3", "name": "Third Step", "type": "task"}
    ]
    
    context = {"simple": True, "data": "test"}
    
    # Execute in parallel
    print("\n=== Simple Parallel Execution ===")
    results = await client.execute_workflow(
        SimpleGroupWorkflow.run,
        args=[steps, context, "parallel"],
        id="simple-parallel-001",
        task_queue="workflow-queue"
    )
    
    for result in results:
        print(f"  {result.step_name}: {result.status.value}")
    
    # Execute sequentially
    print("\n=== Simple Sequential Execution ===")
    results = await client.execute_workflow(
        SimpleGroupWorkflow.run,
        args=[steps, context, "sequential"],
        id="simple-sequential-001",
        task_queue="workflow-queue"
    )
    
    for result in results:
        print(f"  {result.step_name}: {result.status.value}")


# Example 5: Nested Groups (using ConductorWorkflow)
async def demonstrate_nested_groups():
    """
    Demonstrate how GroupWorkflow can be used within ConductorWorkflow
    for complex nested execution patterns.
    """
    from flow.temporal.workflows import ConductorWorkflow, ConductorInput
    
    client = await get_temporal_client()
    
    # Define workflow with multiple groups
    workflow_definition = {
        "id": "nested-workflow",
        "name": "Workflow with Nested Groups",
        "version": "1.0",
        "groups": [
            {
                "id": "validation-group",
                "name": "Parallel Validations",
                "mode": "parallel",
                "steps": [
                    {"id": "val1", "name": "Validation 1", "type": "validation"},
                    {"id": "val2", "name": "Validation 2", "type": "validation"},
                    {"id": "val3", "name": "Validation 3", "type": "validation"}
                ]
            },
            {
                "id": "processing-group",
                "name": "Sequential Processing",
                "mode": "sequential",
                "steps": [
                    {"id": "proc1", "name": "Process Step 1", "type": "task"},
                    {"id": "proc2", "name": "Process Step 2", "type": "task"},
                    {"id": "proc3", "name": "Process Step 3", "type": "task"}
                ]
            },
            {
                "id": "finalization-group",
                "name": "Parallel Finalization",
                "mode": "parallel",
                "continue_on_failure": True,
                "steps": [
                    {"id": "notify", "name": "Send Notifications", "type": "notification"},
                    {"id": "report", "name": "Generate Report", "type": "task"},
                    {"id": "cleanup", "name": "Cleanup", "type": "task"}
                ]
            }
        ]
    }
    
    conductor_input = ConductorInput(
        workflow_definition=workflow_definition,
        context={"nested": True, "test_id": "nested-001"},
        workflow_run_id="nested-run-001"
    )
    
    print("\n=== Nested Group Execution ===")
    result = await client.execute_workflow(
        ConductorWorkflow.run,
        conductor_input,
        id="nested-workflow-001",
        task_queue="workflow-queue"
    )
    
    print(f"Overall Status: {result.status}")
    print(f"Completed Groups: {result.completed_groups}/{result.total_groups}")
    print(f"Total Steps: {result.completed_steps}/{result.total_steps}")
    print(f"Duration: {result.duration_seconds:.2f} seconds")


if __name__ == "__main__":
    # Run examples
    asyncio.run(run_sequential_group())
    # asyncio.run(run_parallel_group())
    # asyncio.run(run_group_with_rules())
    # asyncio.run(run_simple_group())
    # asyncio.run(demonstrate_nested_groups())