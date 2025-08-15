"""
Test file to verify step caching and fail-fast cancellation in PlanRunner
"""

import asyncio
import time
from typing import Dict, Any
import pytest

from orchestrator.runner import PlanRunner, RunnerConfig, ExecutionContext
from orchestrator.plan import (
    Plan, 
    Step, 
    NodeKind, 
    ExecutionResult, 
    ExecutionStatus,
    ExecutionMode,
    RetryPolicy
)


class TestStepCaching:
    """Test step-level caching functionality"""
    
    @pytest.mark.asyncio
    async def test_step_cache_hit(self):
        """Test that cached steps are not re-executed"""
        execution_count = {"step1": 0, "step2": 0}
        
        class CountingExecutor:
            def __init__(self, step_id: str):
                self.step_id = step_id
            
            def execute(self, input_data: Dict[str, Any], context: Any):
                execution_count[self.step_id] += 1
                return {"result": f"executed_{self.step_id}", "count": execution_count[self.step_id]}
        
        # Create plan with dependent steps
        plan = Plan(
            name="Cache Test Plan",
            steps=[
                Step(
                    id="step1",
                    name="First Step",
                    kind=NodeKind.TOOL,
                    params={"action": "test1"}
                ),
                Step(
                    id="step2",
                    name="Second Step",
                    kind=NodeKind.TOOL,
                    params={"action": "test2"},
                    dependencies=["step1"]
                )
            ]
        )
        
        # Create runner with caching enabled
        runner = PlanRunner(
            config=RunnerConfig(enable_caching=True),
            executor_registry={
                NodeKind.TOOL: CountingExecutor("step1")
            }
        )
        
        # Override executor for step2
        runner.step_executor.executor_registry[NodeKind.TOOL] = CountingExecutor("step1")
        
        # First run - should execute both steps
        context1 = await runner.run(plan, initial_context={"run": 1})
        
        assert execution_count["step1"] == 1
        assert context1.results["step1"].status == ExecutionStatus.SUCCESS
        assert context1.results["step1"].output["count"] == 1
        
        # Second run with same plan and inputs - should use cache
        runner.step_executor.executor_registry[NodeKind.TOOL] = CountingExecutor("step1")
        context2 = await runner.run(plan, initial_context={"run": 2})
        
        # Step1 should still have only 1 execution (served from cache)
        assert execution_count["step1"] == 1
        assert context2.results["step1"].status == ExecutionStatus.SUCCESS
        assert context2.results["step1"].metadata.get("cached") == True
        assert context2.results["step1"].output["count"] == 1  # Same cached result
    
    @pytest.mark.asyncio
    async def test_cache_invalidation_on_dependency_change(self):
        """Test that cache is invalidated when dependencies change"""
        execution_count = {"step1": 0, "step2": 0}
        
        class DynamicExecutor:
            def execute(self, input_data: Dict[str, Any], context: ExecutionContext):
                step_id = input_data["__step_id"]
                execution_count[step_id] += 1
                
                if step_id == "step1":
                    # Return different output based on input
                    return {"value": input_data.get("value", 0)}
                else:
                    # Step2 depends on step1's output
                    step1_output = context.get_step_output("step1")
                    return {"derived": step1_output["value"] * 2}
        
        plan = Plan(
            name="Dependency Cache Test",
            steps=[
                Step(
                    id="step1",
                    name="Input Step",
                    kind=NodeKind.TOOL,
                    params={"value": 10}
                ),
                Step(
                    id="step2",
                    name="Dependent Step",
                    kind=NodeKind.TOOL,
                    params={},
                    dependencies=["step1"]
                )
            ]
        )
        
        runner = PlanRunner(
            config=RunnerConfig(enable_caching=True),
            executor_registry={NodeKind.TOOL: DynamicExecutor()}
        )
        
        # First run
        context1 = await runner.run(plan)
        assert execution_count["step1"] == 1
        assert execution_count["step2"] == 1
        assert context1.results["step2"].output["derived"] == 20
        
        # Second run with same inputs - should use cache
        context2 = await runner.run(plan)
        assert execution_count["step1"] == 1  # Cached
        assert execution_count["step2"] == 1  # Cached
        assert context2.results["step2"].metadata.get("cached") == True
        
        # Modify step1's params (this changes its output)
        plan.steps[0].params["value"] = 20
        
        # Third run - step1 should re-execute, step2 should also re-execute due to changed dependency
        context3 = await runner.run(plan)
        assert execution_count["step1"] == 2  # Re-executed
        assert execution_count["step2"] == 2  # Re-executed due to dependency change
        assert context3.results["step2"].output["derived"] == 40
    
    @pytest.mark.asyncio
    async def test_cache_across_different_plans(self):
        """Test that cache works across different plan instances with same signature"""
        execution_count = 0
        
        class SingleExecutor:
            def execute(self, input_data: Dict[str, Any], context: Any):
                nonlocal execution_count
                execution_count += 1
                return {"result": "executed", "count": execution_count}
        
        # Create two identical plans (different instances)
        plan1 = Plan(
            id="plan_1",
            name="Plan One",
            steps=[
                Step(
                    id="common_step",
                    name="Common Step",
                    kind=NodeKind.TOOL,
                    params={"action": "test"}
                )
            ]
        )
        
        plan2 = Plan(
            id="plan_1",  # Same ID
            name="Plan Two",  # Different name (doesn't affect cache key)
            steps=[
                Step(
                    id="common_step",  # Same step ID
                    name="Common Step",
                    kind=NodeKind.TOOL,
                    params={"action": "test"}  # Same params
                )
            ]
        )
        
        runner = PlanRunner(
            config=RunnerConfig(enable_caching=True),
            executor_registry={NodeKind.TOOL: SingleExecutor()}
        )
        
        # Run plan1
        context1 = await runner.run(plan1)
        assert execution_count == 1
        
        # Run plan2 - should use cache from plan1
        context2 = await runner.run(plan2)
        assert execution_count == 1  # Not incremented
        assert context2.results["common_step"].metadata.get("cached") == True


