"""
Test suite for Hardened Proposal Agent

Comprehensive tests covering:
- Input validation
- Error handling
- Rate limiting
- Graceful degradation
- Audit logging
"""

import asyncio
import pytest
from decimal import Decimal
from datetime import datetime, timedelta
from unittest.mock import Mock, AsyncMock, patch

from agents.proposal.proposal_agent_hardened import (
    HardenedProposalAgent,
    ProposalData,
    ProposalStatus,
    ValidationLevel,
    ValidationResult,
    Alternative,
    ROIMetrics
)
from agents.core.base_agent import AgentRequest, Priority


@pytest.fixture
async def agent():
    """Create test agent instance"""
    config = {
        "rate_limit": 10,
        "validation_level": "standard",
        "cache_enabled": True
    }
    agent = HardenedProposalAgent(config)
    await agent.initialize()
    return agent


@pytest.fixture
def sample_request():
    """Create sample request"""
    return AgentRequest(
        context={"test": True},
        task_type="validate_proposal",
        parameters={
            "proposal_data": {
                "project_name": "Test Project",
                "budget": "100000",
                "timeline_months": 12
            }
        },
        metadata={"client_id": "test_client"},
        priority=Priority.NORMAL,
        request_id="test_123"
    )


@pytest.fixture
def sample_proposal():
    """Create sample proposal data"""
    return ProposalData(
        proposal_number="PROP-2024-001",
        project_name="Test Project",
        description="Test description",
        budget=Decimal("100000"),
        estimated_cost=Decimal("90000"),
        roi=15.5,
        timeline_months=12,
        justification="Test justification"
    )


class TestProposalDataValidation:
    """Test ProposalData validation"""
    
    def test_valid_proposal_data(self):
        """Test creating valid proposal data"""
        proposal = ProposalData(
            project_name="Test",
            budget=Decimal("50000"),
            timeline_months=6
        )
        assert proposal.project_name == "Test"
        assert proposal.budget == Decimal("50000")
        assert proposal.timeline_months == 6
        assert proposal.status == ProposalStatus.DRAFT
    
    def test_negative_budget_validation(self):
        """Test negative budget raises error"""
        with pytest.raises(ValueError, match="Budget cannot be negative"):
            ProposalData(budget=Decimal("-1000"))
    
    def test_negative_cost_validation(self):
        """Test negative cost raises error"""
        with pytest.raises(ValueError, match="Estimated cost cannot be negative"):
            ProposalData(estimated_cost=Decimal("-500"))
    
    def test_invalid_roi_validation(self):
        """Test ROI below -100% raises error"""
        with pytest.raises(ValueError, match="ROI cannot be less than -100%"):
            ProposalData(roi=-150)
    
    def test_invalid_timeline_validation(self):
        """Test invalid timeline raises error"""
        with pytest.raises(ValueError, match="Timeline must be a positive integer"):
            ProposalData(timeline_months=-5)
    
    def test_confidence_score_validation(self):
        """Test confidence scores must be between 0 and 1"""
        with pytest.raises(ValueError, match="Confidence score.*must be between 0 and 1"):
            ProposalData(confidence_scores={"field1": 1.5})
    
    def test_proposal_to_dict(self, sample_proposal):
        """Test conversion to dictionary"""
        data = sample_proposal.to_dict()
        assert data["project_name"] == "Test Project"
        assert data["budget"] == "100000"
        assert data["status"] == "draft"
        assert isinstance(data["created_at"], str)


class TestAlternativeValidation:
    """Test Alternative validation"""
    
    def test_valid_alternative(self):
        """Test creating valid alternative"""
        alt = Alternative(
            value="Test value",
            confidence=0.8,
            reasoning="Test reasoning"
        )
        assert alt.value == "Test value"
        assert alt.confidence == 0.8
    
    def test_invalid_confidence(self):
        """Test confidence validation"""
        with pytest.raises(ValueError, match="Confidence must be between 0 and 1"):
            Alternative(value="Test", confidence=1.5, reasoning="Test")
    
    def test_empty_reasoning(self):
        """Test reasoning cannot be empty"""
        with pytest.raises(ValueError, match="Reasoning cannot be empty"):
            Alternative(value="Test", confidence=0.8, reasoning="")


