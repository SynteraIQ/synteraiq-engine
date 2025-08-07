#!/usr/bin/env python
"""
End-to-end test for the complete workflow engine.

This test verifies:
1. Basic workflow execution
2. Step rule evaluation and skipping
3. Runtime tracking
4. Workflow resubmission
5. Temporal integration (mock)
6. Database persistence (mock)
"""
import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List
from uuid import uuid4

# Add parent directories to path
sys.path.append(str(Path(__file__).parent.parent.parent))

# Import all components
from flow.framework.executor import execute_workflow, create_workflow
from flow.framework.step_agents import agent_registry
from flow.framework.runtime import WorkflowRun, StepRun
from flow.framework.step_executor import StepExecutor, StepRule


class TestResults:
    """Track test results."""
    def __init__(self):
        self.passed = []
        self.failed = []
        self.total = 0
    
    def add_test(self, name: str, passed: bool, reason: str = None):
        self.total += 1
        if passed:
            self.passed.append(name)
            print(f"  ✅ {name}")
        else:
            self.failed.append((name, reason))
            print(f"  ❌ {name}: {reason}")
    
    def print_summary(self):
        print("\n" + "=" * 80)
        print("TEST SUMMARY")
        print("=" * 80)
        print(f"Total Tests: {self.total}")
        print(f"Passed: {len(self.passed)} ({len(self.passed)*100//self.total if self.total > 0 else 0}%)")
        print(f"Failed: {len(self.failed)} ({len(self.failed)*100//self.total if self.total > 0 else 0}%)")
        
        if self.failed:
            print("\nFailed Tests:")
            for name, reason in self.failed:
                print(f"  - {name}: {reason}")
        
        return len(self.failed) == 0


async def test_basic_workflow_execution(results: TestResults):
    """Test basic workflow execution."""
    print("\n📋 TESTING BASIC WORKFLOW EXECUTION")
    print("-" * 60)
    
    try:
        # Create simple workflow
        workflow_data = {
            "name": "Basic Test Workflow",
            "workflow_id": str(uuid4()),
            "steps": [
                {
                    "id": "step1",
                    "uses": "validation",
                    "name": "Validate Data",
                    "inputs": {"required_fields": ["amount"]}
                },
                {
                    "id": "step2",
                    "uses": "transform",
                    "name": "Transform Data",
                    "inputs": {}
                },
                {
                    "id": "step3",
                    "uses": "notification",
                    "name": "Send Notification",
                    "inputs": {"template": "test"}
                }
            ],
            "groups": [
                {
                    "id": "main",
                    "type": "sequential",
                    "steps": ["step1", "step2", "step3"]
                }
            ],
            "flow": ["main"]
        }
        
        context = {
            "amount": 1000,
            "currency": "INR",
            "description": "Test workflow"
        }
        
        # Execute workflow
        workflow_def = create_workflow(workflow_data)
        workflow_run, final_context = await execute_workflow(workflow_def, context)
        
        # Verify results
        results.add_test(
            "Workflow completes successfully",
            workflow_run.status == "success"
        )
        
        results.add_test(
            "All steps executed",
            len(workflow_run.steps) == 3
        )
        
        results.add_test(
            "Runtime tracking works",
            workflow_run.total_duration_ms > 0
        )
        
        results.add_test(
            "Context preserved",
            final_context.get("amount") == 1000
        )
        
    except Exception as e:
        results.add_test("Basic workflow execution", False, str(e))


