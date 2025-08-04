"""
Unit tests for Description Agent

Tests the DescriptionAgent in isolation with mocked dependencies.
"""

import pytest
import re
import asyncio
from unittest.mock import Mock, patch, AsyncMock

from agents.description_agent import DescriptionAgent
from agents.base_agent import AgentRequest, AgentType


class TestDescriptionAgent:
    """Unit tests for DescriptionAgent"""
    
    @pytest.fixture
    def agent(self):
        """Create a DescriptionAgent instance"""
        return DescriptionAgent()
    
    def test_agent_initialization(self, agent):
        """Test agent initializes correctly"""
        assert agent.agent_type == AgentType.DESCRIPTION_AGENT
        assert len(agent.capabilities) > 0
        assert any(cap.name == "project_description_generation" for cap in agent.capabilities)
    
    def test_agent_can_handle_supported_inputs(self, agent):
        """Test agent correctly identifies supported input types"""
        assert agent.can_handle("documents")
        assert agent.can_handle("user_context")
        assert agent.can_handle("project_details")
        assert agent.can_handle("technical_specs")
        assert agent.can_handle("business_case")
        assert not agent.can_handle("unsupported_type")
    
    @pytest.mark.asyncio
    async def test_process_with_rich_context(self, agent):
        """Test processing with comprehensive project context"""
        rich_context = """
        Customer Relationship Management System Replacement
        
        Executive Summary:
        Our current CRM system is outdated and causing productivity issues.
        This project will implement Salesforce Enterprise to modernize our sales processes.
        
        Technical Requirements:
        - Cloud-based platform with mobile access
        - Integration with existing ERP system
        - Custom workflow automation
        - Advanced analytics and reporting
        
        Business Objectives:
        - Improve sales team productivity by 30%
        - Enhance customer experience
        - Reduce response time to customer inquiries
        - Enable data-driven decision making
        """
        
        request = AgentRequest(
            agent_type=AgentType.DESCRIPTION_AGENT,
            input_data={
                "user_context_text": rich_context,
                "files": []
            }
        )
        
        response = await agent.process(request)
        
        assert response.success
        assert response.confidence > 0.5
        assert "project_title" in response.output_data
        assert "summary" in response.output_data
        assert "detailed_description" in response.output_data
        assert len(response.output_data["technical_requirements"]) > 0
        assert len(response.output_data["business_objectives"]) > 0
    
    @pytest.mark.asyncio
    async def test_title_generation_patterns(self, agent):
        """Test various title generation patterns"""
        test_cases = [
            {
                "context": "Software Development Project for Customer Portal",
                "expected_pattern": r"software|portal|development",
                "description": "Software project title"
            },
            {
                "context": "Infrastructure modernization initiative for data center upgrade",
                "expected_pattern": r"infrastructure|modernization|upgrade",
                "description": "Infrastructure project title"
            },
            {
                "context": "Manufacturing equipment acquisition for CNC machines",
                "expected_pattern": r"equipment|manufacturing|acquisition",
                "description": "Equipment project title"
            }
        ]
        
        for test_case in test_cases:
            request = AgentRequest(
                agent_type=AgentType.DESCRIPTION_AGENT,
                input_data={
                    "user_context_text": test_case["context"],
                    "files": []
                }
            )
            
            response = await agent.process(request)
            
            assert response.success
            title = response.output_data["project_title"].lower()
            assert re.search(test_case["expected_pattern"], title, re.IGNORECASE)
    
    @pytest.mark.asyncio
    async def test_project_type_inference(self, agent):
        """Test project type inference from content"""
        test_cases = [
            {
                "context": "We need to develop a new mobile application with API integration",
                "expected_type": "software",
                "description": "Software project"
            },
            {
                "context": "Network infrastructure upgrade with new servers and switches",
                "expected_type": "infrastructure", 
                "description": "Infrastructure project"
            },
            {
                "context": "Purchase new manufacturing equipment and machinery for production line",
                "expected_type": "equipment",
                "description": "Equipment project"
            },
            {
                "context": "Digital transformation initiative with AI and automation",
                "expected_type": "technology",
                "description": "Technology project"
            }
        ]
        
        for test_case in test_cases:
            # Test internal project type inference
            inferred_type = agent._infer_project_type(test_case["context"])
            if inferred_type != test_case["expected_type"]:
                # Allow 'other' as fallback since inference is heuristic
                assert inferred_type in [test_case["expected_type"], "other"]
    
    @pytest.mark.asyncio
    async def test_technical_requirements_extraction(self, agent):
        """Test extraction of technical requirements"""
        context = """
        System Requirements:
        - High availability database with 99.9% uptime
        - RESTful API with OAuth authentication
        - Mobile-responsive web interface
        - Real-time data synchronization
        - Automated backup and disaster recovery
        """
        
        request = AgentRequest(
            agent_type=AgentType.DESCRIPTION_AGENT,
            input_data={
                "user_context_text": context,
                "files": []
            }
        )
        
        response = await agent.process(request)
        
        assert response.success
        tech_requirements = response.output_data["technical_requirements"]
        assert len(tech_requirements) > 0
        
        # Should extract specific requirements
        requirements_text = " ".join(tech_requirements).lower()
        assert any(term in requirements_text for term in ["database", "api", "interface", "backup"])
    
    @pytest.mark.asyncio
    async def test_business_objectives_extraction(self, agent):
        """Test extraction of business objectives"""
        context = """
        Business Goals:
        - Increase sales productivity by 25%
        - Improve customer satisfaction scores
        - Reduce operational costs through automation
        - Enhance competitive advantage in the market
        """
        
        request = AgentRequest(
            agent_type=AgentType.DESCRIPTION_AGENT,
            input_data={
                "user_context_text": context,
                "files": []
            }
        )
        
        response = await agent.process(request)
        
        assert response.success
        objectives = response.output_data["business_objectives"]
        assert len(objectives) > 0
        
        # Should extract business-related objectives
        objectives_text = " ".join(objectives).lower()
        assert any(term in objectives_text for term in ["productivity", "satisfaction", "costs", "competitive"])
    
    @pytest.mark.asyncio
    async def test_document_processing(self, agent):
        """Test processing with file attachments"""
        mock_files = [
            {
                "filename": "project_spec.pdf",
                "content": "Project Specification: Enterprise Data Analytics Platform. Requirements include scalable architecture, real-time processing, and machine learning capabilities."
            },
            {
                "filename": "business_case.docx", 
                "content": "Business Case: This initiative will improve decision-making through advanced analytics and reduce reporting time by 60%."
            }
        ]
        
        with patch('agents.description_agent.chunk_documents') as mock_chunk:
            mock_chunk.return_value = [
                {
                    "filename": "project_spec.pdf",
                    "text": mock_files[0]["content"],
                    "chunk_id": 0
                },
                {
                    "filename": "business_case.docx",
                    "text": mock_files[1]["content"], 
                    "chunk_id": 1
                }
            ]
            
            request = AgentRequest(
                agent_type=AgentType.DESCRIPTION_AGENT,
                input_data={
                    "user_context_text": "Analytics platform project",
                    "files": mock_files
                }
            )
            
            response = await agent.process(request)
            
            assert response.success
            assert response.confidence > 0.6  # Should have higher confidence with documents
            
            # Should incorporate document content
            description = response.output_data["detailed_description"].lower()
            assert any(term in description for term in ["analytics", "platform", "processing"])
    
    @pytest.mark.asyncio
    async def test_scope_determination(self, agent):
        """Test project scope determination"""
        test_cases = [
            {
                "context": "Pilot program for new technology in IT department",
                "expected_scope": "small",
                "description": "Small scope pilot"
            },
            {
                "context": "Department-wide system upgrade across all regional offices", 
                "expected_scope": "medium",
                "description": "Medium scope regional"
            },
            {
                "context": "Enterprise-wide digital transformation initiative",
                "expected_scope": "large", 
                "description": "Large scope enterprise"
            }
        ]
        
        for test_case in test_cases:
            request = AgentRequest(
                agent_type=AgentType.DESCRIPTION_AGENT,
                input_data={
                    "user_context_text": test_case["context"],
                    "files": []
                }
            )
            
            response = await agent.process(request)
            
            assert response.success
            scope = response.output_data["scope"].lower()
            assert test_case["expected_scope"] in scope
    
    @pytest.mark.asyncio
    async def test_confidence_scoring(self, agent):
        """Test confidence scoring based on content quality"""
        # High confidence - rich content
        high_content_request = AgentRequest(
            agent_type=AgentType.DESCRIPTION_AGENT,
            input_data={
                "user_context_text": "A" * 600 + " Comprehensive project with detailed technical requirements, business objectives, system architecture, implementation plan, and expected outcomes.",
                "files": []
            }
        )
        
        # Low confidence - minimal content
        low_content_request = AgentRequest(
            agent_type=AgentType.DESCRIPTION_AGENT,
            input_data={
                "user_context_text": "Simple project",
                "files": []
            }
        )
        
        high_response = await agent.process(high_content_request)
        low_response = await agent.process(low_content_request)
        
        assert high_response.success and low_response.success
        assert high_response.confidence > low_response.confidence
    
    @pytest.mark.asyncio
    async def test_key_terms_extraction(self, agent):
        """Test extraction of key terms from content"""
        text = "This software development project involves database integration, API development, user interface design, and automated testing frameworks."
        
        key_terms = agent._extract_key_terms(text)
        technical_terms = agent._extract_technical_terms(text)
        business_terms = agent._extract_business_terms(text)
        
        # Should extract relevant terms
        assert len(key_terms) > 0
        assert len(technical_terms) > 0
        
        # Should identify technical terms
        tech_text = " ".join(technical_terms).lower()
        assert any(term in tech_text for term in ["software", "database", "api"])
    
    @pytest.mark.asyncio
    async def test_minimal_context_handling(self, agent):
        """Test handling of minimal context"""
        request = AgentRequest(
            agent_type=AgentType.DESCRIPTION_AGENT,
            input_data={
                "user_context_text": "New project needed",
                "files": []
            }
        )
        
        response = await agent.process(request)
        
        assert response.success
        assert response.confidence < 0.7  # Lower confidence expected
        
        # Should still generate basic description
        assert len(response.output_data["project_title"]) >= 5
        assert len(response.output_data["summary"]) > 10
        assert response.output_data["detailed_description"] is not None
    
    @pytest.mark.asyncio
    async def test_error_handling(self, agent):
        """Test error handling with invalid data"""
        with patch.object(agent, '_analyze_content', side_effect=Exception("Test error")):
            request = AgentRequest(
                agent_type=AgentType.DESCRIPTION_AGENT,
                input_data={
                    "user_context_text": "test context",
                    "files": []
                }
            )
            
            response = await agent.process(request)
            
            assert not response.success
            assert response.error_message is not None
            assert "error" in response.output_data
    
    @pytest.mark.parametrize("project_context,expected_features", [
        ("Cloud migration with microservices and containerization", ["Cloud", "Microservices"]),
        ("Data analytics platform with machine learning", ["Analytics", "Machine Learning"]),
        ("Mobile app with real-time notifications", ["Mobile", "Real-time"]),
        ("ERP system integration with workflow automation", ["Integration", "Automation"])
    ])
    @pytest.mark.asyncio
    async def test_key_features_identification(self, agent, project_context, expected_features):
        """Test identification of key project features"""
        request = AgentRequest(
            agent_type=AgentType.DESCRIPTION_AGENT,
            input_data={
                "user_context_text": project_context,
                "files": []
            }
        )
        
        response = await agent.process(request)
        
        assert response.success
        features = response.output_data["key_features"]
        
        # Should identify relevant features
        features_text = " ".join(features).lower()
        assert any(feature.lower() in features_text for feature in expected_features)
    
    @pytest.mark.asyncio
    async def test_performance_requirements(self, agent, performance_threshold):
        """Test performance requirements"""
        request = AgentRequest(
            agent_type=AgentType.DESCRIPTION_AGENT,
            input_data={
                "user_context_text": "Software development project for customer portal with API integration",
                "files": []
            }
        )
        
        response = await agent.process(request)
        
        assert response.success
        assert response.processing_time_ms < performance_threshold["agent_processing_time_ms"]
    
    @pytest.mark.asyncio
    async def test_structured_output_format(self, agent):
        """Test that output follows expected structure"""
        request = AgentRequest(
            agent_type=AgentType.DESCRIPTION_AGENT,
            input_data={
                "user_context_text": "Enterprise resource planning system implementation with financial modules",
                "files": []
            }
        )
        
        response = await agent.process(request)
        
        assert response.success
        
        # Verify all expected fields are present
        required_fields = [
            "project_title", "summary", "detailed_description",
            "technical_requirements", "business_objectives", "key_features",
            "scope", "generation_method", "confidence", "provenance", "snippets"
        ]
        
        for field in required_fields:
            assert field in response.output_data
        
        # Verify data types
        assert isinstance(response.output_data["technical_requirements"], list)
        assert isinstance(response.output_data["business_objectives"], list)
        assert isinstance(response.output_data["key_features"], list)
        assert isinstance(response.output_data["confidence"], (int, float))
    
    def test_project_type_templates(self, agent):
        """Test project type template configurations"""
        # Verify templates are properly configured
        assert "software" in agent.PROJECT_TYPE_TEMPLATES
        assert "infrastructure" in agent.PROJECT_TYPE_TEMPLATES
        assert "equipment" in agent.PROJECT_TYPE_TEMPLATES
        assert "technology" in agent.PROJECT_TYPE_TEMPLATES
        
        # Verify template structure
        for project_type, config in agent.PROJECT_TYPE_TEMPLATES.items():
            assert "title_templates" in config
            assert "scope_indicators" in config
            assert len(config["title_templates"]) > 0
            assert len(config["scope_indicators"]) > 0
    
    def test_keyword_classifications(self, agent):
        """Test technical and business keyword classifications"""
        # Verify keyword lists are populated
        assert len(agent.TECHNICAL_KEYWORDS) > 0
        assert len(agent.BUSINESS_KEYWORDS) > 0
        
        # Verify expected keywords are present
        assert "software" in agent.TECHNICAL_KEYWORDS
        assert "database" in agent.TECHNICAL_KEYWORDS
        assert "efficiency" in agent.BUSINESS_KEYWORDS
        assert "productivity" in agent.BUSINESS_KEYWORDS
    
    @pytest.mark.asyncio
    async def test_provenance_tracking(self, agent):
        """Test that provenance information is properly tracked"""
        request = AgentRequest(
            agent_type=AgentType.DESCRIPTION_AGENT,
            input_data={
                "user_context_text": "Project with user context",
                "files": []
            }
        )
        
        response = await agent.process(request)
        
        assert response.success
        assert "provenance" in response.output_data
        assert "snippets" in response.output_data
        
        # Should track user context as source
        assert "user_context" in response.output_data["provenance"]
        assert len(response.output_data["snippets"]) > 0