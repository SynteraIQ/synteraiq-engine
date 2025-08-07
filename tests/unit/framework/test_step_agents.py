"""
Unit tests for step agents.
"""
import pytest
import asyncio
from flow.framework.step_agents import (
    Step, StepResult, BaseStepAgent,
    ApprovalAgent, LLMExtractionAgent, ValidationAgent,
    NotificationAgent, TransformAgent, DecisionAgent,
    AgentRegistry, agent_registry
)


class TestStep:
    """Test Step dataclass."""
    
    def test_step_creation(self):
        """Test creating a step."""
        step = Step(
            id="test-step",
            uses="approval",
            inputs={"approver": "test@example.com"}
        )
        
        assert step.id == "test-step"
        assert step.uses == "approval"
        assert step.inputs["approver"] == "test@example.com"
    
    def test_step_auto_name(self):
        """Test automatic name generation."""
        step = Step(
            id="test-step-id",
            uses="approval",
            inputs={}
        )
        
        assert step.name == "Test Step Id"
    
    def test_step_custom_name(self):
        """Test custom name."""
        step = Step(
            id="test-step",
            uses="approval",
            inputs={},
            name="Custom Step Name"
        )
        
        assert step.name == "Custom Step Name"


class TestStepResult:
    """Test StepResult dataclass."""
    
    def test_step_result_creation(self):
        """Test creating a step result."""
        result = StepResult(
            step_id="test-step",
            status="success",
            output={"data": "value"},
            duration_ms=150.5
        )
        
        assert result.step_id == "test-step"
        assert result.status == "success"
        assert result.output["data"] == "value"
        assert result.duration_ms == 150.5
        assert result.timestamp is not None
    
    def test_step_result_with_error(self):
        """Test step result with error."""
        result = StepResult(
            step_id="test-step",
            status="error",
            output={},
            error="Test error message"
        )
        
        assert result.status == "error"
        assert result.error == "Test error message"


class TestApprovalAgent:
    """Test ApprovalAgent."""
    
    @pytest.mark.asyncio
    async def test_approval_auto_approve(self):
        """Test approval with auto-approve."""
        agent = ApprovalAgent()
        step = Step(
            id="test-approval",
            uses="approval",
            inputs={
                "approver": "manager@example.com",
                "timeout_hours": 24,
                "auto_approve": True
            }
        )
        context = {}
        
        result = await agent.run(step, context)
        
        assert result.status == "success"
        assert result.output["approved"] is True
        assert result.output["approver"] == "manager@example.com"
        assert "Auto-approved" in result.output["comments"]
    
    @pytest.mark.asyncio
    async def test_approval_force_reject(self):
        """Test approval with forced rejection."""
        agent = ApprovalAgent()
        step = Step(
            id="test-approval",
            uses="approval",
            inputs={
                "approver": "manager@example.com",
                "force_reject": True
            }
        )
        context = {}
        
        result = await agent.run(step, context)
        
        assert result.status == "success"
        assert result.output["approved"] is False
        assert "Rejected" in result.output["comments"]


class TestLLMExtractionAgent:
    """Test LLMExtractionAgent."""
    
    @pytest.mark.asyncio
    async def test_llm_extraction(self):
        """Test LLM extraction."""
        agent = LLMExtractionAgent()
        step = Step(
            id="test-extraction",
            uses="llm_extract",
            inputs={
                "source_field": "description",
                "extract_fields": ["amount", "department"],
                "model": "gpt-4"
            }
        )
        context = {
            "description": "We need $250,000 for the Engineering department"
        }
        
        result = await agent.run(step, context)
        
        assert result.status == "success"
        assert "extracted_fields" in result.output
        assert "amount" in result.output["extracted_fields"]
        assert "department" in result.output["extracted_fields"]
        assert result.output["model_used"] == "gpt-4"
        assert "confidence_scores" in result.output


class TestValidationAgent:
    """Test ValidationAgent."""
    
    @pytest.mark.asyncio
    async def test_validation_success(self):
        """Test successful validation."""
        agent = ValidationAgent()
        step = Step(
            id="test-validation",
            uses="validation",
            inputs={
                "required_fields": ["amount", "department"],
                "rules": {
                    "amount": {"min": 1000, "max": 1000000}
                }
            }
        )
        context = {
            "amount": 50000,
            "department": "Engineering"
        }
        
        result = await agent.run(step, context)
        
        assert result.status == "success"
        assert result.output["is_valid"] is True
        assert len(result.output["errors"]) == 0
    
    @pytest.mark.asyncio
    async def test_validation_missing_field(self):
        """Test validation with missing required field."""
        agent = ValidationAgent()
        step = Step(
            id="test-validation",
            uses="validation",
            inputs={
                "required_fields": ["amount", "department"],
                "rules": {}
            }
        )
        context = {
            "amount": 50000
            # Missing department
        }
        
        result = await agent.run(step, context)
        
        assert result.status == "success"
        assert result.output["is_valid"] is False
        assert len(result.output["errors"]) > 0
        assert "department" in result.output["errors"][0]
    
    @pytest.mark.asyncio
    async def test_validation_rule_violation(self):
        """Test validation with rule violation."""
        agent = ValidationAgent()
        step = Step(
            id="test-validation",
            uses="validation",
            inputs={
                "required_fields": ["amount"],
                "rules": {
                    "amount": {"min": 1000, "max": 100000}
                }
            }
        )
        context = {
            "amount": 500  # Below minimum
        }
        
        result = await agent.run(step, context)
        
        assert result.status == "success"
        assert result.output["is_valid"] is False
        assert len(result.output["errors"]) > 0
        assert "below minimum" in result.output["errors"][0]