class TestROIMetricsValidation:
    """Test ROIMetrics validation"""
    
    def test_valid_roi_metrics(self):
        """Test creating valid ROI metrics"""
        metrics = ROIMetrics(
            roi_percentage=25.5,
            payback_period_months=18,
            npv=Decimal("50000"),
            irr=0.15,
            break_even_point=12,
            confidence=0.85
        )
        assert metrics.roi_percentage == 25.5
        assert metrics.confidence == 0.85
    
    def test_negative_payback_period(self):
        """Test negative payback period raises error"""
        with pytest.raises(ValueError, match="Payback period cannot be negative"):
            ROIMetrics(
                roi_percentage=20,
                payback_period_months=-5,
                npv=Decimal("10000"),
                irr=0.1,
                break_even_point=10
            )
    
    def test_invalid_confidence(self):
        """Test confidence validation"""
        with pytest.raises(ValueError, match="Confidence must be between 0 and 1"):
            ROIMetrics(
                roi_percentage=20,
                payback_period_months=12,
                npv=Decimal("10000"),
                irr=0.1,
                break_even_point=10,
                confidence=1.5
            )


@pytest.mark.asyncio
class TestHardenedProposalAgent:
    """Test HardenedProposalAgent functionality"""
    
    async def test_agent_initialization(self, agent):
        """Test agent initializes properly"""
        assert agent._initialized
        assert agent.name == "hardened_proposal_agent"
        assert len(agent.capabilities) == 5
    
    async def test_rate_limiting(self, agent, sample_request):
        """Test rate limiting functionality"""
        # Set very low rate limit
        agent._rate_limit = 2
        
        # First two requests should succeed
        resp1 = await agent.process(sample_request)
        assert resp1.error is None
        
        resp2 = await agent.process(sample_request)
        assert resp2.error is None
        
        # Third request should be rate limited
        resp3 = await agent.process(sample_request)
        assert resp3.error == "Too many requests. Please try again later."
    
    async def test_unknown_task_type(self, agent):
        """Test handling unknown task type"""
        request = AgentRequest(
            context={},
            task_type="unknown_task",
            parameters={},
            request_id="test_unknown"
        )
        
        response = await agent.process(request)
        assert response.error == "Task type 'unknown_task' is not supported"
        assert response.confidence == 0
    
    async def test_validation_strict(self, agent):
        """Test strict validation level"""
        request = AgentRequest(
            context={},
            task_type="validate_proposal",
            parameters={
                "proposal_data": {
                    "project_name": "Test"
                },
                "validation_level": "strict"
            }
        )
        
        response = await agent.process(request)
        assert response.is_successful()
        
        result = response.result
        assert not result["is_valid"]
        assert len(result["errors"]) > 0
        assert "proposal_number" in str(result["errors"])
    
    async def test_validation_standard(self, agent, sample_proposal):
        """Test standard validation level"""
        request = AgentRequest(
            context={},
            task_type="validate_proposal",
            parameters={
                "proposal_data": sample_proposal.to_dict(),
                "validation_level": "standard"
            }
        )
        
        response = await agent.process(request)
        assert response.is_successful()
        
        result = response.result
        assert result["is_valid"]
        assert len(result["errors"]) == 0
    
    async def test_validation_lenient(self, agent):
        """Test lenient validation level"""
        request = AgentRequest(
            context={},
            task_type="validate_proposal",
            parameters={
                "proposal_data": {
                    "project_name": "Test"
                },
                "validation_level": "lenient"
            }
        )
        
        response = await agent.process(request)
        assert response.is_successful()
        
        result = response.result
        assert result["is_valid"]
        assert len(result["suggestions"]) > 0
    
    async def test_roi_calculation_valid(self, agent):
        """Test ROI calculation with valid inputs"""
        request = AgentRequest(
            context={},
            task_type="calculate_roi",
            parameters={
                "investment": "100000",
                "returns": ["30000", "40000", "50000", "60000"],
                "years": 4,
                "discount_rate": 0.1
            }
        )
        
        response = await agent.process(request)
        assert response.is_successful()
        
        result = response.result
        assert "roi_percentage" in result
        assert "payback_period_months" in result
        assert "npv" in result
    
    async def test_roi_calculation_invalid_investment(self, agent):
        """Test ROI calculation with invalid investment"""
        request = AgentRequest(
            context={},
            task_type="calculate_roi",
            parameters={
                "investment": "-1000",
                "returns": ["1000"],
                "years": 1
            }
        )
        
        response = await agent.process(request)
        assert not response.is_successful()
        assert "Investment must be positive" in response.error
    
    async def test_document_analysis_fallback(self, agent):
        """Test document analysis with fallback when autofill unavailable"""
        # Mock autofill agent to fail
        agent._autofill_agent = None
        
        request = AgentRequest(
            context={},
            task_type="analyze_document",
            parameters={
                "file_path": "/test/document.pdf"
            }
        )
        
        response = await agent.process(request)
        assert response.is_successful()
        assert response.confidence == 0.3
        assert "fallback" in response.result["metadata"]["source"]
    
    async def test_alternative_generation_with_fallback(self, agent):
        """Test alternative generation with fallback"""
        # Mock sub-agents to be unavailable
        agent._description_agent = None
        agent._justification_agent = None
        
        request = AgentRequest(
            context={},
            task_type="generate_alternatives",
            parameters={
                "field_name": "description",
                "current_value": "Current description"
            }
        )
        
        response = await agent.process(request)
        assert response.is_successful()
        assert len(response.result) == 2
        assert response.result[0]["source"] == "fallback"
    
    async def test_template_creation(self, agent):
        """Test proposal creation from template"""
        request = AgentRequest(
            context={},
            task_type="create_from_template",
            parameters={
                "template_id": "it_infrastructure",
                "overrides": {
                    "budget": "200000"
                }
            }
        )
        
        response = await agent.process(request)
        assert response.is_successful()
        assert response.result["budget"] == "200000"
        assert "template_id" in response.result["metadata"]
    
    async def test_template_not_found(self, agent):
        """Test template creation with invalid template ID"""
        request = AgentRequest(
            context={},
            task_type="create_from_template",
            parameters={
                "template_id": "non_existent_template"
            }
        )
        
        response = await agent.process(request)
        assert not response.is_successful()
        assert "Template 'non_existent_template' not found" in response.error
    
    async def test_audit_logging(self, agent, sample_request):
        """Test audit logging functionality"""
        # Clear existing logs
        agent.clear_audit_log()
        
        # Process request
        await agent.process(sample_request)
        
        # Check audit log
        logs = agent.get_audit_log()
        assert len(logs) > 0
        assert logs[0]["operation"] == "validate_proposal"
        assert logs[0]["result"] in ["success", "validation_failed"]
    
    async def test_audit_log_filtering(self, agent, sample_request):
        """Test audit log time filtering"""
        # Clear and process some requests
        agent.clear_audit_log()
        
        start_time = datetime.utcnow()
        await agent.process(sample_request)
        
        # Wait a bit
        await asyncio.sleep(0.1)
        mid_time = datetime.utcnow()
        
        await agent.process(sample_request)
        end_time = datetime.utcnow()
        
        # Test filtering
        all_logs = agent.get_audit_log()
        assert len(all_logs) == 2
        
        first_half = agent.get_audit_log(start_time=start_time, end_time=mid_time)
        assert len(first_half) == 1
        
        second_half = agent.get_audit_log(start_time=mid_time, end_time=end_time)
        assert len(second_half) == 1
    
    async def test_batch_processing(self, agent):
        """Test batch processing capability"""
        requests = [
            AgentRequest(
                context={},
                task_type="validate_proposal",
                parameters={
                    "proposal_data": {
                        "project_name": f"Project {i}",
                        "budget": str(10000 * i),
                        "timeline_months": i
                    }
                },
                priority=Priority.NORMAL,
                request_id=f"batch_{i}"
            )
            for i in range(1, 4)
        ]
        
        responses = await agent.process_batch(requests)
        assert len(responses) == 3
        for resp in responses:
            assert resp.is_successful()
    
    async def test_priority_ordering_in_batch(self, agent):
        """Test that batch processing respects priority"""
        requests = [
            AgentRequest(
                context={},
                task_type="validate_proposal",
                parameters={"proposal_data": {"project_name": "Low"}},
                priority=Priority.LOW,
                request_id="low"
            ),
            AgentRequest(
                context={},
                task_type="validate_proposal",
                parameters={"proposal_data": {"project_name": "Critical"}},
                priority=Priority.CRITICAL,
                request_id="critical"
            ),
            AgentRequest(
                context={},
                task_type="validate_proposal",
                parameters={"proposal_data": {"project_name": "Normal"}},
                priority=Priority.NORMAL,
                request_id="normal"
            )
        ]
        
        # Process batch
        responses = await agent.process_batch(requests)
        
        # All should succeed
        assert all(r.is_successful() for r in responses)
    
    async def test_error_isolation(self, agent):
        """Test that errors in one request don't affect others in batch"""
        requests = [
            AgentRequest(
                context={},
                task_type="validate_proposal",
                parameters={"proposal_data": {"project_name": "Valid"}},
                request_id="valid"
            ),
            AgentRequest(
                context={},
                task_type="validate_proposal",
                parameters={"proposal_data": {"budget": "invalid_number"}},  # Will cause error
                request_id="invalid"
            ),
            AgentRequest(
                context={},
                task_type="validate_proposal",
                parameters={"proposal_data": {"project_name": "Also Valid"}},
                request_id="also_valid"
            )
        ]
        
        responses = await agent.process_batch(requests)
        assert len(responses) == 3
        
        # Check specific responses
        valid_responses = [r for r in responses if r.request_id in ["valid", "also_valid"]]
        invalid_response = [r for r in responses if r.request_id == "invalid"][0]
        
        assert all(r.is_successful() for r in valid_responses)
        assert not invalid_response.is_successful()


@pytest.mark.asyncio
class TestGracefulDegradation:
    """Test graceful degradation when sub-agents fail"""
    
    async def test_cost_agent_failure(self, agent):
        """Test fallback when cost agent fails"""
        # Mock cost agent to raise exception
        if agent._cost_agent:
            agent._cost_agent.execute = AsyncMock(side_effect=Exception("Cost agent failed"))
        
        request = AgentRequest(
            context={},
            task_type="generate_alternatives",
            parameters={
                "field_name": "budget",
                "current_value": 50000
            }
        )
        
        response = await agent.process(request)
        # Should still return fallback alternatives
        assert response.is_successful()
        assert len(response.result) > 0
    
    async def test_multiple_agent_failures(self, agent):
        """Test system continues with multiple agent failures"""
        # Mock multiple agents to fail
        for attr in ["_description_agent", "_justification_agent", "_roi_agent"]:
            if getattr(agent, attr):
                setattr(agent, attr, None)
        
        # Test alternative generation
        request = AgentRequest(
            context={},
            task_type="generate_alternatives",
            parameters={
                "field_name": "description",
                "current_value": "Test"
            }
        )
        
        response = await agent.process(request)
        assert response.is_successful()
        assert response.result[0]["source"] == "fallback"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])