class TestFailFastCancellation:
    """Test fail-fast mode with proper cancellation"""
    
    @pytest.mark.asyncio
    async def test_sequential_fail_fast(self):
        """Test that sequential execution stops on failure with fail_fast"""
        execution_log = []
        
        class LoggingExecutor:
            def execute(self, input_data: Dict[str, Any], context: Any):
                step_id = input_data["__step_id"]
                execution_log.append(step_id)
                
                if step_id == "step2":
                    raise Exception("Step 2 failed")
                
                return {"result": f"success_{step_id}"}
        
        plan = Plan(
            name="Sequential Fail Fast Test",
            execution_mode=ExecutionMode.SEQUENTIAL,
            steps=[
                Step(id="step1", name="Step 1", kind=NodeKind.TOOL, params={}),
                Step(id="step2", name="Step 2", kind=NodeKind.TOOL, params={}, on_failure="fail"),
                Step(id="step3", name="Step 3", kind=NodeKind.TOOL, params={}),
                Step(id="step4", name="Step 4", kind=NodeKind.TOOL, params={}),
            ]
        )
        
        runner = PlanRunner(
            config=RunnerConfig(fail_fast=True),
            executor_registry={NodeKind.TOOL: LoggingExecutor()}
        )
        
        context = await runner.run(plan)
        
        # Check execution log
        assert execution_log == ["step1", "step2"]  # step3 and step4 not executed
        
        # Check results
        assert context.results["step1"].status == ExecutionStatus.SUCCESS
        assert context.results["step2"].status == ExecutionStatus.FAILED
        # step3 and step4 should not be in results (not executed)
        assert "step3" not in context.results
        assert "step4" not in context.results
    
    @pytest.mark.asyncio
    async def test_parallel_fail_fast_cancellation(self):
        """Test that parallel execution cancels pending tasks on failure"""
        execution_log = []
        
        class SlowExecutor:
            async def execute(self, input_data: Dict[str, Any], context: Any):
                step_id = input_data["__step_id"]
                execution_log.append(f"start_{step_id}")
                
                if step_id == "fast_fail":
                    await asyncio.sleep(0.1)
                    raise Exception("Fast fail")
                else:
                    # Other steps take longer
                    await asyncio.sleep(1.0)
                    execution_log.append(f"end_{step_id}")
                    return {"result": f"success_{step_id}"}
        
        plan = Plan(
            name="Parallel Fail Fast Test",
            execution_mode=ExecutionMode.PARALLEL,
            steps=[
                Step(id="slow1", name="Slow 1", kind=NodeKind.TOOL, params={}),
                Step(id="fast_fail", name="Fast Fail", kind=NodeKind.TOOL, params={}, on_failure="fail"),
                Step(id="slow2", name="Slow 2", kind=NodeKind.TOOL, params={}),
                Step(id="slow3", name="Slow 3", kind=NodeKind.TOOL, params={}),
            ]
        )
        
        runner = PlanRunner(
            config=RunnerConfig(fail_fast=True, max_parallel=4),
            executor_registry={NodeKind.TOOL: SlowExecutor()}
        )
        
        # Make executor async
        runner.step_executor.executor_registry[NodeKind.TOOL] = SlowExecutor()
        
        context = await runner.run(plan)
        
        # Check that slow steps were cancelled
        assert context.results["fast_fail"].status == ExecutionStatus.FAILED
        
        # Other steps should be cancelled
        for step_id in ["slow1", "slow2", "slow3"]:
            if step_id in context.results:
                status = context.results[step_id].status
                # They might be CANCELLED or FAILED (if they started)
                assert status in [ExecutionStatus.CANCELLED, ExecutionStatus.FAILED]
    
    @pytest.mark.asyncio
    async def test_adaptive_fail_fast_marks_pending_cancelled(self):
        """Test that adaptive execution marks pending steps as cancelled on fail_fast"""
        execution_log = []
        
        class DependentExecutor:
            async def execute(self, input_data: Dict[str, Any], context: ExecutionContext):
                step_id = input_data["__step_id"]
                execution_log.append(step_id)
                
                if step_id == "root":
                    return {"result": "root_done"}
                elif step_id == "fail_branch":
                    await asyncio.sleep(0.1)
                    raise Exception("Branch failed")
                else:
                    await asyncio.sleep(0.2)
                    return {"result": f"{step_id}_done"}
        
        plan = Plan(
            name="Adaptive Fail Fast Test",
            execution_mode=ExecutionMode.ADAPTIVE,
            steps=[
                Step(id="root", name="Root", kind=NodeKind.TOOL, params={}),
                Step(id="fail_branch", name="Fail Branch", kind=NodeKind.TOOL, 
                     params={}, dependencies=["root"], on_failure="fail"),
                Step(id="good_branch", name="Good Branch", kind=NodeKind.TOOL, 
                     params={}, dependencies=["root"]),
                Step(id="dependent1", name="Dependent 1", kind=NodeKind.TOOL, 
                     params={}, dependencies=["good_branch"]),
                Step(id="dependent2", name="Dependent 2", kind=NodeKind.TOOL, 
                     params={}, dependencies=["good_branch"]),
            ]
        )
        
        runner = PlanRunner(
            config=RunnerConfig(fail_fast=True, max_parallel=3),
            executor_registry={NodeKind.TOOL: DependentExecutor()}
        )
        
        context = await runner.run(plan)
        
        # Check statuses
        assert context.results["root"].status == ExecutionStatus.SUCCESS
        assert context.results["fail_branch"].status == ExecutionStatus.FAILED
        
        # Good branch might have started or been cancelled
        if "good_branch" in context.results:
            assert context.results["good_branch"].status in [
                ExecutionStatus.SUCCESS, 
                ExecutionStatus.CANCELLED,
                ExecutionStatus.FAILED
            ]
        
        # Dependent steps should be cancelled
        for dep_id in ["dependent1", "dependent2"]:
            if dep_id in context.results:
                assert context.results[dep_id].status == ExecutionStatus.CANCELLED
                assert "Cancelled due to fail_fast" in (context.results[dep_id].error or "")


