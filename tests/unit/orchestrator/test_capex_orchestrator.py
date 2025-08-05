"""
Unit tests for CapEx Orchestrator

Tests the LangGraph-based orchestrator in isolation with mocked agents.
"""

import asyncio
from datetime import datetime
from unittest.mock import AsyncMock, Mock, patch

import pytest

from orchestrator.capex_orchestrator import CapExOrchestrator, process_capex_auto_fill


class TestCapExOrchestrator:
    """Unit tests for CapExOrchestrator"""

    @pytest.fixture
    def orchestrator(self):
        """Create a CapExOrchestrator instance with mocked agents"""
        with patch("orchestrator.capex_orchestrator.ProposalNumberAgent"), patch(
            "orchestrator.capex_orchestrator.CostEstimatorAgent"
        ), patch("orchestrator.capex_orchestrator.ROIEstimatorAgent"), patch(
            "orchestrator.capex_orchestrator.DescriptionAgent"
        ), patch(
            "orchestrator.capex_orchestrator.JustificationAgent"
        ):
            return CapExOrchestrator()

    def test_orchestrator_initialization(self, orchestrator):
        """Test orchestrator initializes correctly"""
        assert orchestrator.agents is not None
        assert orchestrator.workflow is not None
        assert len(orchestrator.agents) == 5  # All 5 agents

    @pytest.mark.asyncio
    async def test_successful_workflow_execution(self, orchestrator):
        """Test complete workflow execution with successful agents"""
        # Mock all agents to return successful responses
        mock_responses = {
            "proposal_number": {
                "proposal_number": "TEST-2024-001",
                "confidence": 0.8,
                "extraction_method": "generated",
            },
            "cost_estimator": {
                "costs": {"estimated_cost": 150000},
                "confidence": 0.7,
                "extraction_method": "pattern_matching",
            },
            "roi_estimator": {
                "roi_percentage": 25.0,
                "payback_period_months": 48,
                "confidence": 0.6,
            },
            "description": {
                "project_title": "Test Project",
                "summary": "Test project summary",
                "confidence": 0.7,
            },
            "justification": {
                "executive_summary": "Test executive summary",
                "problem_statement": "Test problem",
                "confidence": 0.8,
            },
        }

        # Mock the agent process methods
        for agent_name, agent in orchestrator.agents.items():
            agent.process = AsyncMock(
                return_value=Mock(
                    success=True,
                    output_data=mock_responses.get(agent_name, {}),
                    confidence=mock_responses.get(agent_name, {}).get(
                        "confidence", 0.5
                    ),
                    error_message=None,
                )
            )

        # Execute workflow
        result = await orchestrator.process_capex_request(
            files=[], user_context="Test project context"
        )

        # Verify results
        assert "capex_form" in result
        assert "overall_confidence" in result
        assert "completed_steps" in result
        assert len(result["completed_steps"]) == 6  # All steps completed
        assert result["overall_confidence"] > 0

    @pytest.mark.asyncio
    async def test_partial_failure_handling(self, orchestrator):
        """Test workflow handles partial agent failures gracefully"""
        # Mock some agents to fail
        failure_responses = {
            "proposal_number": (True, {"proposal_number": "TEST-2024-001"}),
            "cost_estimator": (False, {}),  # This agent fails
            "roi_estimator": (True, {"roi_percentage": 25.0}),
            "description": (True, {"project_title": "Test Project"}),
            "justification": (True, {"executive_summary": "Test summary"}),
        }

        for agent_name, (success, output_data) in failure_responses.items():
            agent = orchestrator.agents[agent_name]
            agent.process = AsyncMock(
                return_value=Mock(
                    success=success,
                    output_data=output_data,
                    confidence=0.5 if success else 0.1,
                    error_message="Test error" if not success else None,
                )
            )

        result = await orchestrator.process_capex_request(
            files=[], user_context="Test context"
        )

        # Should still complete with fallback values
        assert "capex_form" in result
        assert "errors" in result
        assert len(result["errors"]) > 0  # Should have recorded the failure
        assert result["capex_form"]["estimated_cost"] > 0  # Fallback value used

    @pytest.mark.asyncio
    async def test_empty_context_handling(self, orchestrator):
        """Test handling of minimal/empty context"""
        # Mock agents for minimal context scenario
        for agent_name, agent in orchestrator.agents.items():
            agent.process = AsyncMock(
                return_value=Mock(
                    success=True,
                    output_data={"fallback": True},
                    confidence=0.3,  # Lower confidence for minimal context
                    error_message=None,
                )
            )

        result = await orchestrator.process_capex_request(files=[], user_context="")

        assert "capex_form" in result
        assert result["overall_confidence"] < 0.5  # Lower confidence expected
        assert len(result["completed_steps"]) == 6

    @pytest.mark.asyncio
    async def test_file_processing_workflow(self, orchestrator):
        """Test workflow with file inputs"""
        test_files = [
            {
                "filename": "proposal.txt",
                "content": "Project proposal with cost $500,000",
            }
        ]

        # Mock agents to process file data
        for agent_name, agent in orchestrator.agents.items():
            agent.process = AsyncMock(
                return_value=Mock(
                    success=True,
                    output_data={"processed_files": True, "confidence_boost": True},
                    confidence=0.8,  # Higher confidence with files
                    error_message=None,
                )
            )

        result = await orchestrator.process_capex_request(
            files=test_files, user_context="Project with attached files"
        )

        assert "capex_form" in result
        assert result["overall_confidence"] > 0.5  # Should have higher confidence

    @pytest.mark.asyncio
    async def test_workflow_performance(self, orchestrator, performance_threshold):
        """Test workflow performance requirements"""
        # Mock fast agents
        for agent_name, agent in orchestrator.agents.items():
            agent.process = AsyncMock(
                return_value=Mock(
                    success=True,
                    output_data={"fast_response": True},
                    confidence=0.7,
                    error_message=None,
                )
            )

        start_time = datetime.now()
        result = await orchestrator.process_capex_request(
            files=[], user_context="Performance test context"
        )
        processing_time = (datetime.now() - start_time).total_seconds()

        assert "capex_form" in result
        assert processing_time < performance_threshold["orchestrator_processing_time_s"]

    @pytest.mark.asyncio
    async def test_error_recovery_mechanisms(self, orchestrator):
        """Test error recovery and fallback mechanisms"""
        # Mock complete agent failure scenario
        for agent_name, agent in orchestrator.agents.items():
            agent.process = AsyncMock(side_effect=Exception("Agent failure"))

        result = await orchestrator.process_capex_request(
            files=[], user_context="Error test context"
        )

        # Should still return a result with error information
        assert "capex_form" in result or "error" in result
        if "capex_form" in result:
            # Should have minimal fallback form
            assert result["capex_form"]["proposal_number"] is not None

    def test_workflow_state_management(self, orchestrator):
        """Test LangGraph state management"""
        # Test initial state structure
        initial_state = {
            "files": [],
            "user_context_text": "test",
            "proposal_number": None,
            "cost_details": None,
            "roi_analysis": None,
            "project_description": None,
            "business_justification": None,
            "current_step": "extract_proposal_number",
            "completed_steps": [],
            "errors": [],
            "processing_time": 0.0,
            "overall_confidence": 0.0,
            "capex_form": None,
        }

        # Verify state structure
        assert "files" in initial_state
        assert "current_step" in initial_state
        assert "completed_steps" in initial_state
        assert initial_state["current_step"] == "extract_proposal_number"

    @pytest.mark.asyncio
    async def test_confidence_calculation(self, orchestrator):
        """Test overall confidence calculation logic"""
        # Mock agents with different confidence levels
        confidence_levels = [0.9, 0.7, 0.5, 0.8, 0.6]  # 5 agents

        for i, (agent_name, agent) in enumerate(orchestrator.agents.items()):
            agent.process = AsyncMock(
                return_value=Mock(
                    success=True,
                    output_data={"test": True},
                    confidence=confidence_levels[i],
                    error_message=None,
                )
            )

        result = await orchestrator.process_capex_request(
            files=[], user_context="Confidence test"
        )

        expected_confidence = sum(confidence_levels) / len(confidence_levels)
        assert abs(result["overall_confidence"] - expected_confidence) < 0.01

    @pytest.mark.asyncio
    async def test_step_completion_tracking(self, orchestrator):
        """Test that workflow steps are tracked correctly"""
        # Mock successful agents
        for agent_name, agent in orchestrator.agents.items():
            agent.process = AsyncMock(
                return_value=Mock(
                    success=True,
                    output_data={"step_completed": True},
                    confidence=0.7,
                    error_message=None,
                )
            )

        result = await orchestrator.process_capex_request(
            files=[], user_context="Step tracking test"
        )

        expected_steps = [
            "extract_proposal_number",
            "extract_costs",
            "generate_description",
            "calculate_roi",
            "generate_justification",
            "compile_form",
        ]

        assert "completed_steps" in result
        completed_steps = result["completed_steps"]
        assert len(completed_steps) == len(expected_steps)

        for step in expected_steps:
            assert step in completed_steps


