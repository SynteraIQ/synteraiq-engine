"""
Unit tests for workflow orchestrator with Temporal.
"""
import pytest
from unittest.mock import Mock, AsyncMock, patch
from uuid import uuid4
from flow.orchestrator.workflow_orchestrator import WorkflowAgent


class TestWorkflowAgent:
    """Test WorkflowAgent with Temporal decorators."""
    
    @pytest.mark.asyncio
    async def test_workflow_agent_initialization(self):
        """Test WorkflowAgent can be initialized."""
        agent = WorkflowAgent()
        assert agent is not None
    
    @pytest.mark.asyncio
    async def test_run_step_group_parallel(self):
        """Test running a parallel step group."""
        agent = WorkflowAgent()
        
        group = {
            "type": "parallel",
            "steps": [
                {"id": "step1", "name": "Step 1"},
                {"id": "step2", "name": "Step 2"}
            ]
        }
        
        context = {
            "workflow_run_id": str(uuid4()),
            "inputs": {},
            "outputs": {}
        }
        
        # Mock the execute_step method
        with patch.object(agent, 'execute_step', new_callable=AsyncMock) as mock_execute:
            mock_execute.return_value = {"status": "success", "output": {}}
            
            results = await agent.run_step_group(group, context)
            
            assert len(results) == 2
            assert mock_execute.call_count == 2
    
    @pytest.mark.asyncio
    async def test_run_step_group_sequential(self):
        """Test running a sequential step group."""
        agent = WorkflowAgent()
        
        group = {
            "type": "sequential",
            "steps": [
                {"id": "step1", "name": "Step 1"},
                {"id": "step2", "name": "Step 2"},
                {"id": "step3", "name": "Step 3"}
            ]
        }
        
        context = {
            "workflow_run_id": str(uuid4()),
            "inputs": {},
            "outputs": {}
        }
        
        # Mock the execute_step method
        with patch.object(agent, 'execute_step', new_callable=AsyncMock) as mock_execute:
            mock_execute.return_value = {"status": "success", "output": {}}
            
            results = await agent.run_step_group(group, context)
            
            assert len(results) == 3
            assert mock_execute.call_count == 3
    
    @pytest.mark.asyncio
    async def test_execute_step(self):
        """Test executing a single step."""
        agent = WorkflowAgent()
        
        step = {
            "id": "test-step",
            "name": "Test Step",
            "type": "approval",
            "config": {
                "approver": "manager@example.com"
            }
        }
        
        context = {
            "workflow_run_id": str(uuid4()),
            "step_id": "test-step",
            "inputs": {"amount": 50000}
        }
        
        # Since execute_step uses mock functions, it should return mock data
        result = await agent.execute_step(step, context)
        
        assert result is not None
        assert "status" in result
        assert "output" in result
    
    @pytest.mark.asyncio
    async def test_run_workflow(self):
        """Test running a complete workflow."""
        agent = WorkflowAgent()
        
        workflow_run_id = str(uuid4())
        
        # Test with mock data
        result = await agent.run(workflow_run_id)
        
        assert result is not None
        assert "status" in result
        assert result["status"] in ["completed", "failed", "error"]
    
    @pytest.mark.asyncio
    async def test_workflow_with_error_handling(self):
        """Test workflow handles errors gracefully."""
        agent = WorkflowAgent()
        
        group = {
            "type": "sequential",
            "steps": [
                {"id": "step1", "name": "Step 1"},
                {"id": "error-step", "name": "Error Step"}
            ]
        }
        
        context = {
            "workflow_run_id": str(uuid4()),
            "inputs": {},
            "outputs": {}
        }
        
        # Mock execute_step to raise an error on second call
        with patch.object(agent, 'execute_step', new_callable=AsyncMock) as mock_execute:
            mock_execute.side_effect = [
                {"status": "success", "output": {}},
                Exception("Step failed")
            ]
            
            with pytest.raises(Exception) as exc_info:
                await agent.run_step_group(group, context)
            
            assert "Step failed" in str(exc_info.value)


class TestWorkflowOrchestration:
    """Test workflow orchestration patterns."""
    
    @pytest.mark.asyncio
    async def test_conditional_execution(self):
        """Test conditional step execution based on context."""
        agent = WorkflowAgent()
        
        # Step that should only execute if amount > 100000
        step = {
            "id": "conditional-step",
            "name": "Conditional Step",
            "condition": "amount > 100000"
        }
        
        # Context with high amount
        high_context = {
            "workflow_run_id": str(uuid4()),
            "inputs": {"amount": 150000}
        }
        
        # Context with low amount
        low_context = {
            "workflow_run_id": str(uuid4()),
            "inputs": {"amount": 50000}
        }
        
        # This tests the conceptual flow - actual implementation would need
        # condition evaluation logic
        high_result = await agent.execute_step(step, high_context)
        low_result = await agent.execute_step(step, low_context)
        
        assert high_result is not None
        assert low_result is not None
    
    @pytest.mark.asyncio
    async def test_parallel_execution_timing(self):
        """Test that parallel execution is faster than sequential."""
        import time
        
        agent = WorkflowAgent()
        
        # Create steps that simulate work
        steps = [
            {"id": f"step{i}", "name": f"Step {i}"}
            for i in range(3)
        ]
        
        context = {
            "workflow_run_id": str(uuid4()),
            "inputs": {},
            "outputs": {}
        }
        
        # Mock execute_step with delay
        async def mock_execute_with_delay(step, ctx):
            await asyncio.sleep(0.1)  # Simulate work
            return {"status": "success", "output": {}}
        
        with patch.object(agent, 'execute_step', side_effect=mock_execute_with_delay):
            # Test parallel execution
            parallel_group = {"type": "parallel", "steps": steps}
            start = time.time()
            await agent.run_step_group(parallel_group, context)
            parallel_time = time.time() - start
            
            # Test sequential execution
            sequential_group = {"type": "sequential", "steps": steps}
            start = time.time()
            await agent.run_step_group(sequential_group, context)
            sequential_time = time.time() - start
            
            # Parallel should be faster than sequential
            # (approximately 0.1s vs 0.3s in this case)
            assert parallel_time < sequential_time


class TestMockFunctions:
    """Test the mock functions used in orchestrator."""
    
    @pytest.mark.asyncio
    async def test_load_workflow_run(self):
        """Test mock load_workflow_run function."""
        from flow.orchestrator.workflow_orchestrator import load_workflow_run
        
        workflow_run_id = str(uuid4())
        result = await load_workflow_run(workflow_run_id)
        
        assert result is not None
        assert "workflow_id" in result
        assert "status" in result
        assert result["status"] == "pending"
    
    @pytest.mark.asyncio
    async def test_save_step_run_status(self):
        """Test mock save_step_run_status function."""
        from flow.orchestrator.workflow_orchestrator import save_step_run_status
        
        workflow_run_id = str(uuid4())
        step_id = "test-step"
        status = "completed"
        output = {"result": "success"}
        
        result = await save_step_run_status(workflow_run_id, step_id, status, output)
        
        assert result is True


if __name__ == "__main__":
    # Need to import asyncio for the timing test
    import asyncio
    pytest.main([__file__, "-v"])