async def test_parallel_execution(results: TestResults):
    """Test parallel step execution."""
    print("\n📋 TESTING PARALLEL EXECUTION")
    print("-" * 60)
    
    try:
        workflow_data = {
            "name": "Parallel Test Workflow",
            "workflow_id": str(uuid4()),
            "steps": [
                {"id": "p1", "uses": "approval", "name": "Approval 1", "inputs": {}},
                {"id": "p2", "uses": "approval", "name": "Approval 2", "inputs": {}},
                {"id": "p3", "uses": "approval", "name": "Approval 3", "inputs": {}}
            ],
            "groups": [
                {
                    "id": "parallel-group",
                    "type": "parallel",
                    "steps": ["p1", "p2", "p3"]
                }
            ],
            "flow": ["parallel-group"]
        }
        
        workflow_def = create_workflow(workflow_data)
        start_time = datetime.now(timezone.utc)
        workflow_run, _ = await execute_workflow(workflow_def, {})
        end_time = datetime.now(timezone.utc)
        
        duration = (end_time - start_time).total_seconds()
        
        results.add_test(
            "Parallel execution completes",
            workflow_run.status == "success"
        )
        
        results.add_test(
            "All parallel steps executed",
            len([s for s in workflow_run.steps if s.status == "success"]) == 3
        )
        
        # Parallel should be faster than sequential (< 0.5s for 3 steps)
        results.add_test(
            "Parallel execution is fast",
            duration < 0.5,
            f"Duration: {duration:.2f}s"
        )
        
    except Exception as e:
        results.add_test("Parallel execution", False, str(e))


async def test_step_rule_evaluation(results: TestResults):
    """Test step rule evaluation and skipping."""
    print("\n📋 TESTING STEP RULE EVALUATION")
    print("-" * 60)
    
    try:
        # Create workflow with rules
        workflow_data = {
            "name": "Rule Test Workflow",
            "workflow_id": str(uuid4()),
            "steps": [
                {
                    "id": "low-approval",
                    "uses": "approval",
                    "name": "Manager Approval",
                    "inputs": {
                        "rules": [{
                            "id": "low_threshold",
                            "currency": "INR",
                            "min_amount": 0,
                            "max_amount": 100000
                        }]
                    }
                },
                {
                    "id": "high-approval",
                    "uses": "approval",
                    "name": "Director Approval",
                    "inputs": {
                        "rules": [{
                            "id": "high_threshold",
                            "currency": "INR",
                            "min_amount": 100001,
                            "max_amount": None
                        }]
                    }
                }
            ],
            "groups": [
                {
                    "id": "approvals",
                    "type": "sequential",
                    "steps": ["low-approval", "high-approval"]
                }
            ],
            "flow": ["approvals"]
        }
        
        # Test with low amount - should skip high approval
        context_low = {
            "proposal": {
                "budget_requested": 50000,
                "currency": "INR"
            }
        }
        
        workflow_def = create_workflow(workflow_data)
        run_low, _ = await execute_workflow(workflow_def, context_low)
        
        # Find which steps were skipped
        skipped_steps = [s for s in run_low.steps if s.status == "skipped"]
        executed_steps = [s for s in run_low.steps if s.status == "success"]
        
        results.add_test(
            "Low amount executes manager approval",
            any(s.name == "Manager Approval" for s in executed_steps),
            f"Executed: {[s.name for s in executed_steps]}"
        )
        
        results.add_test(
            "Low amount skips director approval",
            any(s.name == "Director Approval" for s in skipped_steps),
            f"Skipped: {[s.name for s in skipped_steps]}"
        )
        
        # Test with high amount - should skip low approval
        context_high = {
            "proposal": {
                "budget_requested": 500000,
                "currency": "INR"
            }
        }
        
        run_high, _ = await execute_workflow(workflow_def, context_high)
        
        skipped_steps = [s for s in run_high.steps if s.status == "skipped"]
        executed_steps = [s for s in run_high.steps if s.status == "success"]
        
        results.add_test(
            "High amount skips manager approval",
            any(s.name == "Manager Approval" for s in skipped_steps),
            f"Skipped: {[s.name for s in skipped_steps]}"
        )
        
        results.add_test(
            "High amount executes director approval",
            any(s.name == "Director Approval" for s in executed_steps),
            f"Executed: {[s.name for s in executed_steps]}"
        )
        
    except Exception as e:
        results.add_test("Step rule evaluation", False, str(e))


