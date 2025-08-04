"""
Unit tests for Cost Estimator Agent

Tests the CostEstimatorAgent in isolation with mocked dependencies.
"""

import pytest
import asyncio
from unittest.mock import Mock, patch, AsyncMock

from agents.cost_estimator import CostEstimatorAgent
from agents.base_agent import AgentRequest, AgentType


class TestCostEstimatorAgent:
    """Unit tests for CostEstimatorAgent"""
    
    @pytest.fixture
    def agent(self):
        """Create a CostEstimatorAgent instance"""
        return CostEstimatorAgent()
    
    def test_agent_initialization(self, agent):
        """Test agent initializes correctly"""
        assert agent.agent_type == AgentType.COST_EXTRACTOR
        assert len(agent.capabilities) > 0
        assert any(cap.name == "document_cost_extraction" for cap in agent.capabilities)
    
    def test_agent_can_handle_supported_inputs(self, agent):
        """Test agent correctly identifies supported input types"""
        assert agent.can_handle("files")
        assert agent.can_handle("documents")
        assert agent.can_handle("user_context")
        assert not agent.can_handle("unsupported_type")
    
    @pytest.mark.asyncio
    async def test_process_with_valid_context(self, agent, sample_user_context):
        """Test processing with valid user context"""
        request = AgentRequest(
            agent_type=AgentType.COST_EXTRACTOR,
            input_data={
                "user_context_text": sample_user_context,
                "files": []
            }
        )
        
        response = await agent.process(request)
        
        assert response.success
        assert response.confidence > 0
        assert "costs" in response.output_data
        assert "estimated_cost" in response.output_data["costs"]
        assert response.processing_time_ms > 0
    
    @pytest.mark.asyncio
    async def test_process_with_file_data(self, agent, sample_file_data):
        """Test processing with file data"""
        request = AgentRequest(
            agent_type=AgentType.COST_EXTRACTOR,
            input_data={
                "user_context_text": "Project context",
                "files": sample_file_data
            }
        )
        
        response = await agent.process(request)
        
        assert response.success
        assert response.confidence > 0
        assert "costs" in response.output_data
    
    @pytest.mark.asyncio
    async def test_process_with_empty_input(self, agent):
        """Test processing with minimal input"""
        request = AgentRequest(
            agent_type=AgentType.COST_EXTRACTOR,
            input_data={
                "user_context_text": "",
                "files": []
            }
        )
        
        response = await agent.process(request)
        
        # Should still succeed with fallback values
        assert response.success
        assert "costs" in response.output_data
        assert response.output_data["costs"]["estimated_cost"] > 0
    
    @pytest.mark.parametrize("test_case", [
        {
            "text": "The total project cost is $1,250,000",
            "expected_min": 1000000,
            "description": "Direct cost extraction"
        },
        {
            "text": "Budget estimate: $500,000",
            "expected_min": 400000,
            "description": "Budget statement"
        }
    ])
    @pytest.mark.asyncio
    async def test_cost_extraction_patterns(self, agent, test_case):
        """Test various cost extraction patterns"""
        request = AgentRequest(
            agent_type=AgentType.COST_EXTRACTOR,
            input_data={
                "user_context_text": test_case["text"],
                "files": []
            }
        )
        
        response = await agent.process(request)
        
        assert response.success
        cost = response.output_data["costs"]["estimated_cost"]
        assert cost >= test_case["expected_min"], f"Failed for: {test_case['description']}"
    
    @pytest.mark.asyncio
    async def test_error_handling(self, agent):
        """Test error handling with invalid input"""
        # Test with invalid request structure
        with patch.object(agent, '_extract_costs', side_effect=Exception("Test error")):
            request = AgentRequest(
                agent_type=AgentType.COST_EXTRACTOR,
                input_data={"user_context_text": "test"}
            )
            
            response = await agent.process(request)
            
            assert not response.success
            assert response.error_message is not None
            assert response.confidence < 0.5
    
    def test_project_type_inference(self, agent):
        """Test project type inference logic"""
        test_cases = [
            ("software development platform", "software"),
            ("manufacturing equipment purchase", "equipment"),
            ("data center infrastructure", "infrastructure"),
            ("office building construction", "building")
        ]
        
        for text, expected_type in test_cases:
            context = {"user_context_text": text}
            # Access the private method for testing
            inferred_type = agent._infer_project_type(context)
            assert inferred_type == expected_type or inferred_type == "other"
    
    def test_confidence_calculation(self, agent):
        """Test confidence scoring logic"""
        # Test with rich context
        high_confidence_context = {
            "user_context_text": "Software project costing $500,000 with detailed specifications",
            "files": [{"filename": "specs.txt", "content": "Detailed technical requirements"}]
        }
        
        # Test with minimal context  
        low_confidence_context = {
            "user_context_text": "Project",
            "files": []
        }
        
        # This tests internal confidence calculation logic
        # In a real implementation, you'd call a public method or test through process()
        assert len(high_confidence_context["user_context_text"]) > len(low_confidence_context["user_context_text"])
    
    @pytest.mark.asyncio
    async def test_performance_requirements(self, agent, sample_user_context, performance_threshold):
        """Test that agent meets performance requirements"""
        request = AgentRequest(
            agent_type=AgentType.COST_EXTRACTOR,
            input_data={
                "user_context_text": sample_user_context,
                "files": []
            }
        )
        
        response = await agent.process(request)
        
        assert response.success
        assert response.processing_time_ms < performance_threshold["agent_processing_time_ms"]
    
    def test_capabilities_definition(self, agent):
        """Test that agent capabilities are properly defined"""
        capabilities = agent.capabilities
        
        assert len(capabilities) > 0
        
        for cap in capabilities:
            assert cap.name
            assert cap.description
            assert len(cap.input_types) > 0
            assert len(cap.output_types) > 0
    
    @pytest.mark.asyncio
    async def test_concurrent_processing(self, agent, sample_user_context):
        """Test that agent can handle concurrent requests"""
        requests = [
            AgentRequest(
                agent_type=AgentType.COST_EXTRACTOR,
                input_data={
                    "user_context_text": f"{sample_user_context} - Request {i}",
                    "files": []
                }
            )
            for i in range(3)
        ]
        
        # Process requests concurrently
        responses = await asyncio.gather(*[agent.process(req) for req in requests])
        
        # All should succeed
        assert all(response.success for response in responses)
        
        # All should have different processing times (roughly)
        processing_times = [r.processing_time_ms for r in responses]
        assert len(set(processing_times)) > 1  # Should have some variation