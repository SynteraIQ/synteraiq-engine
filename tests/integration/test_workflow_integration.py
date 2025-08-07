"""
Integration tests for workflow execution.

Tests the interaction between different components of the workflow engine.
"""
import pytest
import asyncio
from uuid import uuid4

from flow.framework.executor import execute_workflow, create_workflow
from flow.framework.step_agents import agent_registry
from flow.test_utils.mocks import MockStepAgent, MockApprovalAgent, MockValidationAgent


class TestWorkflowIntegration:
    """Integration tests for complete workflow execution."""
    
    @pytest.fixture(autouse=True)
    def setup_agents(self):
        """Setup mock agents before each test."""
        # Register mock agents
        agent_registry.register("mock_approval", MockApprovalAgent())
        agent_registry.register("mock_validation", MockValidationAgent())
        agent_registry.register("mock_step", MockStepAgent())
        
        yield
        
        # Cleanup would go here if needed
    
    @pytest.mark.asyncio
    async def test_simple_workflow_execution(self):
        """Test execution of a simple sequential workflow."""
        workflow_dict = {
            "name": "Simple Test Workflow",
            "steps": [
                {
                    "id": "validate",
                    "uses": "mock_validation",
                    "inputs": {"required_fields": ["amount", "department"]}
                },
                {
                    "id": "approve",
                    "uses": "mock_approval",
                    "inputs": {"approver": "manager@test.com"}
                }
            ],
            "groups": [
                {
                    "id": "main",
                    "steps": ["validate", "approve"],
                    "type": "sequential"
                }
            ],
            "flow": ["main"]
        }
        
        workflow = create_workflow(workflow_dict)
        context = {
            "amount": 50000,
            "department": "Engineering"
        }
        
        result = await execute_workflow(workflow, context)
        
        assert result["_execution"]["status"] == "completed"
        assert len(result["_execution"]["step_results"]) == 2
        assert all(r["status"] == "success" for r in result["_execution"]["step_results"])
    
    @pytest.mark.asyncio
    async def test_parallel_workflow_execution(self):
        """Test execution of a workflow with parallel steps."""
        workflow_dict = {
            "name": "Parallel Test Workflow",
            "steps": [
                {"id": "step1", "uses": "mock_step", "inputs": {}},
                {"id": "step2", "uses": "mock_step", "inputs": {}},
                {"id": "step3", "uses": "mock_step", "inputs": {}},
                {"id": "final", "uses": "mock_approval", "inputs": {"approver": "admin@test.com"}}
            ],
            "groups": [
                {
                    "id": "parallel_group",
                    "steps": ["step1", "step2", "step3"],
                    "type": "parallel"
                },
                {
                    "id": "final_group",
                    "steps": ["final"],
                    "type": "sequential"
                }
            ],
            "flow": ["parallel_group", "final_group"]
        }
        
        workflow = create_workflow(workflow_dict)
        context = {}
        
        import time
        start = time.time()
        result = await execute_workflow(workflow, context)
        duration = time.time() - start
        
        assert result["_execution"]["status"] == "completed"
        assert len(result["_execution"]["step_results"]) == 4
        
        # Verify parallel execution was faster than sequential would be
        # Each mock step has ~100ms delay, so parallel should be ~100ms, sequential ~300ms
        assert duration < 0.3  # Should complete in under 300ms
    
    @pytest.mark.asyncio
    async def test_workflow_with_validation_failure(self):
        """Test workflow handling validation failures."""
        workflow_dict = {
            "name": "Validation Failure Test",
            "steps": [
                {
                    "id": "validate",
                    "uses": "mock_validation",
                    "inputs": {"required_fields": ["amount", "department", "justification"]}
                },
                {
                    "id": "approve",
                    "uses": "mock_approval",
                    "inputs": {"approver": "manager@test.com"}
                }
            ],
            "groups": [
                {
                    "id": "main",
                    "steps": ["validate", "approve"],
                    "type": "sequential",
                    "stop_on_failure": True
                }
            ],
            "flow": ["main"]
        }
        
        workflow = create_workflow(workflow_dict)
        # Missing required field "justification"
        context = {
            "amount": 50000,
            "department": "Engineering"
        }
        
        result = await execute_workflow(workflow, context)
        
        # Validation should pass (returns is_valid: False) but workflow continues
        # since validation agent doesn't raise an error
        assert result["_execution"]["status"] == "completed"
        assert result["_execution"]["step_outputs"]["validate"]["is_valid"] is False
        assert len(result["_execution"]["step_outputs"]["validate"]["errors"]) > 0
    
    @pytest.mark.asyncio
    async def test_workflow_context_propagation(self):
        """Test that context is properly propagated through workflow steps."""
        workflow_dict = {
            "name": "Context Propagation Test",
            "steps": [
                {
                    "id": "step1",
                    "uses": "mock_step",
                    "inputs": {"config": {"output": {"added_field": "value1"}}}
                },
                {
                    "id": "step2",
                    "uses": "mock_step",
                    "inputs": {"config": {"output": {"another_field": "value2"}}}
                }
            ],
            "groups": [
                {
                    "id": "main",
                    "steps": ["step1", "step2"],
                    "type": "sequential"
                }
            ],
            "flow": ["main"]
        }
        
        workflow = create_workflow(workflow_dict)
        context = {"initial": "data"}
        
        result = await execute_workflow(workflow, context)
        
        assert result["_execution"]["status"] == "completed"
        assert result["initial"] == "data"  # Original context preserved
        assert "step_step1" in result  # Step outputs added to context
        assert "step_step2" in result


if __name__ == "__main__":
    pytest.main([__file__, "-v"])