class TestNotificationAgent:
    """Test NotificationAgent."""
    
    @pytest.mark.asyncio
    async def test_notification_sending(self):
        """Test sending notifications."""
        agent = NotificationAgent()
        step = Step(
            id="test-notification",
            uses="notification",
            inputs={
                "template": "approval_complete",
                "recipients": ["user1@example.com", "user2@example.com"],
                "channel": "email"
            }
        )
        context = {}
        
        result = await agent.run(step, context)
        
        assert result.status == "success"
        assert result.output["notifications_sent"] == 2
        assert len(result.output["details"]) == 2
        assert result.output["template"] == "approval_complete"
        assert result.output["channel"] == "email"


class TestTransformAgent:
    """Test TransformAgent."""
    
    @pytest.mark.asyncio
    async def test_data_transformation(self):
        """Test data transformation."""
        agent = TransformAgent()
        step = Step(
            id="test-transform",
            uses="transform",
            inputs={
                "type": "json",
                "source_fields": ["amount", "department"],
                "target_format": {}
            }
        )
        context = {
            "amount": 50000,
            "department": "engineering"
        }
        
        result = await agent.run(step, context)
        
        assert result.status == "success"
        assert "transformed_data" in result.output
        assert "amount_transformed" in result.output["transformed_data"]
        assert result.output["transformed_data"]["amount_transformed"] == "50000"
        assert result.output["transformed_data"]["department_transformed"] == "ENGINEERING"


class TestDecisionAgent:
    """Test DecisionAgent."""
    
    @pytest.mark.asyncio
    async def test_decision_routing(self):
        """Test decision routing."""
        agent = DecisionAgent()
        step = Step(
            id="test-decision",
            uses="decision",
            inputs={
                "conditions": {
                    "high_value": {
                        "field": "amount",
                        "operator": "gt",
                        "value": 100000,
                        "route": "executive_approval"
                    }
                },
                "default_route": "standard_approval"
            }
        )
        
        # Test high value route
        context = {"amount": 150000}
        result = await agent.run(step, context)
        
        assert result.status == "success"
        assert result.output["decision"] == "executive_approval"
        assert result.output["condition_results"]["high_value"] is True
        
        # Test default route
        context = {"amount": 50000}
        result = await agent.run(step, context)
        
        assert result.status == "success"
        assert result.output["decision"] == "standard_approval"
        assert result.output["condition_results"]["high_value"] is False


class TestAgentRegistry:
    """Test AgentRegistry."""
    
    def test_registry_initialization(self):
        """Test registry initializes with default agents."""
        registry = AgentRegistry()
        
        assert registry.get("approval") is not None
        assert registry.get("llm_extract") is not None
        assert registry.get("validation") is not None
        assert registry.get("notification") is not None
        assert registry.get("transform") is not None
        assert registry.get("decision") is not None
    
    def test_registry_register_agent(self):
        """Test registering a custom agent."""
        registry = AgentRegistry()
        
        class CustomAgent(BaseStepAgent):
            async def execute(self, step, context):
                return {"custom": "result"}
        
        custom_agent = CustomAgent()
        registry.register("custom", custom_agent)
        
        assert registry.get("custom") is not None
        assert registry.get("custom") == custom_agent
    
    def test_registry_list_agents(self):
        """Test listing all registered agents."""
        registry = AgentRegistry()
        agents = registry.list_agents()
        
        assert "approval" in agents
        assert "llm_extract" in agents
        assert "validation" in agents
        assert len(agents) >= 6  # At least the default agents
    
    def test_registry_get_nonexistent(self):
        """Test getting non-existent agent returns None."""
        registry = AgentRegistry()
        agent = registry.get("nonexistent")
        
        assert agent is None


class TestGlobalRegistry:
    """Test the global agent_registry instance."""
    
    def test_global_registry_exists(self):
        """Test global registry is available."""
        assert agent_registry is not None
        assert isinstance(agent_registry, AgentRegistry)
    
    def test_global_registry_has_defaults(self):
        """Test global registry has default agents."""
        assert agent_registry.get("approval") is not None
        assert agent_registry.get("llm_extract") is not None
        assert agent_registry.get("validation") is not None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])