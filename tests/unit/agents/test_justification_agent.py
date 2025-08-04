"""
Unit tests for Justification Agent

Tests the JustificationAgent in isolation with mocked dependencies.
"""

import pytest
import re
import asyncio
from unittest.mock import Mock, patch, AsyncMock

from agents.justification_agent import JustificationAgent
from agents.base_agent import AgentRequest, AgentType


class TestJustificationAgent:
    """Unit tests for JustificationAgent"""
    
    @pytest.fixture
    def agent(self):
        """Create a JustificationAgent instance"""
        return JustificationAgent()
    
    def test_agent_initialization(self, agent):
        """Test agent initializes correctly"""
        assert agent.agent_type == AgentType.JUSTIFICATION_AGENT
        assert len(agent.capabilities) > 0
        assert any(cap.name == "business_case_generation" for cap in agent.capabilities)
        assert any(cap.name == "strategic_alignment_analysis" for cap in agent.capabilities)
        assert any(cap.name == "risk_assessment" for cap in agent.capabilities)
    
    def test_agent_can_handle_supported_inputs(self, agent):
        """Test agent correctly identifies supported input types"""
        assert agent.can_handle("project_details")
        assert agent.can_handle("cost_benefit_analysis")
        assert agent.can_handle("user_context")
        assert agent.can_handle("strategic_objectives")
        assert agent.can_handle("implementation_plan")
        assert not agent.can_handle("unsupported_type")
    
    @pytest.mark.asyncio
    async def test_process_with_comprehensive_context(self, agent):
        """Test processing with comprehensive business context"""
        comprehensive_context = {
            "user_context_text": """
            ERP System Replacement Initiative
            
            Current Situation:
            Our 15-year-old ERP system is causing significant productivity issues and limiting growth.
            Manual processes are increasing costs and creating data inconsistencies.
            
            Proposed Solution:
            Implement modern cloud-based ERP with advanced analytics and mobile access.
            
            Expected Benefits:
            - 30% improvement in operational efficiency
            - $500,000 annual cost savings
            - Enhanced data visibility and reporting
            - Improved customer service capabilities
            
            Investment: $2,500,000
            Expected ROI: 25% annually
            """,
            "cost_details": {
                "estimated_cost": 2500000,
                "project_type_inferred": "software"
            },
            "roi_data": {
                "roi_percentage": 25.0,
                "payback_period_months": 48,
                "benefits_breakdown": {
                    "total_annual_benefits": 625000
                }
            },
            "project_description": {
                "project_title": "ERP System Replacement",
                "business_objectives": ["Improve efficiency", "Reduce costs", "Enhance visibility"]
            }
        }
        
        request = AgentRequest(
            agent_type=AgentType.JUSTIFICATION_AGENT,
            input_data=comprehensive_context
        )
        
        response = await agent.process(request)
        
        assert response.success
        assert response.confidence > 0.7
        assert "executive_summary" in response.output_data
        assert "problem_statement" in response.output_data
        assert "proposed_solution" in response.output_data
        assert len(response.output_data["business_benefits"]) > 0
        assert len(response.output_data["success_criteria"]) > 0
    
    @pytest.mark.asyncio
    async def test_executive_summary_generation(self, agent):
        """Test executive summary generation"""
        context = {
            "project_description": {
                "project_title": "Customer Portal Implementation",
            },
            "cost_details": {
                "estimated_cost": 750000,
                "project_type_inferred": "software"
            },
            "roi_data": {
                "roi_percentage": 28.0
            },
            "user_context_text": "This project will improve customer experience and reduce support costs."
        }
        
        # Test internal method
        analysis = await agent._analyze_project_context(context)
        summary = agent._generate_executive_summary(analysis, context)
        
        assert len(summary) > 50
        assert "Customer Portal Implementation" in summary
        assert "750,000" in summary or "$750,000" in summary
        assert "28%" in summary
    
    @pytest.mark.asyncio
    async def test_problem_statement_generation(self, agent):
        """Test problem statement generation from context"""
        test_cases = [
            {
                "context": "Current system inefficiencies are causing delays and customer complaints.",
                "expected_keywords": ["inefficiencies", "delays", "challenges"],
                "description": "Identified problems from text"
            },
            {
                "context": "Software project for modernization",
                "project_type": "software",
                "expected_keywords": ["inefficiency", "systems", "competitive"],
                "description": "Template-based problem generation"
            }
        ]
        
        for test_case in test_cases:
            context = {
                "user_context_text": test_case["context"],
                "cost_details": {
                    "project_type_inferred": test_case.get("project_type", "software")
                }
            }
            
            analysis = await agent._analyze_project_context(context)
            problem_statement = agent._generate_problem_statement(analysis, context)
            
            assert len(problem_statement) >= 20
            # Check for business-relevant content
            assert any(word in problem_statement.lower() for word in ["challenge", "issue", "impact", "business"])
    
    @pytest.mark.asyncio
    async def test_business_benefits_identification(self, agent):
        """Test identification of business benefits"""
        context = {
            "user_context_text": "Project will improve productivity, reduce costs, and enhance customer satisfaction",
            "cost_details": {
                "project_type_inferred": "software"
            },
            "roi_data": {
                "roi_percentage": 22.0,
                "payback_period_months": 20
            },
            "project_description": {
                "business_objectives": ["Improve efficiency", "Cost reduction"]
            }
        }
        
        analysis = await agent._analyze_project_context(context)
        benefits = agent._identify_business_benefits(analysis, context)
        
        assert len(benefits) > 0
        assert len(benefits) <= 6  # Should limit to 6 benefits
        
        # Should include ROI-related benefits for good ROI
        benefits_text = " ".join(benefits).lower()
        assert "return on investment" in benefits_text or "payback" in benefits_text
    
    @pytest.mark.asyncio
    async def test_financial_impact_analysis(self, agent):
        """Test financial impact analysis"""
        context = {
            "cost_details": {
                "estimated_cost": 1200000
            },
            "roi_data": {
                "roi_percentage": 18.5,
                "payback_period_months": 32,
                "benefits_breakdown": {
                    "total_annual_benefits": 400000
                }
            }
        }
        
        analysis = await agent._analyze_project_context(context)
        financial_impact = agent._analyze_financial_impact(analysis, context)
        
        assert len(financial_impact) > 50
        assert "$1,200,000" in financial_impact
        assert "18.5%" in financial_impact
        assert "400,000" in financial_impact or "$400,000" in financial_impact
        assert "2.7 years" in financial_impact or "32 months" in financial_impact
    
    @pytest.mark.asyncio
    async def test_strategic_alignment_assessment(self, agent):
        """Test strategic alignment assessment"""
        test_cases = [
            {
                "context": "Digital transformation initiative with cloud migration and automation",
                "expected_themes": ["digital transformation", "operational excellence"],
                "description": "Digital transformation project"
            },
            {
                "context": "Customer experience improvement through better service delivery",
                "expected_themes": ["customer focus"],
                "description": "Customer-focused project"
            },
            {
                "context": "Cost reduction initiative to optimize operations and reduce expenses",
                "expected_themes": ["cost leadership", "operational excellence"],
                "description": "Cost optimization project"
            }
        ]
        
        for test_case in test_cases:
            context = {
                "user_context_text": test_case["context"],
                "cost_details": {"project_type_inferred": "software"}
            }
            
            analysis = await agent._analyze_project_context(context) 
            alignment = agent._assess_strategic_alignment(analysis, context)
            
            assert len(alignment) > 50
            assert "strategic" in alignment.lower()
            assert "organizational" in alignment.lower()
    
    @pytest.mark.asyncio
    async def test_risk_assessment_by_project_type(self, agent):
        """Test risk assessment varies by project type"""
        project_types = ["software", "infrastructure", "equipment", "unknown"]
        
        for project_type in project_types:
            context = {
                "user_context_text": f"{project_type} project implementation",
                "cost_details": {
                    "estimated_cost": 800000,
                    "project_type_inferred": project_type
                }
            }
            
            analysis = await agent._analyze_project_context(context)
            risk_assessment = agent._conduct_risk_assessment(analysis, context)
            
            assert len(risk_assessment) > 30
            assert "risk" in risk_assessment.lower()
            assert "mitigation" in risk_assessment.lower()
            
            # High-cost projects should mention enhanced governance
            if context["cost_details"]["estimated_cost"] > 1000000:
                assert "governance" in risk_assessment.lower() or "enhanced" in risk_assessment.lower()
    
    @pytest.mark.asyncio
    async def test_timeline_estimation(self, agent):
        """Test implementation timeline estimation"""
        test_cases = [
            {
                "project_type": "software",
                "cost": 300000,
                "expected_months": 6,
                "description": "Small software project"
            },
            {
                "project_type": "software", 
                "cost": 800000,
                "expected_months": 8,
                "description": "Large software project"
            },
            {
                "project_type": "infrastructure",
                "cost": 500000,
                "expected_months": 8,
                "description": "Medium infrastructure project"
            },
            {
                "project_type": "infrastructure",
                "cost": 1500000,
                "expected_months": 12,
                "description": "Large infrastructure project"
            }
        ]
        
        for test_case in test_cases:
            context = {
                "cost_details": {
                    "estimated_cost": test_case["cost"],
                    "project_type_inferred": test_case["project_type"]
                }
            }
            
            analysis = await agent._analyze_project_context(context)
            timeline = agent._estimate_timeline(analysis, context)
            
            assert str(test_case["expected_months"]) in timeline
            assert "months" in timeline.lower()
            assert "phases" in timeline.lower()
    
    @pytest.mark.asyncio
    async def test_success_criteria_definition(self, agent):
        """Test definition of success criteria"""
        context = {
            "cost_details": {
                "estimated_cost": 600000,
                "project_type_inferred": "software"
            },
            "roi_data": {
                "roi_percentage": 20.0,
                "payback_period_months": 36
            }
        }
        
        analysis = await agent._analyze_project_context(context)
        criteria = agent._define_success_criteria(analysis, context)
        
        assert len(criteria) > 0
        assert len(criteria) <= 5  # Should limit to 5 criteria
        
        # Should include financial criteria
        criteria_text = " ".join(criteria).lower()
        assert "20%" in criteria_text  # ROI percentage
        assert "36 months" in criteria_text  # Payback period
        
        # Should include operational criteria for software projects
        assert any("productivity" in criterion.lower() or "processing" in criterion.lower() for criterion in criteria)
    
    @pytest.mark.asyncio
    async def test_document_processing(self, agent):
        """Test processing with document attachments"""
        mock_files = [
            {
                "filename": "business_case.pdf",
                "content": "Business justification: This project addresses critical operational inefficiencies. Expected ROI of 25% with strong market alignment and competitive advantages."
            }
        ]
        
        with patch('agents.justification_agent.chunk_documents') as mock_chunk:
            mock_chunk.return_value = [
                {
                    "filename": "business_case.pdf",
                    "text": mock_files[0]["content"],
                    "chunk_id": 0
                }
            ]
            
            context = {
                "user_context_text": "Strategic business initiative",
                "files": mock_files,
                "cost_details": {"estimated_cost": 500000}
            }
            
            request = AgentRequest(
                agent_type=AgentType.JUSTIFICATION_AGENT,
                input_data=context
            )
            
            response = await agent.process(request)
            
            assert response.success
            assert response.confidence > 0.5  # Should have higher confidence with documents
            
            # Should incorporate document content
            justification_text = response.output_data["executive_summary"].lower()
            assert any(word in justification_text for word in ["business", "operational", "roi"])
    
    @pytest.mark.asyncio
    async def test_confidence_scoring(self, agent):
        """Test confidence scoring based on data completeness"""
        # High confidence - comprehensive data
        high_data_context = {
            "user_context_text": "A" * 400 + " Comprehensive business case with detailed analysis",
            "cost_details": {"estimated_cost": 750000},
            "roi_data": {"roi_percentage": 22.0, "payback_period_months": 30},
            "files": [{"filename": "doc.pdf", "content": "Business content"}]
        }
        
        # Low confidence - minimal data  
        low_data_context = {
            "user_context_text": "Simple project"
        }
        
        high_request = AgentRequest(
            agent_type=AgentType.JUSTIFICATION_AGENT,
            input_data=high_data_context
        )
        
        low_request = AgentRequest(
            agent_type=AgentType.JUSTIFICATION_AGENT,
            input_data=low_data_context
        )
        
        high_response = await agent.process(high_request)
        low_response = await agent.process(low_request)
        
        assert high_response.success and low_response.success
        assert high_response.confidence > low_response.confidence
    
    @pytest.mark.asyncio
    async def test_error_handling(self, agent):
        """Test error handling with invalid data"""
        with patch.object(agent, '_analyze_project_context', side_effect=Exception("Test error")):
            request = AgentRequest(
                agent_type=AgentType.JUSTIFICATION_AGENT,
                input_data={
                    "user_context_text": "test context"
                }
            )
            
            response = await agent.process(request)
            
            assert not response.success
            assert response.error_message is not None
            assert "error" in response.output_data
            assert response.output_data["confidence"] == 0.1
    
    def test_justification_templates(self, agent):
        """Test justification templates are properly configured"""
        # Verify all expected project types have templates
        expected_types = ["software", "infrastructure", "equipment", "technology"]
        
        for project_type in expected_types:
            assert project_type in agent.JUSTIFICATION_TEMPLATES
            template = agent.JUSTIFICATION_TEMPLATES[project_type]
            
            assert "problem_keywords" in template
            assert "solution_benefits" in template
            assert "risks" in template
            assert len(template["problem_keywords"]) > 0
            assert len(template["solution_benefits"]) > 0
            assert len(template["risks"]) > 0
    
    def test_financial_impact_templates(self, agent):
        """Test financial impact templates"""
        templates = agent.FINANCIAL_IMPACT_TEMPLATES
        
        assert "cost_reduction" in templates
        assert "revenue_increase" in templates
        assert "productivity_gain" in templates
        assert "cost_avoidance" in templates
        
        # Verify templates have placeholders
        for template in templates.values():
            assert "{" in template and "}" in template
    
    def test_strategic_frameworks(self, agent):
        """Test strategic frameworks are defined"""
        frameworks = agent.STRATEGIC_FRAMEWORKS
        
        assert len(frameworks) > 0
        assert "operational excellence" in frameworks
        assert "customer focus" in frameworks
        assert "innovation" in frameworks
        assert "digital transformation" in frameworks
    
    @pytest.mark.asyncio
    async def test_problem_extraction_patterns(self, agent):
        """Test problem extraction from text"""
        test_text = "The main problem is system downtime. Current issues include poor performance and high maintenance costs. We struggle with outdated technology."
        
        problems = agent._extract_problems(test_text)
        
        assert len(problems) > 0
        assert len(problems) <= 3  # Should limit to 3 problems
        
        problems_text = " ".join(problems).lower()
        assert any(word in problems_text for word in ["downtime", "performance", "maintenance", "technology"])
    
    @pytest.mark.asyncio 
    async def test_benefit_extraction_patterns(self, agent):
        """Test benefit extraction from text"""
        test_text = "Benefits include improved efficiency and reduced costs. This will enhance customer satisfaction and increase productivity."
        
        benefits = agent._extract_benefits(test_text)
        
        assert len(benefits) > 0
        assert len(benefits) <= 4  # Should limit to 4 benefits
        
        benefits_text = " ".join(benefits).lower()
        assert any(word in benefits_text for word in ["efficiency", "costs", "satisfaction", "productivity"])
    
    def test_business_content_detection(self, agent):
        """Test business content detection"""
        business_text = "This project will improve ROI and reduce operational costs while enhancing competitive advantage"
        non_business_text = "The technical specifications include database schema and API endpoints"
        
        assert agent._contains_business_content(business_text)
        assert not agent._contains_business_content(non_business_text)
    
    @pytest.mark.asyncio
    async def test_performance_requirements(self, agent, performance_threshold):
        """Test performance requirements"""
        request = AgentRequest(
            agent_type=AgentType.JUSTIFICATION_AGENT,
            input_data={
                "user_context_text": "Business justification test project",
                "cost_details": {"estimated_cost": 500000}
            }
        )
        
        response = await agent.process(request)
        
        assert response.success
        assert response.processing_time_ms < performance_threshold["agent_processing_time_ms"]
    
    @pytest.mark.parametrize("project_type,expected_criteria", [
        ("software", ["productivity", "processing"]),
        ("infrastructure", ["uptime", "maintenance"]),
        ("equipment", ["capacity", "defect"]),
    ])
    @pytest.mark.asyncio
    async def test_project_specific_success_criteria(self, agent, project_type, expected_criteria):
        """Test project-specific success criteria generation"""
        context = {
            "cost_details": {
                "project_type_inferred": project_type
            }
        }
        
        analysis = await agent._analyze_project_context(context)
        criteria = agent._define_success_criteria(analysis, context)
        
        criteria_text = " ".join(criteria).lower()
        assert any(criterion in criteria_text for criterion in expected_criteria)
    
    @pytest.mark.asyncio
    async def test_structured_output_format(self, agent):
        """Test that output follows expected structure"""
        request = AgentRequest(
            agent_type=AgentType.JUSTIFICATION_AGENT,
            input_data={
                "user_context_text": "Business case for ERP system implementation",
                "cost_details": {"estimated_cost": 800000}
            }
        )
        
        response = await agent.process(request)
        
        assert response.success
        
        # Verify all expected fields are present
        required_fields = [
            "executive_summary", "problem_statement", "proposed_solution",
            "business_benefits", "financial_impact", "strategic_alignment",
            "risk_assessment", "implementation_timeline", "success_criteria",
            "confidence", "generation_method", "provenance", "snippets"
        ]
        
        for field in required_fields:
            assert field in response.output_data
        
        # Verify data types
        assert isinstance(response.output_data["business_benefits"], list)
        assert isinstance(response.output_data["success_criteria"], list)
        assert isinstance(response.output_data["confidence"], (int, float))
        assert isinstance(response.output_data["executive_summary"], str)
        assert isinstance(response.output_data["problem_statement"], str)