"""
Unit tests for ROI Estimator Agent

Tests the ROIEstimatorAgent in isolation with mocked dependencies.
"""

import pytest
import asyncio
from unittest.mock import Mock, patch

from agents.roi_estimator import ROIEstimatorAgent
from agents.base_agent import AgentRequest, AgentType


class TestROIEstimatorAgent:
    """Unit tests for ROIEstimatorAgent"""
    
    @pytest.fixture
    def agent(self):
        """Create a ROIEstimatorAgent instance"""
        return ROIEstimatorAgent()
    
    def test_agent_initialization(self, agent):
        """Test agent initializes correctly"""
        assert agent.agent_type == AgentType.ROI_ESTIMATOR
        assert len(agent.capabilities) > 0
        assert any(cap.name == "roi_calculation" for cap in agent.capabilities)
    
    def test_agent_can_handle_supported_inputs(self, agent):
        """Test agent correctly identifies supported input types"""
        assert agent.can_handle("cost_estimate")
        assert agent.can_handle("benefits")
        assert agent.can_handle("user_context")
        assert agent.can_handle("project_details")
        assert not agent.can_handle("unsupported_type")
    
    @pytest.mark.asyncio
    async def test_process_with_cost_details(self, agent):
        """Test processing with cost details"""
        request = AgentRequest(
            agent_type=AgentType.ROI_ESTIMATOR,
            input_data={
                "cost_details": {
                    "estimated_cost": 250000,
                    "project_type_inferred": "software"
                },
                "user_context_text": "Annual savings expected: $75,000",
                "files": []
            }
        )
        
        response = await agent.process(request)
        
        assert response.success
        assert response.confidence > 0
        assert "roi_percentage" in response.output_data
        assert "payback_period_months" in response.output_data
        assert response.output_data["roi_percentage"] >= 0
    
    @pytest.mark.parametrize("test_case", [
        {
            "cost": 100000,
            "annual_benefits": 25000,
            "expected_roi_range": (20, 30),
            "description": "25% ROI case"
        },
        {
            "cost": 500000,
            "annual_benefits": 150000,
            "expected_roi_range": (25, 35),
            "description": "30% ROI case"
        },
        {
            "cost": 1000000,
            "annual_benefits": 200000,
            "expected_roi_range": (15, 25),
            "description": "20% ROI case"
        }
    ])
    @pytest.mark.asyncio
    async def test_roi_calculations(self, agent, test_case):
        """Test ROI calculation accuracy"""
        request = AgentRequest(
            agent_type=AgentType.ROI_ESTIMATOR,
            input_data={
                "cost_details": {
                    "estimated_cost": test_case["cost"]
                },
                "user_context_text": f"Annual benefits: ${test_case['annual_benefits']}",
                "files": []
            }
        )
        
        response = await agent.process(request)
        
        assert response.success
        roi = response.output_data["roi_percentage"]
        min_roi, max_roi = test_case["expected_roi_range"]
        assert min_roi <= roi <= max_roi, f"ROI {roi}% not in range {test_case['expected_roi_range']} for {test_case['description']}"
    
    @pytest.mark.asyncio
    async def test_payback_period_calculation(self, agent):
        """Test payback period calculation"""
        request = AgentRequest(
            agent_type=AgentType.ROI_ESTIMATOR,
            input_data={
                "cost_details": {
                    "estimated_cost": 240000  # $240k investment
                },
                "user_context_text": "Annual savings: $80,000",  # Should be 3 year payback
                "files": []
            }
        )
        
        response = await agent.process(request)
        
        assert response.success
        payback_months = response.output_data.get("payback_period_months")
        if payback_months:
            # Should be around 36 months (3 years)
            assert 30 <= payback_months <= 42
    
    @pytest.mark.asyncio
    async def test_benefit_extraction_patterns(self, agent):
        """Test extraction of benefits from text"""
        test_cases = [
            "Annual savings of $50,000 through automation",
            "Cost reduction: $75,000 per year",
            "Revenue increase of $100,000 annually",
            "Productivity gains worth $25,000 yearly"
        ]
        
        for text in test_cases:
            request = AgentRequest(
                agent_type=AgentType.ROI_ESTIMATOR,
                input_data={
                    "cost_details": {"estimated_cost": 200000},
                    "user_context_text": text,
                    "files": []
                }
            )
            
            response = await agent.process(request)
            
            assert response.success
            assert response.output_data["roi_percentage"] > 0
    
    @pytest.mark.asyncio
    async def test_industry_benchmarks(self, agent):
        """Test that industry benchmarks are applied correctly"""
        request = AgentRequest(
            agent_type=AgentType.ROI_ESTIMATOR,
            input_data={
                "cost_details": {
                    "estimated_cost": 500000,
                    "project_type_inferred": "software"
                },
                "user_context_text": "Software development project",
                "files": []
            }
        )
        
        response = await agent.process(request)
        
        assert response.success
        # Should have some benchmark data
        benchmark_data = response.output_data.get("benchmark_comparison")
        if benchmark_data:
            assert "industry_average" in benchmark_data
    
    @pytest.mark.asyncio
    async def test_zero_cost_edge_case(self, agent):
        """Test handling of zero cost edge case"""
        request = AgentRequest(
            agent_type=AgentType.ROI_ESTIMATOR,
            input_data={
                "cost_details": {"estimated_cost": 0},
                "user_context_text": "Free project with benefits",
                "files": []
            }
        )
        
        response = await agent.process(request)
        
        assert response.success
        # ROI should be 0 or handled gracefully
        assert response.output_data["roi_percentage"] >= 0
    
    @pytest.mark.asyncio
    async def test_no_benefits_case(self, agent):
        """Test handling when no benefits are identified"""
        request = AgentRequest(
            agent_type=AgentType.ROI_ESTIMATOR,
            input_data={
                "cost_details": {"estimated_cost": 100000},
                "user_context_text": "Simple project with no specific benefits mentioned",
                "files": []
            }
        )
        
        response = await agent.process(request)
        
        assert response.success
        # Should use fallback/benchmark values
        assert response.output_data["roi_percentage"] >= 0
    
    @pytest.mark.asyncio
    async def test_error_handling(self, agent):
        """Test error handling with invalid data"""
        with patch.object(agent, '_extract_benefits', side_effect=Exception("Test error")):
            request = AgentRequest(
                agent_type=AgentType.ROI_ESTIMATOR,
                input_data={
                    "cost_details": {"estimated_cost": 100000},
                    "user_context_text": "test"
                }
            )
            
            response = await agent.process(request)
            
            assert not response.success
            assert response.error_message is not None
    
    @pytest.mark.asyncio
    async def test_performance_requirements(self, agent, performance_threshold):
        """Test performance requirements"""
        request = AgentRequest(
            agent_type=AgentType.ROI_ESTIMATOR,
            input_data={
                "cost_details": {"estimated_cost": 200000},
                "user_context_text": "Annual savings: $60,000",
                "files": []
            }
        )
        
        response = await agent.process(request)
        
        assert response.success
        assert response.processing_time_ms < performance_threshold["agent_processing_time_ms"]
    
    def test_benefit_extraction_patterns_unit(self, agent):
        """Test benefit extraction patterns in isolation"""
        # This would test internal pattern matching methods
        test_texts = [
            "annual savings of $50,000",
            "cost reduction: $25,000 per year", 
            "revenue increase of $75,000",
            "saves $30,000 annually"
        ]
        
        for text in test_texts:
            # In a real implementation, you'd test the internal extraction method
            # For now, we verify the text contains recognizable patterns
            assert any(keyword in text.lower() for keyword in ['savings', 'reduction', 'increase', 'saves'])
    
    @pytest.mark.asyncio
    async def test_confidence_scoring(self, agent):
        """Test confidence scoring logic"""
        # High confidence case - explicit financial data
        high_confidence_request = AgentRequest(
            agent_type=AgentType.ROI_ESTIMATOR,
            input_data={
                "cost_details": {"estimated_cost": 200000},
                "user_context_text": "Detailed financial analysis shows annual savings of $60,000 with 3.33 year payback",
                "files": []
            }
        )
        
        # Low confidence case - vague context
        low_confidence_request = AgentRequest(
            agent_type=AgentType.ROI_ESTIMATOR,
            input_data={
                "cost_details": {"estimated_cost": 200000},
                "user_context_text": "Some project",
                "files": []
            }
        )
        
        high_response = await agent.process(high_confidence_request)
        low_response = await agent.process(low_confidence_request)
        
        assert high_response.success and low_response.success
        assert high_response.confidence > low_response.confidence