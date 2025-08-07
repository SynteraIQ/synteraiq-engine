"""
Unit tests for workflow executor.
"""
import pytest
import asyncio
from flow.framework.executor import (
    StepGroup, WorkflowDefinition, execute_workflow,
    _execute_parallel_group, _execute_sequential_group,
    _execute_step, create_workflow
)
from flow.framework.step_agents import Step, StepResult, BaseStepAgent, agent_registry


class MockSuccessAgent(BaseStepAgent):
    """Mock agent that always succeeds."""
    
    async def execute(self, step: Step, context: dict) -> dict:
        """Always return success."""
        await asyncio.sleep(0.01)  # Simulate work
        return {"result": f"Success for {step.id}"}


class MockFailureAgent(BaseStepAgent):
    """Mock agent that always fails."""
    
    async def execute(self, step: Step, context: dict) -> dict:
        """Always raise an error."""
        raise Exception(f"Mock failure for {step.id}")


class TestStepGroup:
    """Test StepGroup functionality."""
    
    def test_step_group_properties(self):
        """Test StepGroup properties."""
        steps = [
            Step(id="step1", uses="mock", inputs={}),
            Step(id="step2", uses="mock", inputs={})
        ]
        
        # Test parallel group
        parallel_group = StepGroup(
            id="test-parallel",
            steps=steps,
            type="parallel",
            name="Test Parallel Group"
        )
        assert parallel_group.is_parallel is True
        assert parallel_group.is_sequential is False
        
        # Test sequential group
        seq_group = StepGroup(
            id="test-sequential",
            steps=steps,
            type="sequential",
            name="Test Sequential Group"
        )
        assert seq_group.is_parallel is False
        assert seq_group.is_sequential is True


class TestWorkflowDefinition:
    """Test WorkflowDefinition functionality."""
    
    def test_workflow_definition_creation(self):
        """Test creating a workflow definition."""
        steps = [
            Step(id="step1", uses="mock", inputs={}),
            Step(id="step2", uses="mock", inputs={}),
            Step(id="step3", uses="mock", inputs={})
        ]
        
        groups = [
            {"id": "group1", "steps": ["step1", "step2"], "type": "parallel"},
            {"id": "group2", "steps": ["step3"], "type": "sequential"}
        ]
        
        workflow = WorkflowDefinition(
            steps=steps,
            groups=groups,
            flow=["group1", "group2"],
            name="Test Workflow"
        )
        
        assert workflow.name == "Test Workflow"
        assert len(workflow.steps) == 3
        assert len(workflow.groups) == 2
        assert len(workflow.flow) == 2
    
    def test_get_execution_plan(self):
        """Test generating execution plan."""
        steps = [
            Step(id="step1", uses="mock", inputs={}),
            Step(id="step2", uses="mock", inputs={}),
            Step(id="step3", uses="mock", inputs={})
        ]
        
        groups = [
            {
                "id": "parallel-group",
                "steps": ["step1", "step2"],
                "type": "parallel",
                "name": "Parallel Steps"
            },
            {
                "id": "sequential-group",
                "steps": ["step3"],
                "type": "sequential",
                "name": "Sequential Step"
            }
        ]
        
        workflow = WorkflowDefinition(
            steps=steps,
            groups=groups,
            flow=["parallel-group", "sequential-group"]
        )
        
        plan = workflow.get_execution_plan()
        
        assert len(plan) == 2
        assert plan[0].id == "parallel-group"
        assert plan[0].is_parallel is True
        assert len(plan[0].steps) == 2
        assert plan[1].id == "sequential-group"
        assert plan[1].is_sequential is True
        assert len(plan[1].steps) == 1


