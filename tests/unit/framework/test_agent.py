"""
Unit tests for agent base classes.
"""
import pytest
import asyncio
from uuid import uuid4
from flow.framework.agent import (
    AgentContext, AgentType, AgentResult, BaseAgent,
    StepAgent, FlowAgent, DecisionAgent, TransformAgent, ValidationAgent
)


class TestAgentContext:
    """Test AgentContext functionality."""
    
    def test_agent_context_initialization(self):
        """Test AgentContext creates with required fields."""
        context = AgentContext(
            workflow_run_id=uuid4(),
            step_id="test-step",
            inputs={"key": "value"},
            context={"data": "test"}
        )
        assert context.workflow_run_id is not None
        assert context.step_id == "test-step"
        assert context.inputs["key"] == "value"
        assert context.context["data"] == "test"
    
    def test_add_execution_record(self):
        """Test adding execution records."""
        context = AgentContext(workflow_run_id=uuid4())
        context.add_execution_record("test-agent", {"result": "success"}, 100.5)
        
        assert len(context.execution_history) == 1
        assert context.execution_history[0]["agent"] == "test-agent"
        assert context.execution_history[0]["duration_ms"] == 100.5
    
    def test_add_error(self):
        """Test adding errors to context."""
        context = AgentContext(workflow_run_id=uuid4())
        context.add_error("Test error message")
        
        assert len(context.errors) == 1
        assert context.errors[0] == "Test error message"
    
    def test_get_input_with_default(self):
        """Test getting input with default value."""
        context = AgentContext(
            workflow_run_id=uuid4(),
            inputs={"existing": "value"}
        )
        
        assert context.get_input("existing") == "value"
        assert context.get_input("missing", "default") == "default"
    
    def test_set_output(self):
        """Test setting output in context."""
        context = AgentContext(workflow_run_id=uuid4())
        context.set_output("result", "success")
        
        assert context.context["result"] == "success"
    
    def test_merge_context(self):
        """Test merging additional context."""
        context = AgentContext(
            workflow_run_id=uuid4(),
            context={"existing": "data"}
        )
        context.merge_context({"new": "data", "existing": "updated"})
        
        assert context.context["new"] == "data"
        assert context.context["existing"] == "updated"


class MockStepAgent(StepAgent):
    """Mock step agent for testing."""
    
    async def perform_step(self, context: AgentContext) -> AgentResult:
        """Mock step implementation."""
        return AgentResult(
            success=True,
            data={"mock": "result"}
        )


class TestStepAgent:
    """Test StepAgent functionality."""
    
    @pytest.mark.asyncio
    async def test_step_agent_execution(self):
        """Test step agent executes successfully."""
        agent = MockStepAgent("test-agent", "test-step-id")
        context = AgentContext(workflow_run_id=uuid4())
        
        result = await agent.run(context)
        
        assert result.success is True
        assert result.data["mock"] == "result"
        assert context.step_id == "test-step-id"
        assert len(context.execution_history) == 1


class TestFlowAgent:
    """Test FlowAgent functionality."""
    
    @pytest.mark.asyncio
    async def test_flow_agent_with_steps(self):
        """Test flow agent runs multiple steps."""
        flow = FlowAgent("test-flow")
        flow.add_step(MockStepAgent("step1", "step-1"))
        flow.add_step(MockStepAgent("step2", "step-2"))
        
        context = AgentContext(workflow_run_id=uuid4())
        result = await flow.run(context)
        
        assert result.success is True
        assert len(context.execution_history) == 3  # Flow + 2 steps


class MockDecisionAgent(DecisionAgent):
    """Mock decision agent for testing."""
    
    async def evaluate(self, context: AgentContext) -> str:
        """Mock evaluation."""
        if context.get_input("amount", 0) > 1000000:
            return "high-value-path"
        return "standard-path"


class TestDecisionAgent:
    """Test DecisionAgent functionality."""
    
    @pytest.mark.asyncio
    async def test_decision_agent_routing(self):
        """Test decision agent makes routing decision."""
        agent = MockDecisionAgent("test-decision")
        
        # Test high value path
        context = AgentContext(
            workflow_run_id=uuid4(),
            inputs={"amount": 2000000}
        )
        result = await agent.run(context)
        
        assert result.success is True
        assert result.next_step == "high-value-path"
        
        # Test standard path
        context = AgentContext(
            workflow_run_id=uuid4(),
            inputs={"amount": 500000}
        )
        result = await agent.run(context)
        
        assert result.success is True
        assert result.next_step == "standard-path"


class MockTransformAgent(TransformAgent):
    """Mock transform agent for testing."""
    
    async def transform(self, context: AgentContext) -> dict:
        """Mock transformation."""
        return {
            "transformed_data": str(context.get_input("data", "")).upper()
        }


class TestTransformAgent:
    """Test TransformAgent functionality."""
    
    @pytest.mark.asyncio
    async def test_transform_agent(self):
        """Test transform agent modifies data."""
        agent = MockTransformAgent("test-transform")
        context = AgentContext(
            workflow_run_id=uuid4(),
            inputs={"data": "test"}
        )
        
        result = await agent.run(context)
        
        assert result.success is True
        assert result.data["transformed_data"] == "TEST"
        assert context.context["transformed_data"] == "TEST"


class MockValidationAgent(ValidationAgent):
    """Mock validation agent for testing."""
    
    async def validate(self, context: AgentContext) -> list:
        """Mock validation."""
        results = []
        
        # Check required field
        if not context.get_input("required_field"):
            results.append({"field": "required_field", "valid": False, "error": "Missing required field"})
        else:
            results.append({"field": "required_field", "valid": True})
        
        return results


class TestValidationAgent:
    """Test ValidationAgent functionality."""
    
    @pytest.mark.asyncio
    async def test_validation_agent_success(self):
        """Test validation agent with valid data."""
        agent = MockValidationAgent("test-validation")
        context = AgentContext(
            workflow_run_id=uuid4(),
            inputs={"required_field": "present"}
        )
        
        result = await agent.run(context)
        
        assert result.success is True
        assert result.data["validation_results"][0]["valid"] is True
    
    @pytest.mark.asyncio
    async def test_validation_agent_failure(self):
        """Test validation agent with invalid data."""
        agent = MockValidationAgent("test-validation")
        context = AgentContext(
            workflow_run_id=uuid4(),
            inputs={}
        )
        
        result = await agent.run(context)
        
        assert result.success is False
        assert result.error == "Validation failed"
        assert result.data["validation_results"][0]["valid"] is False


if __name__ == "__main__":
    pytest.main([__file__, "-v"])