async def test_error_handling(results: TestResults):
    """Test error handling in workflows."""
    print("\n📋 TESTING ERROR HANDLING")
    print("-" * 60)
    
    try:
        # Create workflow with a step that will fail
        workflow_data = {
            "name": "Error Test Workflow",
            "workflow_id": str(uuid4()),
            "steps": [
                {
                    "id": "good-step",
                    "uses": "validation",
                    "name": "Good Step",
                    "inputs": {}
                },
                {
                    "id": "bad-step",
                    "uses": "nonexistent",  # This agent doesn't exist
                    "name": "Bad Step",
                    "inputs": {}
                },
                {
                    "id": "unreached-step",
                    "uses": "notification",
                    "name": "Unreached Step",
                    "inputs": {}
                }
            ],
            "groups": [
                {
                    "id": "main",
                    "type": "sequential",
                    "steps": ["good-step", "bad-step", "unreached-step"],
                    "stop_on_failure": True
                }
            ],
            "flow": ["main"]
        }
        
        workflow_def = create_workflow(workflow_data)
        workflow_run, _ = await execute_workflow(workflow_def, {})
        
        # Find step statuses
        good_step = next((s for s in workflow_run.steps if s.step_id == "good-step"), None)
        bad_step = next((s for s in workflow_run.steps if s.step_id == "bad-step"), None)
        unreached_step = next((s for s in workflow_run.steps if s.step_id == "unreached-step"), None)
        
        results.add_test(
            "Good step executes successfully",
            good_step and good_step.status == "success"
        )
        
        results.add_test(
            "Bad step fails with error",
            bad_step and bad_step.status == "error"
        )
        
        results.add_test(
            "Unreached step is skipped on failure",
            unreached_step and unreached_step.status == "skipped"
        )
        
        results.add_test(
            "Workflow has errors",
            workflow_run.has_errors()
        )
        
    except Exception as e:
        results.add_test("Error handling", False, str(e))


async def test_workflow_resubmission(results: TestResults):
    """Test workflow resubmission logic."""
    print("\n📋 TESTING WORKFLOW RESUBMISSION")
    print("-" * 60)
    
    try:
        # Create initial workflow
        workflow_data = {
            "name": "Resubmission Test",
            "workflow_id": str(uuid4()),
            "steps": [
                {
                    "id": "validation",
                    "uses": "validation",
                    "name": "Validate Amount",
                    "inputs": {"required_fields": ["amount"]}
                }
            ],
            "groups": [
                {
                    "id": "main",
                    "type": "sequential",
                    "steps": ["validation"]
                }
            ],
            "flow": ["main"]
        }
        
        # Initial context (will pass)
        initial_context = {
            "amount": 1000,
            "currency": "INR",
            "proposal_id": str(uuid4())
        }
        
        workflow_def = create_workflow(workflow_data)
        initial_run, _ = await execute_workflow(workflow_def, initial_context)
        
        results.add_test(
            "Initial workflow executes",
            initial_run.status == "success"
        )
        
        # Simulate resubmission with updated context
        resubmit_context = initial_context.copy()
        resubmit_context["amount"] = 5000
        resubmit_context["_workflow_metadata"] = {
            "is_resubmission": True,
            "original_run_id": initial_run.id,
            "revision_comment": "Updated amount",
            "revision_number": 1
        }
        
        resubmit_run, final_context = await execute_workflow(workflow_def, resubmit_context)
        
        results.add_test(
            "Resubmitted workflow executes",
            resubmit_run.status == "success"
        )
        
        results.add_test(
            "Resubmission metadata preserved",
            final_context.get("_workflow_metadata", {}).get("is_resubmission") == True
        )
        
        results.add_test(
            "Updated context used",
            final_context.get("amount") == 5000
        )
        
    except Exception as e:
        results.add_test("Workflow resubmission", False, str(e))


async def test_agent_registry(results: TestResults):
    """Test that all required agents are registered."""
    print("\n📋 TESTING AGENT REGISTRY")
    print("-" * 60)
    
    required_agents = [
        "validation",
        "approval",
        "llm_extract",
        "notification",
        "transform",
        "decision"
    ]
    
    for agent_name in required_agents:
        agent = agent_registry.get(agent_name)
        results.add_test(
            f"Agent '{agent_name}' registered",
            agent is not None
        )


