"""
Integration tests for complete CapEx workflows

Tests the entire system working together from user input to final form generation.
"""

import pytest
import asyncio
from datetime import datetime

from orchestrator.capex_orchestrator import process_capex_auto_fill


class TestCompleteWorkflow:
    """Integration tests for complete CapEx processing workflows"""
    
    @pytest.mark.asyncio
    async def test_software_project_workflow(self, sample_user_context):
        """Test complete workflow for software development project"""
        result = await process_capex_auto_fill(
            files=[],
            user_context=sample_user_context
        )
        
        # Verify complete form generation
        assert "capex_form" in result
        form = result["capex_form"]
        
        # Check required fields are populated
        assert form.get("proposal_number") is not None
        assert form.get("project_name") is not None
        assert form.get("estimated_cost", 0) > 0
        assert form.get("roi_percentage", 0) >= 0
        assert form.get("department") is not None
        
        # Verify workflow metadata
        assert result.get("overall_confidence", 0) > 0.3
        assert len(result.get("completed_steps", [])) >= 5
        assert result.get("processing_time", 0) > 0
    
    @pytest.mark.asyncio
    async def test_infrastructure_project_workflow(self, sample_infrastructure_context):
        """Test complete workflow for infrastructure project"""
        result = await process_capex_auto_fill(
            files=[],
            user_context=sample_infrastructure_context
        )
        
        assert "capex_form" in result
        form = result["capex_form"]
        
        # Infrastructure projects should have higher costs
        assert form.get("estimated_cost", 0) >= 100000
        
        # Should identify as infrastructure project
        assert form.get("project_type") in ["infrastructure", "other"]
        
        # Should have business justification
        assert form.get("executive_summary") is not None
        assert form.get("risk_assessment") is not None
    
    @pytest.mark.asyncio
    async def test_equipment_project_workflow(self, sample_equipment_context):
        """Test complete workflow for equipment purchase"""
        result = await process_capex_auto_fill(
            files=[],
            user_context=sample_equipment_context
        )
        
        assert "capex_form" in result
        form = result["capex_form"]
        
        # Should extract proposal number if present
        proposal_number = form.get("proposal_number", "")
        assert proposal_number is not None
        
        # Should have financial analysis
        assert form.get("roi_percentage", 0) >= 0
        assert form.get("payback_period_months") is not None or form.get("payback_period_months") == 0
    
    @pytest.mark.asyncio
    async def test_workflow_with_multiple_files(self, sample_file_data):
        """Test workflow with multiple file inputs"""
        result = await process_capex_auto_fill(
            files=sample_file_data,
            user_context="Office renovation project with supporting documents"
        )
        
        assert "capex_form" in result
        form = result["capex_form"]
        
        # File processing should increase confidence
        assert result.get("overall_confidence", 0) > 0.4
        
        # Should extract information from files
        assert form.get("estimated_cost", 0) > 0
        
        # Should have fewer errors with file context
        errors = result.get("errors", [])
        assert len(errors) <= 2  # Allow some minor errors
    
    @pytest.mark.asyncio
    async def test_minimal_context_workflow(self):
        """Test workflow with minimal user context"""
        result = await process_capex_auto_fill(
            files=[],
            user_context="Need new equipment, budget around $100k"
        )
        
        assert "capex_form" in result
        form = result["capex_form"]
        
        # Should still generate complete form with fallbacks
        assert form.get("proposal_number") is not None
        assert form.get("project_name") is not None
        assert form.get("estimated_cost", 0) > 0
        
        # Confidence should be lower but still functional
        assert 0.2 <= result.get("overall_confidence", 0) <= 0.7
    
    @pytest.mark.asyncio
    async def test_rich_context_workflow(self):
        """Test workflow with comprehensive context"""
        rich_context = """
        Enterprise Resource Planning System Replacement
        Project Code: ERP-TRANSFORM-2024
        
        Executive Summary:
        Our current ERP system is 15 years old and no longer meets business needs.
        We propose implementing a modern cloud-based ERP solution.
        
        Financial Analysis:
        - Implementation cost: $2,200,000
        - Annual license fees: $400,000
        - Expected annual savings: $650,000
        - ROI: 29.5% annually
        - Payback period: 3.4 years
        
        Strategic Alignment:
        This project supports our digital transformation initiative.
        
        Risk Assessment:
        - Implementation risk: Medium
        - Change management: High
        - Technical risk: Low
        
        Timeline: 15 months total implementation
        """
        
        result = await process_capex_auto_fill(
            files=[],
            user_context=rich_context
        )
        
        assert "capex_form" in result
        form = result["capex_form"]
        
        # Rich context should yield high-quality results
        assert result.get("overall_confidence", 0) > 0.6
        
        # Should extract specific values
        assert form.get("estimated_cost", 0) >= 2000000
        assert "ERP" in form.get("project_name", "").upper()
        
        # Should have comprehensive business case
        assert len(form.get("business_benefits", [])) >= 2
        assert form.get("strategic_alignment") is not None
        assert form.get("risk_assessment") is not None
    
    @pytest.mark.asyncio
    async def test_concurrent_workflow_processing(self, sample_user_context):
        """Test system can handle concurrent workflow requests"""
        # Create multiple concurrent requests
        contexts = [
            f"{sample_user_context} - Request {i}"
            for i in range(3)
        ]
        
        # Process concurrently
        tasks = [
            process_capex_auto_fill(files=[], user_context=context)
            for context in contexts
        ]
        
        results = await asyncio.gather(*tasks)
        
        # All should succeed
        assert len(results) == 3
        assert all("capex_form" in result for result in results)
        
        # All should have unique proposal numbers
        proposal_numbers = [
            result["capex_form"].get("proposal_number")
            for result in results
        ]
        # Allow for some overlap but expect mostly unique
        unique_numbers = len(set(proposal_numbers))
        assert unique_numbers >= 2
    
    @pytest.mark.asyncio
    async def test_workflow_error_resilience(self):
        """Test workflow handles various error conditions gracefully"""
        error_test_cases = [
            "",  # Empty context
            "x" * 10000,  # Very long context
            "Special chars: !@#$%^&*()",  # Special characters
            "Multiple $$ amounts $100 and $200 and $300"  # Ambiguous costs
        ]
        
        for i, context in enumerate(error_test_cases):
            result = await process_capex_auto_fill(
                files=[],
                user_context=context
            )
            
            # Should always return some result
            assert "capex_form" in result or "error" in result
            
            if "capex_form" in result:
                form = result["capex_form"]
                # Basic fields should be populated
                assert form.get("proposal_number") is not None
                assert form.get("estimated_cost", 0) > 0
    
    @pytest.mark.asyncio
    async def test_workflow_performance_benchmarks(self, performance_threshold):
        """Test workflow meets performance benchmarks"""
        start_time = datetime.now()
        
        result = await process_capex_auto_fill(
            files=[],
            user_context="Performance benchmark test project with budget of $500,000"
        )
        
        total_time = (datetime.now() - start_time).total_seconds()
        
        # Should meet performance requirements
        assert total_time < performance_threshold["orchestrator_processing_time_s"]
        assert "capex_form" in result
        
        # Processing time should be recorded
        recorded_time = result.get("processing_time", 0)
        assert recorded_time > 0
        assert abs(recorded_time - total_time) < 1.0  # Should be close
    
    @pytest.mark.asyncio
    async def test_workflow_data_consistency(self):
        """Test data consistency across workflow steps"""
        result = await process_capex_auto_fill(
            files=[],
            user_context="Data consistency test: Software project costing $750,000 with 25% ROI"
        )
        
        assert "capex_form" in result
        form = result["capex_form"]
        
        # Data should be consistent across fields
        estimated_cost = form.get("estimated_cost", 0)
        roi_percentage = form.get("roi_percentage", 0)
        
        # If ROI is high, annual benefits should be reasonable
        if roi_percentage > 20:
            annual_benefits = form.get("annual_benefits")
            if annual_benefits:
                # ROI calculation should be roughly consistent
                calculated_roi = (annual_benefits / estimated_cost) * 100
                # Allow for some variation due to different calculation methods
                assert abs(calculated_roi - roi_percentage) < 50
    
    @pytest.mark.asyncio
    async def test_workflow_audit_trail(self):
        """Test workflow provides complete audit trail"""
        result = await process_capex_auto_fill(
            files=[],
            user_context="Audit trail test project"
        )
        
        assert "capex_form" in result
        
        # Should have audit information
        assert "completed_steps" in result
        assert "overall_confidence" in result
        assert "processing_time" in result
        
        # Form should have metadata
        form = result["capex_form"]
        assert form.get("generated_timestamp") is not None
        assert form.get("agent_versions") is not None
        
        # Should track any errors
        assert "errors" in result  # Even if empty list
    
    @pytest.mark.asyncio
    async def test_end_to_end_form_completeness(self):
        """Test that generated forms are complete and usable"""
        comprehensive_context = """
        Manufacturing Automation Project
        Department: Manufacturing
        Budget: $1,500,000
        
        Description: Implement robotic assembly line to increase production capacity by 40%.
        Expected benefits: $500,000 annual cost savings through reduced labor and improved quality.
        Timeline: 18 months implementation.
        
        Justification: Current manual processes are bottlenecks limiting growth.
        Strategic importance: Critical for meeting 2025 production targets.
        """
        
        result = await process_capex_auto_fill(
            files=[],
            user_context=comprehensive_context
        )
        
        assert "capex_form" in result
        form = result["capex_form"]
        
        # Check all major sections are populated
        required_fields = [
            "proposal_number", "project_name", "department", "estimated_cost",
            "roi_percentage", "project_summary", "executive_summary",
            "business_benefits", "risk_assessment"
        ]
        
        populated_fields = sum(1 for field in required_fields if form.get(field))
        assert populated_fields >= len(required_fields) * 0.8  # 80% completeness
        
        # Quality checks
        assert len(form.get("project_name", "")) > 5
        assert len(form.get("executive_summary", "")) > 20
        assert len(form.get("business_benefits", [])) >= 1