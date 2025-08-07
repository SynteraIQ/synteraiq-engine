#!/usr/bin/env python
"""
Health check script for the workflow engine.

This script verifies that all components are working correctly.
"""
import asyncio
import sys
from pathlib import Path
from datetime import datetime, timezone
from uuid import uuid4
import json

# Add parent directory to path
sys.path.append(str(Path(__file__).parent.parent))

# Import all major components
try:
    from flow.framework.executor import execute_workflow, create_workflow
    from flow.framework.step_agents import agent_registry
    from flow.framework.runtime import WorkflowRun, StepRun
    from flow.framework.step_executor import StepExecutor, StepRule
    print("✅ Core imports successful")
except ImportError as e:
    print(f"❌ Import error: {e}")
    sys.exit(1)


def check_agents():
    """Check that all required agents are registered."""
    print("\n📦 Checking Agent Registry...")
    required_agents = [
        "validation", "approval", "llm_extract",
        "notification", "transform", "decision"
    ]
    
    all_good = True
    for agent_name in required_agents:
        agent = agent_registry.get(agent_name)
        if agent:
            print(f"  ✅ Agent '{agent_name}' registered")
        else:
            print(f"  ❌ Agent '{agent_name}' NOT registered")
            all_good = False
    
    return all_good


async def check_basic_execution():
    """Check basic workflow execution."""
    print("\n🔧 Checking Basic Workflow Execution...")
    
    try:
        workflow_data = {
            "name": "Health Check Workflow",
            "workflow_id": str(uuid4()),
            "steps": [
                {
                    "id": "validate",
                    "uses": "validation",
                    "name": "Validate",
                    "inputs": {"required_fields": ["test"]}
                },
                {
                    "id": "notify",
                    "uses": "notification",
                    "name": "Notify",
                    "inputs": {"template": "health_check"}
                }
            ],
            "groups": [
                {
                    "id": "main",
                    "type": "sequential",
                    "steps": ["validate", "notify"]
                }
            ],
            "flow": ["main"]
        }
        
        context = {"test": "value", "timestamp": datetime.now(timezone.utc).isoformat()}
        
        workflow_def = create_workflow(workflow_data)
        workflow_run, final_context = await execute_workflow(workflow_def, context)
        
        if workflow_run.status == "success":
            print(f"  ✅ Workflow executed successfully")
            print(f"     Duration: {workflow_run.total_duration_ms:.2f}ms")
            print(f"     Steps executed: {len(workflow_run.steps)}")
            return True
        else:
            print(f"  ❌ Workflow failed with status: {workflow_run.status}")
            return False
            
    except Exception as e:
        print(f"  ❌ Execution error: {e}")
        return False


async def check_rule_evaluation():
    """Check rule evaluation."""
    print("\n📏 Checking Rule Evaluation...")
    
    try:
        executor = StepExecutor()
        
        # Create test rule
        rule = StepRule(
            id="test_rule",
            currency="INR",
            min_amount=1000,
            max_amount=10000
        )
        
        # Create mock step run
        mock_step = StepRun(
            step_id="test",
            name="Test Step",
            started_at=datetime.now(timezone.utc),
            completed_at=None,
            status="pending",
            inputs={},
            outputs={}
        )
        
        # Test cases
        test_cases = [
            ({"proposal": {"budget_requested": 5000, "currency": "INR"}}, True, "within range"),
            ({"proposal": {"budget_requested": 500, "currency": "INR"}}, False, "below minimum"),
            ({"proposal": {"budget_requested": 15000, "currency": "INR"}}, False, "above maximum"),
            ({"proposal": {"budget_requested": 5000, "currency": "USD"}}, False, "wrong currency"),
        ]
        
        all_good = True
        for context, expected, description in test_cases:
            should_exec, reason = executor.should_execute_step(mock_step, context, [rule])
            if should_exec == expected:
                print(f"  ✅ Rule evaluation correct for {description}")
            else:
                print(f"  ❌ Rule evaluation failed for {description}")
                print(f"     Expected: {expected}, Got: {should_exec}")
                print(f"     Reason: {reason}")
                all_good = False
        
        return all_good
        
    except Exception as e:
        print(f"  ❌ Rule evaluation error: {e}")
        return False


