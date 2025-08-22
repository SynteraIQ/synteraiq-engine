"""
Test observability integration with runner
"""

import asyncio
import pytest
from unittest.mock import MagicMock, AsyncMock
from orchestrator.plan import Plan, Step, NodeKind, ExecutionStatus, OnFailure
from orchestrator.runner import PlanRunner, ExecutionContext
from orchestrator.observability import get_metrics_collector


@pytest.mark.asyncio
async def test_plan_metrics_collection():
    """Test that plan metrics are collected during execution"""
    # Create a simple plan
    plan = Plan(
        name="Test Plan",
        steps=[
            Step(id="1", name="Step 1", kind=NodeKind.AGENT, params={"test": "data"}),
            Step(id="2", name="Step 2", kind=NodeKind.TOOL, dependencies=["1"]),
        ]
    )
    
    # Create mock executor
    mock_executor = AsyncMock()
    mock_executor.execute = AsyncMock(return_value={"result": "success"})
    
    # Create runner with mock executor
    runner = PlanRunner()
    runner.executor.executor_registry = {
        NodeKind.AGENT: mock_executor,
        NodeKind.TOOL: mock_executor
    }
    runner.executor._execute_node = AsyncMock(return_value={"result": "success"})
    
    # Run the plan
    context = await runner.run(plan)
    
    # Get metrics collector
    mc = get_metrics_collector()
    
    # Check plan metrics
    summary = mc.get_summary()
    assert summary["total_plans"] > 0
    
    # Check that we have plan runs
    assert len(mc._plan_runs) > 0
    
    # Get the latest run
    latest_run = list(mc._plan_runs.values())[-1]
    assert latest_run.plan_id == plan.id
    assert latest_run.plan_name == plan.name
    assert latest_run.status in ["completed", "failed"]
    
    # Check step metrics
    assert len(latest_run.step_metrics) == 2  # We should have metrics for both steps
    
    # Verify step metrics details
    step1_metrics = next((m for m in latest_run.step_metrics if m.step_id == "1"), None)
    assert step1_metrics is not None
    assert step1_metrics.step_name == "Step 1"
    assert step1_metrics.executor_type == "agent"
    assert step1_metrics.status in ["success", "failed"]
    assert step1_metrics.duration_ms > 0
    assert step1_metrics.input_size > 0  # Should capture params size


@pytest.mark.asyncio
async def test_step_skip_metrics():
    """Test that skipped steps generate proper metrics"""
    # Create plan with conditional step
    plan = Plan(
        name="Conditional Plan",
        steps=[
            Step(
                id="1", 
                name="Conditional Step", 
                kind=NodeKind.AGENT,
                condition="false"  # This will cause skip
            ),
        ]
    )
    
    # Create runner
    runner = PlanRunner()
    runner.executor._execute_node = AsyncMock(return_value={"result": "success"})
    
    # Run the plan
    context = await runner.run(plan)
    
    # Check that step was skipped
    assert context.results["1"].status == ExecutionStatus.SKIPPED
    
    # Get metrics
    mc = get_metrics_collector()
    latest_run = list(mc._plan_runs.values())[-1]
    
    # Check skip metrics
    skip_metrics = latest_run.step_metrics[0]
    assert skip_metrics.status == "skipped"
    assert skip_metrics.duration_ms >= 0


@pytest.mark.asyncio
async def test_step_failure_metrics():
    """Test that failed steps generate proper metrics"""
    # Create plan
    plan = Plan(
        name="Failing Plan",
        steps=[
            Step(id="1", name="Failing Step", kind=NodeKind.AGENT),
        ]
    )
    
    # Create runner with failing executor
    runner = PlanRunner()
    runner.executor._execute_node = AsyncMock(side_effect=Exception("Test failure"))
    
    # Run the plan (should not raise, but step should fail)
    context = await runner.run(plan)
    
    # Check that step failed
    assert context.results["1"].status == ExecutionStatus.FAILED
    
    # Get metrics
    mc = get_metrics_collector()
    latest_run = list(mc._plan_runs.values())[-1]
    
    # Check failure metrics
    fail_metrics = latest_run.step_metrics[0]
    assert fail_metrics.status == "failed"
    assert fail_metrics.error == "Test failure"
    assert fail_metrics.duration_ms > 0


@pytest.mark.asyncio
async def test_retry_metrics():
    """Test that retry attempts are tracked in metrics"""
    from orchestrator.plan import RetryPolicy
    
    # Create plan with retry
    plan = Plan(
        name="Retry Plan",
        steps=[
            Step(
                id="1", 
                name="Retry Step", 
                kind=NodeKind.AGENT,
                retry_policy=RetryPolicy(max_attempts=3, initial_delay=0.01)
            ),
        ]
    )
    
    # Create runner that fails twice then succeeds
    attempt_count = 0
    async def failing_executor(step, context):
        nonlocal attempt_count
        attempt_count += 1
        if attempt_count < 3:
            raise Exception(f"Attempt {attempt_count} failed")
        return {"result": "success"}
    
    runner = PlanRunner()
    runner.executor._execute_node = failing_executor
    
    # Run the plan
    context = await runner.run(plan)
    
    # Check that step eventually succeeded
    assert context.results["1"].status == ExecutionStatus.SUCCESS
    assert context.results["1"].attempts == 3
    
    # Get metrics
    mc = get_metrics_collector()
    latest_run = list(mc._plan_runs.values())[-1]
    
    # Check retry metrics
    retry_metrics = latest_run.step_metrics[0]
    assert retry_metrics.status == "success"
    assert retry_metrics.retry_count == 2  # 3 attempts - 1


@pytest.mark.asyncio
async def test_cache_detection():
    """Test that cached results are detected in metrics"""
    # Create plan
    plan = Plan(
        name="Cache Plan",
        steps=[
            Step(id="1", name="Cached Step", kind=NodeKind.AGENT),
        ]
    )
    
    # Create runner that returns cached result
    runner = PlanRunner()
    runner.executor._execute_node = AsyncMock(return_value={
        "result": "data",
        "cached": True  # This should be detected
    })
    
    # Run the plan
    context = await runner.run(plan)
    
    # Get metrics
    mc = get_metrics_collector()
    latest_run = list(mc._plan_runs.values())[-1]
    
    # Check cache hit detection
    cache_metrics = latest_run.step_metrics[0]
    assert cache_metrics.cache_hit == True


@pytest.mark.asyncio
async def test_safe_size_calculation():
    """Test that _safe_size handles various input types"""
    from orchestrator.observability import _safe_size
    
    # Test normal dict
    assert _safe_size({"key": "value"}) > 0
    
    # Test list
    assert _safe_size([1, 2, 3]) > 0
    
    # Test string (JSON serialization adds quotes)
    assert _safe_size("test string") == len('"test string"')  # JSON adds quotes
    
    # Test object that can't be JSON serialized
    class NonSerializable:
        def __str__(self):
            return "custom string"
    
    assert _safe_size(NonSerializable()) == len('"custom string"')  # JSON with default=str adds quotes
    
    # Test object that raises on str()
    class BadObject:
        def __str__(self):
            raise Exception("Can't stringify")
    
    assert _safe_size(BadObject()) == 0  # Should return 0 on total failure


if __name__ == "__main__":
    # Run basic tests
    asyncio.run(test_plan_metrics_collection())
    asyncio.run(test_step_skip_metrics())
    print("✅ Basic observability tests passed!")