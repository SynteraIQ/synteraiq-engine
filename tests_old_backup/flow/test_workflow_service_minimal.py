#!/usr/bin/env python3
"""
Minimal test for workflow service without Temporal integration.

This tests the basic workflow service functionality without requiring Temporal.
"""
import asyncio
import json
from datetime import datetime
from uuid import uuid4


async def test_workflow_service_minimal():
    """Test basic workflow service functionality without Temporal."""
    
    print("=" * 60)
    print("MINIMAL WORKFLOW SERVICE TEST")
    print("=" * 60)
    
    try:
        # Import the workflow service
        from flow.workflow_service import WorkflowService
        print("✓ Successfully imported WorkflowService")
        
        # Create service instance
        service = WorkflowService()
        print("✓ Created WorkflowService instance")
        
        # Test basic workflow definition
        workflow_input = {
            "name": "Test Workflow",
            "steps": [
                {
                    "id": "step1",
                    "name": "Test Step 1",
                    "uses": "validation",
                    "type": "validation",  # Use valid StepType
                    "inputs": {"test": True}
                },
                {
                    "id": "step2", 
                    "name": "Test Step 2",
                    "uses": "approval",
                    "type": "approval",  # Use valid StepType
                    "inputs": {"approver": "test@example.com"}
                }
            ],
            "metadata": {"test": True}
        }
        
        context = {
            "account_id": str(uuid4()),
            "user_id": "test-user",
            "test_run": True
        }
        
        print("✓ Created test workflow definition and context")
        
        # Test workflow creation without starting (to avoid Temporal)
        workflow_def = service._create_workflow_definition(workflow_input)
        print(f"✓ Created workflow definition: {workflow_def.name}")
        print(f"  - Steps: {len(workflow_def.steps)}")
        print(f"  - Metadata: {workflow_def.metadata}")
        
        # Test step runs creation
        run_id = str(uuid4())
        step_runs = service._create_step_runs(workflow_def, run_id)
        print(f"✓ Created {len(step_runs)} step runs")
        
        for step_run in step_runs:
            print(f"  - Step: {step_run.step_id} ({step_run.name}) - Status: {step_run.status}")
        
        print("\n" + "=" * 60)
        print("MINIMAL TEST COMPLETED SUCCESSFULLY!")
        print("=" * 60)
        print("✓ Workflow service basic functionality works")
        print("✓ Workflow definitions can be created")
        print("✓ Step runs can be initialized")
        print("✓ Ready for full integration testing")
        
        return True
        
    except Exception as e:
        print(f"✗ Test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


async def main():
    """Main test function."""
    try:
        success = await test_workflow_service_minimal()
        if success:
            print("\n🎉 All tests passed!")
        else:
            print("\n❌ Some tests failed!")
            exit(1)
            
    except Exception as e:
        print(f"\n💥 Test runner failed: {e}")
        import traceback
        traceback.print_exc()
        exit(1)


if __name__ == "__main__":
    asyncio.run(main())