async def check_parallel_execution():
    """Check parallel execution."""
    print("\n⚡ Checking Parallel Execution...")
    
    try:
        workflow_data = {
            "name": "Parallel Health Check",
            "workflow_id": str(uuid4()),
            "steps": [
                {"id": "p1", "uses": "transform", "name": "Parallel 1", "inputs": {}},
                {"id": "p2", "uses": "transform", "name": "Parallel 2", "inputs": {}},
                {"id": "p3", "uses": "transform", "name": "Parallel 3", "inputs": {}}
            ],
            "groups": [
                {
                    "id": "parallel",
                    "type": "parallel",
                    "steps": ["p1", "p2", "p3"]
                }
            ],
            "flow": ["parallel"]
        }
        
        workflow_def = create_workflow(workflow_data)
        start_time = datetime.now(timezone.utc)
        workflow_run, _ = await execute_workflow(workflow_def, {})
        end_time = datetime.now(timezone.utc)
        
        duration = (end_time - start_time).total_seconds()
        
        if workflow_run.status == "success":
            print(f"  ✅ Parallel execution completed")
            print(f"     Duration: {duration:.3f}s")
            print(f"     Steps: {len(workflow_run.steps)}")
            
            # Check that it was actually parallel (should be < 0.5s for 3 steps)
            if duration < 0.5:
                print(f"  ✅ Execution was parallel (fast)")
                return True
            else:
                print(f"  ⚠️ Execution might not be parallel (slow: {duration:.3f}s)")
                return True  # Still pass but warn
        else:
            print(f"  ❌ Parallel execution failed")
            return False
            
    except Exception as e:
        print(f"  ❌ Parallel execution error: {e}")
        return False


async def check_runtime_tracking():
    """Check runtime tracking."""
    print("\n📊 Checking Runtime Tracking...")
    
    try:
        workflow_data = {
            "name": "Tracking Test",
            "workflow_id": str(uuid4()),
            "steps": [
                {"id": "s1", "uses": "validation", "name": "Step 1", "inputs": {}}
            ],
            "groups": [
                {"id": "main", "type": "sequential", "steps": ["s1"]}
            ],
            "flow": ["main"]
        }
        
        workflow_def = create_workflow(workflow_data)
        workflow_run, _ = await execute_workflow(workflow_def, {})
        
        checks = [
            (workflow_run.id is not None, "Workflow has ID"),
            (workflow_run.workflow_name == "Tracking Test", "Workflow name correct"),
            (workflow_run.started_at is not None, "Start time recorded"),
            (workflow_run.completed_at is not None, "Completion time recorded"),
            (workflow_run.total_duration_ms > 0, "Duration calculated"),
            (len(workflow_run.steps) > 0, "Steps tracked"),
        ]
        
        all_good = True
        for check, description in checks:
            if check:
                print(f"  ✅ {description}")
            else:
                print(f"  ❌ {description}")
                all_good = False
        
        # Check summary
        summary = workflow_run.get_summary()
        if summary and "total_steps" in summary:
            print(f"  ✅ Summary generation works")
        else:
            print(f"  ❌ Summary generation failed")
            all_good = False
        
        return all_good
        
    except Exception as e:
        print(f"  ❌ Runtime tracking error: {e}")
        return False


def check_temporal_imports():
    """Check Temporal imports (optional)."""
    print("\n🔄 Checking Temporal Integration...")
    
    try:
        from flow.temporal.agent_workflow_runner import AgentWorkflowRunner
        from flow.temporal.workflow_activities import create_workflow_run
        print("  ✅ Temporal imports successful")
        return True
    except ImportError as e:
        print(f"  ⚠️ Temporal not fully configured: {e}")
        print("     (This is OK for development)")
        return True  # Don't fail on optional components


async def main():
    """Run all health checks."""
    print("\n" + "=" * 80)
    print("WORKFLOW ENGINE HEALTH CHECK")
    print("=" * 80)
    print(f"Timestamp: {datetime.now(timezone.utc).isoformat()}")
    
    results = []
    
    # Run all checks
    results.append(("Agent Registry", check_agents()))
    results.append(("Basic Execution", await check_basic_execution()))
    results.append(("Rule Evaluation", await check_rule_evaluation()))
    results.append(("Parallel Execution", await check_parallel_execution()))
    results.append(("Runtime Tracking", await check_runtime_tracking()))
    results.append(("Temporal Integration", check_temporal_imports()))
    
    # Summary
    print("\n" + "=" * 80)
    print("HEALTH CHECK SUMMARY")
    print("=" * 80)
    
    passed = sum(1 for _, result in results if result)
    total = len(results)
    
    for name, result in results:
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"{status} - {name}")
    
    print(f"\nOverall: {passed}/{total} checks passed ({passed*100//total}%)")
    
    if passed == total:
        print("\n🎉 All systems operational! The workflow engine is healthy.")
        return 0
    else:
        print("\n⚠️ Some components need attention.")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)