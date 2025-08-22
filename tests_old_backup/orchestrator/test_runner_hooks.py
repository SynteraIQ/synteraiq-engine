"""
Test file to verify hook typing in PlanRunner
"""

import asyncio
from typing import Dict, Any
import pytest

from orchestrator.runner import (
    PlanRunner,
    RunnerConfig,
    StepHook,
    PlanHook,
    AsyncStepHook,
    AsyncPlanHook
)
from orchestrator.plan import Plan, Step, NodeKind


class TestHookTyping:
    """Test that hook typing works correctly"""
    
    def test_step_hook_protocol(self):
        """Test StepHook protocol"""
        # This should work - correct signature
        def valid_step_hook(step: Step, ctx: Dict[str, Any]) -> None:
            print(f"Processing step: {step.id}")
        
        # Verify it implements the protocol
        assert isinstance(valid_step_hook, StepHook)
        
        # This should work with runner
        runner = PlanRunner()
        runner.register_hook("before_step", valid_step_hook)
        assert len(runner._step_hooks["before_step"]) == 1
    
    def test_plan_hook_protocol(self):
        """Test PlanHook protocol"""
        # This should work - correct signature
        def valid_plan_hook(plan: Plan, ctx: Dict[str, Any]) -> None:
            print(f"Processing plan: {plan.name}")
        
        # Verify it implements the protocol
        assert isinstance(valid_plan_hook, PlanHook)
        
        # This should work with runner
        runner = PlanRunner()
        runner.register_hook("before_plan", valid_plan_hook)
        assert len(runner._plan_hooks["before_plan"]) == 1
    
    def test_async_step_hook_protocol(self):
        """Test AsyncStepHook protocol"""
        # This should work - correct async signature
        async def valid_async_step_hook(step: Step, ctx: Dict[str, Any]) -> None:
            await asyncio.sleep(0.1)
            print(f"Async processing step: {step.id}")
        
        # Verify it implements the protocol
        assert isinstance(valid_async_step_hook, AsyncStepHook)
        
        # This should work with runner
        runner = PlanRunner()
        runner.register_hook("after_step", valid_async_step_hook)
        assert len(runner._step_hooks["after_step"]) == 1
    
    def test_async_plan_hook_protocol(self):
        """Test AsyncPlanHook protocol"""
        # This should work - correct async signature
        async def valid_async_plan_hook(plan: Plan, ctx: Dict[str, Any]) -> None:
            await asyncio.sleep(0.1)
            print(f"Async processing plan: {plan.name}")
        
        # Verify it implements the protocol
        assert isinstance(valid_async_plan_hook, AsyncPlanHook)
        
        # This should work with runner
        runner = PlanRunner()
        runner.register_hook("after_plan", valid_async_plan_hook)
        assert len(runner._plan_hooks["after_plan"]) == 1
    
    def test_hook_type_safety(self):
        """Test that wrong hook types are rejected"""
        runner = PlanRunner()
        
        # Step hook for plan event should be stored correctly
        def step_hook(step: Step, ctx: Dict[str, Any]) -> None:
            pass
        
        def plan_hook(plan: Plan, ctx: Dict[str, Any]) -> None:
            pass
        
        # Register hooks
        runner.register_hook("before_step", step_hook)
        runner.register_hook("before_plan", plan_hook)
        
        # Verify they're in the right collections
        assert len(runner._step_hooks["before_step"]) == 1
        assert len(runner._plan_hooks["before_plan"]) == 1
        
        # Wrong collections should be empty
        assert len(runner._plan_hooks.get("before_step", [])) == 0
        assert len(runner._step_hooks.get("before_plan", [])) == 0
    
    @pytest.mark.asyncio
    async def test_hook_execution_with_correct_types(self):
        """Test that hooks are executed with correct argument types"""
        # Track what was called
        calls = []
        
        def step_hook(step: Step, ctx: Dict[str, Any]) -> None:
            calls.append(("step", step.id, type(step).__name__))
        
        def plan_hook(plan: Plan, ctx: Dict[str, Any]) -> None:
            calls.append(("plan", plan.name, type(plan).__name__))
        
        # Create test plan
        plan = Plan(
            name="Test Plan",
            steps=[
                Step(
                    id="step1",
                    name="Test Step",
                    kind=NodeKind.TOOL,
                    params={"test": "value"}
                )
            ]
        )
        
        # Create runner with hooks
        runner = PlanRunner()
        runner.register_hook("before_step", step_hook)
        runner.register_hook("before_plan", plan_hook)
        runner.register_hook("after_step", step_hook)
        runner.register_hook("after_plan", plan_hook)
        
        # Mock executor
        class MockExecutor:
            def execute(self, input_data, context):
                return {"result": "success"}
        
        runner.step_executor.executor_registry[NodeKind.TOOL] = MockExecutor()
        
        # Run plan
        context = await runner.run(plan)
        
        # Verify hooks were called with correct types
        assert len(calls) > 0
        
        # Check plan hooks received Plan objects
        plan_calls = [c for c in calls if c[0] == "plan"]
        assert all(c[2] == "Plan" for c in plan_calls)
        
        # Check step hooks received Step objects
        step_calls = [c for c in calls if c[0] == "step"]
        assert all(c[2] == "Step" for c in step_calls)
    
    def test_mixed_sync_async_hooks(self):
        """Test that both sync and async hooks can be registered"""
        runner = PlanRunner()
        
        # Sync hooks
        def sync_step_hook(step: Step, ctx: Dict[str, Any]) -> None:
            pass
        
        def sync_plan_hook(plan: Plan, ctx: Dict[str, Any]) -> None:
            pass
        
        # Async hooks
        async def async_step_hook(step: Step, ctx: Dict[str, Any]) -> None:
            pass
        
        async def async_plan_hook(plan: Plan, ctx: Dict[str, Any]) -> None:
            pass
        
        # Register all hooks
        runner.register_hook("before_step", sync_step_hook)
        runner.register_hook("after_step", async_step_hook)
        runner.register_hook("before_plan", sync_plan_hook)
        runner.register_hook("after_plan", async_plan_hook)
        
        # Verify all were registered
        assert len(runner._step_hooks["before_step"]) == 1
        assert len(runner._step_hooks["after_step"]) == 1
        assert len(runner._plan_hooks["before_plan"]) == 1
        assert len(runner._plan_hooks["after_plan"]) == 1
    
    def test_hook_collections_isolation(self):
        """Test that step and plan hooks are properly isolated"""
        runner = PlanRunner()
        
        # Create different hooks
        def step_hook1(step: Step, ctx: Dict[str, Any]) -> None:
            pass
        
        def step_hook2(step: Step, ctx: Dict[str, Any]) -> None:
            pass
        
        def plan_hook1(plan: Plan, ctx: Dict[str, Any]) -> None:
            pass
        
        def plan_hook2(plan: Plan, ctx: Dict[str, Any]) -> None:
            pass
        
        # Register hooks
        runner.register_hook("before_step", step_hook1)
        runner.register_hook("after_step", step_hook2)
        runner.register_hook("before_plan", plan_hook1)
        runner.register_hook("after_plan", plan_hook2)
        
        # Verify isolation
        assert runner._step_hooks["before_step"][0] is step_hook1
        assert runner._step_hooks["after_step"][0] is step_hook2
        assert runner._plan_hooks["before_plan"][0] is plan_hook1
        assert runner._plan_hooks["after_plan"][0] is plan_hook2
        
        # Verify no cross-contamination
        assert "before_plan" not in runner._step_hooks
        assert "after_plan" not in runner._step_hooks
        assert "before_step" not in runner._plan_hooks
        assert "after_step" not in runner._plan_hooks


if __name__ == "__main__":
    # Run tests
    pytest.main([__file__, "-v"])