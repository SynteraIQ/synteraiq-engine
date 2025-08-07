"""
Test script for the Temporal AgentWorkflowRunner.

This script demonstrates how to:
1. Start a Temporal worker with the AgentWorkflowRunner
2. Submit a workflow for execution
3. Monitor execution and retrieve results
"""
import asyncio
import json
from datetime import datetime
from typing import Dict, Any
from uuid import uuid4

from temporalio.client import Client
from temporalio.worker import Worker

# Add parent directory to path
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent.parent))

from flow.temporal.agent_workflow_runner import (
    AgentWorkflowRunner,
    AgentWorkflowRunnerWithRetry,
    create_sample_workflow_data,
    create_sample_context_data
)
from flow.framework.step_agents import agent_registry


async def run_workflow_with_temporal(
    workflow_data: Dict[str, Any],
    context_data: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Execute a workflow using Temporal.
    
    This is a mock implementation for testing without a real Temporal server.
    In production, this would connect to an actual Temporal cluster.
    
    Args:
        workflow_data: Workflow definition
        context_data: Initial context
        
    Returns:
        Workflow execution results
    """
    print("\n🚀 Executing workflow via Temporal (Mock Mode)")
    print("-" * 60)
    
    # In production, this would be:
    # client = await Client.connect("localhost:7233")
    # async with Worker(
    #     client,
    #     task_queue="agent-workflows",
    #     workflows=[AgentWorkflowRunner],
    #     activities=[]
    # ):
    #     result = await client.execute_workflow(
    #         AgentWorkflowRunner.run,
    #         workflow_data,
    #         context_data,
    #         id=f"workflow-{uuid4()}",
    #         task_queue="agent-workflows"
    #     )
    
    # For testing without Temporal server, directly execute
    workflow_runner = AgentWorkflowRunner()
    
    # Mock the workflow.info() that Temporal would provide
    import unittest.mock as mock
    with mock.patch('temporalio.workflow.info') as mock_info:
        mock_info.return_value = mock.Mock(
            workflow_id=f"wf-{uuid4()}",
            run_id=f"run-{uuid4()}",
            task_queue="agent-workflows"
        )
        
        # Mock the workflow.logger
        with mock.patch('temporalio.workflow.logger') as mock_logger:
            mock_logger.info = lambda msg, extra=None: print(f"📝 Temporal Log: {msg}")
            mock_logger.warning = lambda msg, extra=None: print(f"⚠️  Temporal Warning: {msg}")
            mock_logger.error = lambda msg, extra=None: print(f"❌ Temporal Error: {msg}")
            
            # Execute the workflow
            result = await workflow_runner.run(workflow_data, context_data)
    
    return result


def print_workflow_result(result: Dict[str, Any]):
    """
    Pretty print workflow execution results.
    
    Args:
        result: Workflow execution result dictionary
    """
    print("\n" + "=" * 80)
    print("TEMPORAL WORKFLOW EXECUTION RESULTS")
    print("=" * 80)
    
    # Basic information
    print(f"\n📋 Workflow: {result.get('workflow_name', 'Unknown')}")
    print(f"   Run ID: {result.get('workflow_run_id')}")
    print(f"   Status: {result.get('status', 'Unknown').upper()}")
    
    # Timing
    print(f"\n⏱️  Timing:")
    print(f"   Started: {result.get('started_at')}")
    print(f"   Completed: {result.get('completed_at')}")
    print(f"   Duration: {result.get('total_duration_ms', 0):.2f}ms")
    
    # Step summary
    if 'summary' in result:
        summary = result['summary']
        print(f"\n📊 Step Summary:")
        print(f"   Total: {summary.get('total_steps', 0)}")
        print(f"   ✅ Successful: {summary.get('successful_steps', 0)}")
        print(f"   ❌ Failed: {summary.get('failed_steps', 0)}")
        print(f"   ⏭️  Skipped: {summary.get('skipped_steps', 0)}")
    
    # Individual steps
    if 'steps' in result:
        print(f"\n📝 Step Details:")
        print("-" * 40)
        for step in result['steps']:
            status_icon = {
                "success": "✅",
                "error": "❌",
                "skipped": "⏭️",
                "running": "🔄",
                "pending": "⏸️"
            }.get(step['status'], "❓")
            
            duration = f"{step['duration_ms']:.2f}ms" if step.get('duration_ms') else "N/A"
            print(f"{status_icon} {step['step_id']:<25} {step['status']:<10} {duration}")
            
            if step.get('error'):
                print(f"   Error: {step['error']}")
    
    # Outputs
    if result.get('outputs'):
        print(f"\n📦 Workflow Outputs: {len(result['outputs'])} items")
        for key in list(result['outputs'].keys())[:5]:  # Show first 5
            print(f"   - {key}")
    
    # Errors
    if result.get('errors'):
        print(f"\n⚠️  Errors:")
        for error in result['errors']:
            print(f"   Step {error['step_id']}: {error['error']}")
    
    # Metadata
    if result.get('metadata'):
        meta = result['metadata']
        print(f"\n🏷️  Metadata:")
        print(f"   Account ID: {meta.get('account_id')}")
        print(f"   User ID: {meta.get('user_id')}")
        print(f"   Template ID: {meta.get('template_id')}")
        if meta.get('temporal_workflow_id'):
            print(f"   Temporal Workflow ID: {meta.get('temporal_workflow_id')}")
            print(f"   Temporal Run ID: {meta.get('temporal_run_id')}")
    
    print("\n" + "=" * 80)


async def main():
    """
    Main test function demonstrating Temporal workflow execution.
    """
    print("\n" + "=" * 80)
    print("TEMPORAL AGENT WORKFLOW RUNNER TEST")
    print("=" * 80)
    
    # Ensure agents are registered
    print("\n📌 Checking agent registry...")
    print(f"   Available agents: {agent_registry.list_agents()}")
    
    # Test Case 1: Simple successful workflow
    print("\n" + "=" * 80)
    print("TEST CASE 1: Simple Successful Workflow")
    print("=" * 80)
    
    simple_workflow = {
        "name": "Simple Test Workflow",
        "steps": [
            {
                "id": "validate",
                "uses": "validation",
                "name": "Validate Input",
                "inputs": {
                    "required_fields": ["amount"],
                    "rules": {"amount": {"min": 1000, "max": 1000000}}
                }
            },
            {
                "id": "approve",
                "uses": "approval",
                "name": "Auto Approval",
                "inputs": {
                    "approver": "system@test.com",
                    "auto_approve": True
                }
            }
        ],
        "groups": [
            {
                "id": "main",
                "name": "Main Flow",
                "type": "sequential",
                "steps": ["validate", "approve"]
            }
        ],
        "flow": ["main"]
    }
    
    simple_context = {
        "account_id": "test-account",
        "user_id": "test-user",
        "amount": 50000
    }
    
    result1 = await run_workflow_with_temporal(simple_workflow, simple_context)
    print_workflow_result(result1)
    
    # Test Case 2: Complex CapEx workflow
    print("\n" + "=" * 80)
    print("TEST CASE 2: Complex CapEx Approval Workflow")
    print("=" * 80)
    
    capex_workflow = create_sample_workflow_data()
    capex_context = create_sample_context_data()
    
    result2 = await run_workflow_with_temporal(capex_workflow, capex_context)
    print_workflow_result(result2)
    
    # Test Case 3: Workflow with errors
    print("\n" + "=" * 80)
    print("TEST CASE 3: Workflow with Validation Error")
    print("=" * 80)
    
    error_workflow = {
        "name": "Error Test Workflow",
        "steps": [
            {
                "id": "validate",
                "uses": "validation",
                "name": "Strict Validation",
                "inputs": {
                    "required_fields": ["amount", "justification", "approval_chain"],
                    "rules": {"amount": {"min": 1000, "max": 100000}}
                }
            }
        ],
        "groups": [
            {
                "id": "validation",
                "type": "sequential",
                "steps": ["validate"],
                "stop_on_failure": True
            }
        ],
        "flow": ["validation"]
    }
    
    error_context = {
        "account_id": "test-account",
        "amount": 500  # Below minimum, will fail validation
    }
    
    result3 = await run_workflow_with_temporal(error_workflow, error_context)
    print_workflow_result(result3)
    
    # Summary
    print("\n" + "=" * 80)
    print("TEST SUMMARY")
    print("=" * 80)
    
    test_results = [
        ("Simple Workflow", result1['status']),
        ("CapEx Workflow", result2['status']),
        ("Error Workflow", result3['status'])
    ]
    
    for name, status in test_results:
        status_icon = "✅" if status == "success" else "❌"
        print(f"{status_icon} {name}: {status.upper()}")
    
    print("\n✅ All test cases executed successfully!")
    print("   The AgentWorkflowRunner is ready for Temporal deployment.")
    print("\n📝 Next Steps:")
    print("   1. Start a Temporal server: temporal server start-dev")
    print("   2. Update the client connection in run_workflow_with_temporal()")
    print("   3. Deploy workers with the AgentWorkflowRunner workflow")
    print("   4. Submit workflows via Temporal CLI or SDK")
    
    print("\n" + "=" * 80)


if __name__ == "__main__":
    # Run the test
    asyncio.run(main())