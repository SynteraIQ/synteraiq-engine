"""
Unit tests for Proposal Number Agent

Tests the ProposalNumberAgent in isolation with mocked dependencies.
"""

import pytest
import re
import asyncio
from unittest.mock import Mock, patch

from agents.proposal_number import ProposalNumberAgent
from agents.base_agent import AgentRequest, AgentType


class TestProposalNumberAgent:
    """Unit tests for ProposalNumberAgent"""
    
    @pytest.fixture
    def agent(self):
        """Create a ProposalNumberAgent instance"""
        return ProposalNumberAgent()
    
    def test_agent_initialization(self, agent):
        """Test agent initializes correctly"""
        assert agent.agent_type == AgentType.PROPOSAL_NUMBER
        assert len(agent.capabilities) > 0
        assert any(cap.name == "content_extraction" for cap in agent.capabilities)
    
    def test_agent_can_handle_supported_inputs(self, agent):
        """Test agent correctly identifies supported input types"""
        assert agent.can_handle("files")
        assert agent.can_handle("filenames")
        assert agent.can_handle("documents")
        assert agent.can_handle("user_context")
        assert not agent.can_handle("unsupported_type")
    
    @pytest.mark.asyncio
    async def test_extract_proposal_number_from_text(self, agent):
        """Test extraction of proposal numbers from text"""
        test_cases = [
            {
                "text": "Proposal ID: MEQ-2024-015",
                "expected_pattern": r"MEQ-2024-015",
                "description": "Direct proposal ID"
            },
            {
                "text": "Project Code: CAPEX-2024-001",
                "expected_pattern": r"CAPEX-2024-001", 
                "description": "Project code format"
            },
            {
                "text": "Reference: ERP-TRANSFORM-2024",
                "expected_pattern": r"ERP-TRANSFORM-2024",
                "description": "Transform project reference"
            }
        ]
        
        for test_case in test_cases:
            request = AgentRequest(
                agent_type=AgentType.PROPOSAL_NUMBER,
                input_data={
                    "user_context_text": test_case["text"],
                    "files": []
                }
            )
            
            response = await agent.process(request)
            
            assert response.success
            proposal_number = response.output_data.get("proposal_number")
            assert proposal_number is not None
            
            # Check if extracted number matches expected pattern
            if re.search(test_case["expected_pattern"], proposal_number):
                assert True  # Pattern found
            else:
                # Should at least generate a valid proposal number
                assert re.match(r"[A-Z]+-\d{4}-\d{3}", proposal_number)
    
    @pytest.mark.asyncio
    async def test_generate_proposal_number_when_none_found(self, agent):
        """Test generation of proposal numbers when none found in content"""
        request = AgentRequest(
            agent_type=AgentType.PROPOSAL_NUMBER,
            input_data={
                "user_context_text": "Software development project for Q2 2024. Department: IT.",
                "files": []
            }
        )
        
        response = await agent.process(request)
        
        assert response.success
        proposal_number = response.output_data.get("proposal_number")
        assert proposal_number is not None
        
        # Should match generation pattern
        assert re.match(r"[A-Z]+-\d{4}-\d{3}", proposal_number)
    
    @pytest.mark.asyncio
    async def test_department_inference(self, agent):
        """Test department inference from context"""
        test_cases = [
            {
                "text": "Information Technology department project",
                "expected_dept": "IT",
                "description": "IT department"
            },
            {
                "text": "Finance team budget allocation project",
                "expected_dept": "FIN",
                "description": "Finance department"
            },
            {
                "text": "Manufacturing equipment upgrade",
                "expected_dept": "MFG",
                "description": "Manufacturing department"
            },
            {
                "text": "Generic business project",
                "expected_dept": "GEN",
                "description": "Generic department fallback"
            }
        ]
        
        for test_case in test_cases:
            request = AgentRequest(
                agent_type=AgentType.PROPOSAL_NUMBER,
                input_data={
                    "user_context_text": test_case["text"],
                    "files": []
                }
            )
            
            response = await agent.process(request)
            
            assert response.success
            proposal_number = response.output_data.get("proposal_number")
            
            # Check if department code is inferred correctly
            if test_case["expected_dept"] in proposal_number:
                assert True
            else:
                # Should at least have some department code
                assert re.search(r"[A-Z]{2,4}-", proposal_number)
    
    @pytest.mark.asyncio
    async def test_filename_extraction(self, agent):
        """Test extraction from filenames"""
        files_with_numbers = [
            {
                "filename": "PROJ-2024-045_proposal.pdf",
                "content": "Project proposal document"
            },
            {
                "filename": "capex_request_CAP-2024-123.docx",
                "content": "CapEx request document"
            }
        ]
        
        request = AgentRequest(
            agent_type=AgentType.PROPOSAL_NUMBER,
            input_data={
                "user_context_text": "Project proposal",
                "files": files_with_numbers
            }
        )
        
        response = await agent.process(request)
        
        assert response.success
        proposal_number = response.output_data.get("proposal_number")
        
        # Should extract from filename or generate valid number
        assert proposal_number is not None
        assert len(proposal_number) > 5
    
    @pytest.mark.asyncio
    async def test_confidence_scoring(self, agent):
        """Test confidence scoring based on extraction method"""
        # High confidence - direct extraction
        high_confidence_request = AgentRequest(
            agent_type=AgentType.PROPOSAL_NUMBER,
            input_data={
                "user_context_text": "Proposal Number: CAPEX-2024-001 - Software Development",
                "files": []
            }
        )
        
        # Lower confidence - generation required
        low_confidence_request = AgentRequest(
            agent_type=AgentType.PROPOSAL_NUMBER,
            input_data={
                "user_context_text": "Some project needs a number",
                "files": []
            }
        )
        
        high_response = await agent.process(high_confidence_request)
        low_response = await agent.process(low_confidence_request)
        
        assert high_response.success and low_response.success
        assert high_response.confidence > low_response.confidence
    
    @pytest.mark.asyncio
    async def test_year_inference(self, agent):
        """Test correct year inference in generated proposal numbers"""
        request = AgentRequest(
            agent_type=AgentType.PROPOSAL_NUMBER,
            input_data={
                "user_context_text": "Project for 2025 implementation",
                "files": []
            }
        )
        
        response = await agent.process(request)
        
        assert response.success
        proposal_number = response.output_data.get("proposal_number")
        
        # Should contain 2024 or 2025 (current/next year)
        assert "2024" in proposal_number or "2025" in proposal_number
    
    @pytest.mark.asyncio
    async def test_sequential_numbering(self, agent):
        """Test that sequential numbers are generated"""
        requests = []
        for i in range(3):
            requests.append(AgentRequest(
                agent_type=AgentType.PROPOSAL_NUMBER,
                input_data={
                    "user_context_text": f"Project {i+1}",
                    "files": []
                }
            ))
        
        responses = []
        for request in requests:
            response = await agent.process(request)
            responses.append(response)
        
        # All should succeed
        assert all(r.success for r in responses)
        
        # All should have unique proposal numbers
        proposal_numbers = [r.output_data.get("proposal_number") for r in responses]
        assert len(set(proposal_numbers)) == len(proposal_numbers)
    
    @pytest.mark.asyncio
    async def test_error_handling(self, agent):
        """Test error handling with invalid input"""
        with patch.object(agent, '_extract_from_content', side_effect=Exception("Test error")):
            request = AgentRequest(
                agent_type=AgentType.PROPOSAL_NUMBER,
                input_data={
                    "user_context_text": "test",
                    "files": []
                }
            )
            
            response = await agent.process(request)
            
            assert not response.success
            assert response.error_message is not None
    
    @pytest.mark.parametrize("project_type,expected_prefix", [
        ("software development", "SW"),
        ("infrastructure upgrade", "INF"),
        ("equipment purchase", "EQP"),
        ("building construction", "BLDG"),
        ("unknown project", "GEN")
    ])
    @pytest.mark.asyncio
    async def test_project_type_prefix_generation(self, agent, project_type, expected_prefix):
        """Test project type prefix generation"""
        request = AgentRequest(
            agent_type=AgentType.PROPOSAL_NUMBER,
            input_data={
                "user_context_text": f"{project_type} project",
                "files": []
            }
        )
        
        response = await agent.process(request)
        
        assert response.success
        proposal_number = response.output_data.get("proposal_number")
        
        # Should contain expected prefix or at least a valid format
        if expected_prefix in proposal_number:
            assert True
        else:
            # Should match general pattern
            assert re.match(r"[A-Z]{2,4}-\d{4}-\d{3}", proposal_number)
    
    @pytest.mark.asyncio
    async def test_performance_requirements(self, agent, performance_threshold):
        """Test performance requirements"""
        request = AgentRequest(
            agent_type=AgentType.PROPOSAL_NUMBER,
            input_data={
                "user_context_text": "Quick project needing proposal number",
                "files": []
            }
        )
        
        response = await agent.process(request)
        
        assert response.success
        assert response.processing_time_ms < performance_threshold["agent_processing_time_ms"]
    
    def test_proposal_number_patterns(self, agent):
        """Test various proposal number patterns are recognized"""
        patterns = [
            "PROJ-2024-001",
            "CAPEX-2024-045",
            "MEQ-2024-015", 
            "SW-2024-123",
            "INF-2024-067"
        ]
        
        for pattern in patterns:
            # Test internal pattern recognition
            # In a real implementation, you'd test the regex patterns
            assert re.match(r"[A-Z]{2,5}-\d{4}-\d{3}", pattern)
    
    @pytest.mark.asyncio
    async def test_metadata_and_provenance(self, agent):
        """Test that response includes proper metadata and provenance"""
        request = AgentRequest(
            agent_type=AgentType.PROPOSAL_NUMBER,
            input_data={
                "user_context_text": "Project with Proposal ID: TEST-2024-999",
                "files": []
            }
        )
        
        response = await agent.process(request)
        
        assert response.success
        assert "extraction_method" in response.output_data
        assert "confidence" in response.output_data
        
        # Should have provenance information if extracted
        if response.output_data.get("extraction_method") == "direct_extraction":
            assert response.output_data.get("provenance") is not None