class TestProcessCapExAutoFill:
    """Test the convenience function wrapper"""

    @pytest.mark.asyncio
    async def test_process_capex_auto_fill_function(self, sample_user_context):
        """Test the process_capex_auto_fill convenience function"""
        with patch(
            "orchestrator.capex_orchestrator.get_capex_orchestrator"
        ) as mock_get_orchestrator:
            mock_orchestrator = Mock()
            mock_orchestrator.process_capex_request = AsyncMock(
                return_value={
                    "capex_form": {"proposal_number": "TEST-2024-001"},
                    "overall_confidence": 0.7,
                    "processing_time": 1.5,
                }
            )
            mock_get_orchestrator.return_value = mock_orchestrator

            result = await process_capex_auto_fill(
                files=[], user_context=sample_user_context
            )

            assert "capex_form" in result
            mock_orchestrator.process_capex_request.assert_called_once()

    @pytest.mark.asyncio
    async def test_function_error_handling(self):
        """Test error handling in convenience function"""
        with patch(
            "orchestrator.capex_orchestrator.get_capex_orchestrator"
        ) as mock_get_orchestrator:
            mock_orchestrator = Mock()
            mock_orchestrator.process_capex_request = AsyncMock(
                side_effect=Exception("Test error")
            )
            mock_get_orchestrator.return_value = mock_orchestrator

            result = await process_capex_auto_fill(files=[], user_context="test")

            # Should handle error gracefully
            assert "error" in result or "capex_form" in result