class TestExecutor:
    """Test executor functions."""
    
    @pytest.mark.asyncio
    async def test_execute_step_success(self):
        """Test executing a successful step."""
        # Register mock agent
        agent_registry.register("mock-success", MockSuccessAgent())
        
        step = Step(id="test-step", uses="mock-success", inputs={})
        context = {}
        
        result = await _execute_step(step, context)
        
        assert result.step_id == "test-step"
        assert result.status == "success"
        assert "result" in result.output
    
    @pytest.mark.asyncio
    async def test_execute_step_failure(self):
        """Test executing a failing step."""
        # Register mock agent
        agent_registry.register("mock-failure", MockFailureAgent())
        
        step = Step(id="test-step", uses="mock-failure", inputs={})
        context = {}
        
        result = await _execute_step(step, context)
        
        assert result.step_id == "test-step"
        assert result.status == "error"
        assert result.error is not None
    
    @pytest.mark.asyncio
    async def test_execute_parallel_group(self):
        """Test parallel group execution."""
        # Register mock agent
        agent_registry.register("mock-success", MockSuccessAgent())
        
        steps = [
            Step(id="parallel-1", uses="mock-success", inputs={}),
            Step(id="parallel-2", uses="mock-success", inputs={}),
            Step(id="parallel-3", uses="mock-success", inputs={})
        ]
        
        group = StepGroup(
            id="test-parallel",
            steps=steps,
            type="parallel"
        )
        
        context = {}
        results = await _execute_parallel_group(group, context)
        
        assert len(results) == 3
        assert all(r.status == "success" for r in results)
    
    @pytest.mark.asyncio
    async def test_execute_sequential_group(self):
        """Test sequential group execution."""
        # Register mock agent
        agent_registry.register("mock-success", MockSuccessAgent())
        
        steps = [
            Step(id="seq-1", uses="mock-success", inputs={}),
            Step(id="seq-2", uses="mock-success", inputs={}),
            Step(id="seq-3", uses="mock-success", inputs={})
        ]
        
        group = StepGroup(
            id="test-sequential",
            steps=steps,
            type="sequential"
        )
        
        context = {}
        results = await _execute_sequential_group(group, context)
        
        assert len(results) == 3
        assert all(r.status == "success" for r in results)
    
    @pytest.mark.asyncio
    async def test_execute_sequential_group_stop_on_failure(self):
        """Test sequential group stops on failure."""
        # Register mock agents
        agent_registry.register("mock-success", MockSuccessAgent())
        agent_registry.register("mock-failure", MockFailureAgent())
        
        steps = [
            Step(id="seq-1", uses="mock-success", inputs={}),
            Step(id="seq-2", uses="mock-failure", inputs={}),
            Step(id="seq-3", uses="mock-success", inputs={})  # Should not execute
        ]
        
        group = StepGroup(
            id="test-sequential",
            steps=steps,
            type="sequential",
            stop_on_failure=True
        )
        
        context = {}
        results = await _execute_sequential_group(group, context)
        
        assert len(results) == 2  # Only first two steps executed
        assert results[0].status == "success"
        assert results[1].status == "error"
    
    @pytest.mark.asyncio
    async def test_execute_workflow_complete(self):
        """Test complete workflow execution."""
        # Register mock agent
        agent_registry.register("mock-success", MockSuccessAgent())
        
        workflow_dict = {
            "name": "Test Workflow",
            "steps": [
                {"id": "step1", "uses": "mock-success", "inputs": {}},
                {"id": "step2", "uses": "mock-success", "inputs": {}},
                {"id": "step3", "uses": "mock-success", "inputs": {}}
            ],
            "groups": [
                {
                    "id": "parallel-group",
                    "steps": ["step1", "step2"],
                    "type": "parallel"
                },
                {
                    "id": "sequential-group",
                    "steps": ["step3"],
                    "type": "sequential"
                }
            ],
            "flow": ["parallel-group", "sequential-group"]
        }
        
        workflow = create_workflow(workflow_dict)
        context = {"initial": "data"}
        
        result = await execute_workflow(workflow, context)
        
        assert result["_execution"]["status"] == "completed"
        assert len(result["_execution"]["step_results"]) == 3
        assert all(
            r["status"] == "success" 
            for r in result["_execution"]["step_results"]
        )
        assert result["initial"] == "data"  # Original context preserved
    
    @pytest.mark.asyncio
    async def test_execute_workflow_with_failure(self):
        """Test workflow execution with failure."""
        # Register mock agents
        agent_registry.register("mock-success", MockSuccessAgent())
        agent_registry.register("mock-failure", MockFailureAgent())
        
        workflow_dict = {
            "name": "Test Workflow with Failure",
            "steps": [
                {"id": "step1", "uses": "mock-success", "inputs": {}},
                {"id": "step2", "uses": "mock-failure", "inputs": {}},
                {"id": "step3", "uses": "mock-success", "inputs": {}}
            ],
            "groups": [
                {
                    "id": "group1",
                    "steps": ["step1"],
                    "type": "sequential"
                },
                {
                    "id": "group2",
                    "steps": ["step2"],
                    "type": "sequential",
                    "stop_on_failure": True
                },
                {
                    "id": "group3",
                    "steps": ["step3"],
                    "type": "sequential"
                }
            ],
            "flow": ["group1", "group2", "group3"]
        }
        
        workflow = create_workflow(workflow_dict)
        context = {}
        
        result = await execute_workflow(workflow, context)
        
        assert result["_execution"]["status"] == "failed"
        assert len(result["_execution"]["errors"]) > 0
        # Only first two groups executed due to stop_on_failure
        assert len(result["_execution"]["step_results"]) == 2


class TestCreateWorkflow:
    """Test create_workflow helper function."""
    
    def test_create_workflow_from_dict(self):
        """Test creating workflow from dictionary."""
        workflow_dict = {
            "name": "Created Workflow",
            "steps": [
                {"id": "s1", "uses": "agent1", "inputs": {"key": "value"}},
                {"id": "s2", "uses": "agent2", "name": "Step Two"}
            ],
            "groups": [
                {"id": "g1", "steps": ["s1", "s2"], "type": "parallel"}
            ],
            "flow": ["g1"]
        }
        
        workflow = create_workflow(workflow_dict)
        
        assert workflow.name == "Created Workflow"
        assert len(workflow.steps) == 2
        assert workflow.steps[0].id == "s1"
        assert workflow.steps[0].uses == "agent1"
        assert workflow.steps[0].inputs["key"] == "value"
        assert workflow.steps[1].name == "Step Two"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])