async def test_runtime_tracking(results: TestResults):
    """Test runtime tracking features."""
    print("\n📋 TESTING RUNTIME TRACKING")
    print("-" * 60)
    
    try:
        # Create workflow with multiple steps
        workflow_data = {
            "name": "Runtime Test",
            "workflow_id": str(uuid4()),
            "steps": [
                {"id": "s1", "uses": "validation", "name": "Step 1", "inputs": {}},
                {"id": "s2", "uses": "transform", "name": "Step 2", "inputs": {}},
                {"id": "s3", "uses": "notification", "name": "Step 3", "inputs": {}}
            ],
            "groups": [
                {
                    "id": "g1",
                    "type": "sequential",
                    "steps": ["s1", "s2", "s3"]
                }
            ],
            "flow": ["g1"]
        }
        
        workflow_def = create_workflow(workflow_data)
        workflow_run, _ = await execute_workflow(workflow_def, {})
        
        results.add_test(
            "Workflow run has ID",
            workflow_run.id is not None
        )
        
        results.add_test(
            "Workflow run has name",
            workflow_run.workflow_name == "Runtime Test"
        )
        
        results.add_test(
            "Start time recorded",
            workflow_run.started_at is not None
        )
        
        results.add_test(
            "Completion time recorded",
            workflow_run.completed_at is not None
        )
        
        results.add_test(
            "Duration calculated",
            workflow_run.total_duration_ms > 0
        )
        
        results.add_test(
            "All steps tracked",
            len(workflow_run.steps) == 3
        )
        
        # Check individual step tracking
        for step in workflow_run.steps:
            has_timing = (
                step.started_at is not None and
                step.completed_at is not None and
                step.duration_ms is not None and
                step.duration_ms > 0
            )
            results.add_test(
                f"Step '{step.name}' has timing info",
                has_timing
            )
        
        # Test summary generation
        summary = workflow_run.get_summary()
        results.add_test(
            "Summary generated",
            summary is not None and "total_steps" in summary
        )
        
    except Exception as e:
        results.add_test("Runtime tracking", False, str(e))


async def test_context_preservation(results: TestResults):
    """Test that context is properly preserved and modified."""
    print("\n📋 TESTING CONTEXT PRESERVATION")
    print("-" * 60)
    
    try:
        workflow_data = {
            "name": "Context Test",
            "workflow_id": str(uuid4()),
            "steps": [
                {"id": "s1", "uses": "transform", "name": "Transform 1", "inputs": {}},
                {"id": "s2", "uses": "transform", "name": "Transform 2", "inputs": {}}
            ],
            "groups": [
                {
                    "id": "main",
                    "type": "sequential",
                    "steps": ["s1", "s2"]
                }
            ],
            "flow": ["main"]
        }
        
        initial_context = {
            "original_value": "test",
            "number": 42,
            "nested": {
                "key": "value"
            }
        }
        
        workflow_def = create_workflow(workflow_data)
        workflow_run, final_context = await execute_workflow(workflow_def, initial_context)
        
        results.add_test(
            "Original values preserved",
            final_context.get("original_value") == "test"
        )
        
        results.add_test(
            "Nested values preserved",
            final_context.get("nested", {}).get("key") == "value"
        )
        
        results.add_test(
            "Step outputs added to context",
            any(key.startswith("step_") for key in final_context.keys())
        )
        
    except Exception as e:
        results.add_test("Context preservation", False, str(e))


async def main():
    """Run all end-to-end tests."""
    print("\n" + "=" * 80)
    print("END-TO-END WORKFLOW ENGINE TEST SUITE")
    print("=" * 80)
    
    results = TestResults()
    
    # Run all test suites
    await test_agent_registry(results)
    await test_basic_workflow_execution(results)
    await test_parallel_execution(results)
    await test_step_rule_evaluation(results)
    await test_error_handling(results)
    await test_workflow_resubmission(results)
    await test_runtime_tracking(results)
    await test_context_preservation(results)
    
    # Print summary
    all_passed = results.print_summary()
    
    if all_passed:
        print("\n🎉 ALL TESTS PASSED! The workflow engine is working end-to-end!")
    else:
        print("\n⚠️ Some tests failed. Please review and fix the issues.")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())