class TestCacheManagement:
    """Test cache management methods"""
    
    @pytest.mark.asyncio
    async def test_clear_step_cache(self):
        """Test clearing step cache"""
        execution_count = 0
        
        class CountingExecutor:
            def execute(self, input_data: Dict[str, Any], context: Any):
                nonlocal execution_count
                execution_count += 1
                return {"count": execution_count}
        
        plan = Plan(
            name="Cache Clear Test",
            steps=[
                Step(id="step1", name="Step 1", kind=NodeKind.TOOL, params={"test": 1})
            ]
        )
        
        runner = PlanRunner(
            config=RunnerConfig(enable_caching=True),
            executor_registry={NodeKind.TOOL: CountingExecutor()}
        )
        
        # First run
        await runner.run(plan)
        assert execution_count == 1
        
        # Second run - should use cache
        await runner.run(plan)
        assert execution_count == 1
        
        # Clear step cache
        runner.clear_step_cache()
        
        # Third run - should re-execute
        await runner.run(plan)
        assert execution_count == 2
    
    def test_cache_metrics(self):
        """Test that cache metrics are reported correctly"""
        runner = PlanRunner(config=RunnerConfig(enable_caching=True))
        
        # Initially empty
        metrics = runner.get_metrics()
        assert metrics["step_cache_size"] == 0
        assert metrics["result_cache_size"] == 0
        
        # Add some cached items (simulate)
        runner._step_cache["key1"] = {"data": "value1"}
        runner._step_cache["key2"] = {"data": "value2"}
        runner._result_cache["run1"] = {"step1": ExecutionResult(
            step_id="step1",
            status=ExecutionStatus.SUCCESS
        )}
        
        metrics = runner.get_metrics()
        assert metrics["step_cache_size"] == 2
        assert metrics["result_cache_size"] == 1
        
        # Clear all caches
        runner.clear_cache()
        
        metrics = runner.get_metrics()
        assert metrics["step_cache_size"] == 0
        assert metrics["result_cache_size"] == 0


if __name__ == "__main__":
    # Run tests
    pytest.main([__file__, "-v"])