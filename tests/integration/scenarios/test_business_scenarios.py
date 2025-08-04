"""
Integration tests for specific business scenarios

Tests realistic business use cases and domain-specific requirements.
"""

import pytest
import asyncio

from orchestrator.capex_orchestrator import process_capex_auto_fill


class TestBusinessScenarios:
    """Integration tests for realistic business scenarios"""
    
    @pytest.mark.asyncio
    async def test_software_development_scenario(self):
        """Test typical software development CapEx request"""
        context = """
        Customer Relationship Management System Replacement
        
        Current Situation:
        Our 10-year-old CRM system is causing productivity issues and customer complaints.
        The system frequently crashes and lacks modern features like mobile access.
        
        Proposed Solution:
        Implement Salesforce Enterprise edition with custom integrations.
        Includes data migration, user training, and ongoing support.
        
        Financial Details:
        - Software licenses: $400,000
        - Implementation services: $200,000
        - Training and change management: $100,000
        - Total project cost: $700,000
        
        Expected Benefits:
        - 30% improvement in sales team productivity
        - 25% reduction in customer response time
        - Annual savings: $250,000 from improved efficiency
        
        Department: Sales & Marketing
        Requested by: VP of Sales
        Timeline: 12 months
        """
        
        result = await process_capex_auto_fill(files=[], user_context=context)
        
        assert "capex_form" in result
        form = result["capex_form"]
        
        # Should extract project details accurately
        assert "CRM" in form.get("project_name", "").upper()
        assert form.get("estimated_cost", 0) >= 600000
        assert form.get("department") in ["Sales", "Marketing", "Sales & Marketing", "General"]
        
        # Should calculate reasonable ROI
        roi = form.get("roi_percentage", 0)
        assert roi > 15  # Should be profitable
        
        # Should identify key benefits
        benefits = form.get("business_benefits", [])
        assert len(benefits) >= 2
    
    @pytest.mark.asyncio
    async def test_manufacturing_equipment_scenario(self):
        """Test manufacturing equipment purchase scenario"""
        context = """
        CNC Machining Center Acquisition
        Proposal Number: MFG-2024-078
        
        Equipment Specifications:
        - 5-axis CNC machining center with automatic tool changer
        - Precision: ±0.001" tolerance
        - Production capacity: 24/7 lights-out operation
        
        Cost Breakdown:
        - Equipment purchase: $850,000
        - Installation and setup: $75,000
        - Training and certification: $25,000
        - Total investment: $950,000
        
        Business Case:
        Current bottleneck in machining department limiting production by 20%.
        New equipment will eliminate bottleneck and improve quality.
        
        Financial Impact:
        - Increased production value: $300,000 annually
        - Quality improvement savings: $50,000 annually
        - Reduced overtime costs: $100,000 annually
        - Total annual benefits: $450,000
        
        Payback period: 2.1 years
        ROI: 47% annually
        
        Department: Manufacturing
        Urgency: High - customer orders being delayed
        """
        
        result = await process_capex_auto_fill(files=[], user_context=context)
        
        assert "capex_form" in result
        form = result["capex_form"]
        
        # Should extract proposal number
        proposal = form.get("proposal_number", "")
        assert "MFG-2024-078" in proposal or "MFG" in proposal
        
        # Should recognize as equipment purchase
        assert form.get("project_type") in ["equipment", "other"]
        
        # Should extract accurate costs
        assert 900000 <= form.get("estimated_cost", 0) <= 1000000
        
        # Should calculate ROI close to stated value
        roi = form.get("roi_percentage", 0)
        assert 35 <= roi <= 55  # Allow range around 47%
    
    @pytest.mark.asyncio
    async def test_infrastructure_modernization_scenario(self):
        """Test IT infrastructure modernization scenario"""
        context = """
        Data Center Infrastructure Modernization Initiative
        
        Project Overview:
        Replace aging data center infrastructure to support digital transformation.
        Current equipment is 8+ years old and reaching end-of-life.
        
        Scope of Work:
        1. Server virtualization (50 physical to 10 virtual servers)
        2. Network equipment upgrade (switches, routers, firewalls)
        3. Storage system replacement (SAN upgrade)
        4. Backup and disaster recovery enhancement
        5. Cloud integration capabilities
        
        Investment Requirements:
        - Hardware and software: $2,800,000
        - Professional services: $400,000
        - Project management: $200,000
        - Total budget: $3,400,000
        
        Expected Outcomes:
        - 40% reduction in power consumption ($150,000 annually)
        - 60% reduction in maintenance costs ($200,000 annually)
        - Improved system reliability (99.9% uptime target)
        - Enhanced security and compliance posture
        - Platform for future digital initiatives
        
        Department: Information Technology
        Project duration: 18 months
        Priority: Critical for business continuity
        """
        
        result = await process_capex_auto_fill(files=[], user_context=context)
        
        assert "capex_form" in result
        form = result["capex_form"]
        
        # Should handle large infrastructure projects
        assert form.get("estimated_cost", 0) >= 3000000
        
        # Should identify as infrastructure
        project_type = form.get("project_type", "")
        assert project_type in ["infrastructure", "technology", "other"]
        
        # Should recognize IT department
        assert form.get("department") in ["IT", "Information Technology", "Technology", "General"]
        
        # Should have comprehensive business case
        assert len(form.get("business_benefits", [])) >= 3
        assert len(form.get("executive_summary", "")) > 50
    
    @pytest.mark.asyncio
    async def test_facility_construction_scenario(self):
        """Test facility construction/renovation scenario"""
        context = """
        Office Expansion and Renovation Project
        
        Background:
        Current office space is at 95% capacity, limiting hiring and growth.
        Need to expand to accommodate 50 additional employees over next 2 years.
        
        Project Details:
        - Lease additional 10,000 sq ft adjacent space
        - Renovate existing 15,000 sq ft for open collaboration
        - Install modern HVAC, lighting, and technology infrastructure
        - Create flexible meeting spaces and collaboration areas
        
        Cost Estimates:
        - Leasehold improvements: $1,200,000
        - Furniture and equipment: $300,000
        - Technology infrastructure: $200,000
        - Project contingency (10%): $170,000
        - Total project cost: $1,870,000
        
        Business Benefits:
        - Enable hiring of 50 new employees (revenue impact: $5M annually)
        - Improve employee satisfaction and retention
        - Enhanced collaboration and productivity
        - Modern workspace supporting hybrid work model
        
        Department: Facilities & Operations
        Expected completion: 8 months
        """
        
        result = await process_capex_auto_fill(files=[], user_context=context)
        
        assert "capex_form" in result
        form = result["capex_form"]
        
        # Should categorize as building/facility project
        project_type = form.get("project_type", "")
        assert project_type in ["building", "facility", "other"]
        
        # Should extract reasonable cost
        cost = form.get("estimated_cost", 0)
        assert 1500000 <= cost <= 2000000
        
        # Should recognize facilities department
        dept = form.get("department", "")
        assert dept in ["Facilities", "Operations", "Facilities & Operations", "General"]
        
        # Should identify growth/expansion benefits
        benefits = form.get("business_benefits", [])
        benefit_text = " ".join(benefits).lower()
        assert any(word in benefit_text for word in ["growth", "hiring", "expansion", "productivity"])
    
    @pytest.mark.asyncio
    async def test_regulatory_compliance_scenario(self):
        """Test regulatory compliance project scenario"""
        context = """
        GDPR Compliance and Data Security Enhancement
        
        Compliance Requirement:
        Must implement comprehensive data protection measures to maintain
        European market access and avoid regulatory penalties.
        
        Project Components:
        1. Data classification and inventory system
        2. Encryption for data at rest and in transit
        3. Access control and identity management upgrade
        4. Data breach detection and response system
        5. Employee training and policy updates
        6. Third-party security assessment
        
        Financial Requirements:
        - Security software licenses: $400,000
        - Professional services: $300,000
        - Internal resource allocation: $200,000
        - Ongoing annual costs: $150,000
        - Total first-year investment: $900,000
        
        Risk Mitigation:
        - Avoid potential fines (up to 4% of global revenue)
        - Maintain customer trust and market position
        - Reduce cyber security risk exposure
        - Competitive advantage in data-sensitive markets
        
        Department: Information Security
        Regulatory deadline: 6 months
        """
        
        result = await process_capex_auto_fill(files=[], user_context=context)
        
        assert "capex_form" in result
        form = result["capex_form"]
        
        # Should extract compliance project details
        project_name = form.get("project_name", "").lower()
        assert any(word in project_name for word in ["compliance", "security", "gdpr", "data"])
        
        # Should recognize security department
        dept = form.get("department", "")
        assert dept in ["Security", "IT", "Information Security", "General"]
        
        # Should understand risk mitigation value
        justification = form.get("risk_assessment", "")
        assert len(justification) > 30  # Should have risk assessment
    
    @pytest.mark.asyncio  
    async def test_multi_phase_project_scenario(self):
        """Test complex multi-phase project scenario"""
        context = """
        Digital Transformation Initiative - Phase 1
        
        Strategic Overview:
        3-year enterprise-wide digital transformation program.
        Phase 1 focuses on core infrastructure and customer-facing systems.
        
        Phase 1 Scope (Year 1):
        - Cloud migration planning and initial workloads
        - Customer portal redesign and mobile app
        - Sales and marketing automation platform
        - Data analytics and reporting infrastructure
        
        Phase 1 Investment:
        - Cloud infrastructure: $800,000
        - Application development: $1,200,000
        - Data platform: $600,000
        - Change management: $400,000
        - Phase 1 total: $3,000,000
        
        Future Phases:
        - Phase 2 (Year 2): Operations and supply chain - $2,500,000
        - Phase 3 (Year 3): Advanced analytics and AI - $1,500,000
        - Total program cost: $7,000,000
        
        Phase 1 Expected Returns:
        - Customer acquisition improvement: $500,000 annually
        - Sales process efficiency: $300,000 annually
        - Marketing ROI improvement: $200,000 annually
        - Total Phase 1 benefits: $1,000,000 annually
        
        Strategic Impact:
        - Foundation for future digital capabilities
        - Competitive advantage in digital customer experience
        - Data-driven decision making capabilities
        
        Department: Digital Transformation Office
        Executive Sponsor: Chief Digital Officer
        """
        
        result = await process_capex_auto_fill(files=[], user_context=context)
        
        assert "capex_form" in result
        form = result["capex_form"]
        
        # Should focus on Phase 1 costs
        cost = form.get("estimated_cost", 0)
        assert 2800000 <= cost <= 3200000  # Should be Phase 1 cost, not total program
        
        # Should recognize digital/technology project
        project_type = form.get("project_type", "")
        assert project_type in ["software", "technology", "other"]
        
        # Should calculate reasonable ROI for Phase 1
        roi = form.get("roi_percentage", 0)
        assert roi > 20  # Should show good returns
        
        # Should recognize strategic importance
        strategic_alignment = form.get("strategic_alignment", "")
        assert len(strategic_alignment) > 50
    
    @pytest.mark.asyncio
    async def test_cost_reduction_scenario(self):
        """Test cost reduction/efficiency project scenario"""
        context = """
        Energy Efficiency and Cost Reduction Program
        
        Current State:
        Annual energy costs of $2.4M are 15% above industry benchmark.
        Aging HVAC and lighting systems are inefficient and require frequent maintenance.
        
        Proposed Improvements:
        1. LED lighting conversion (all facilities)
        2. Smart HVAC controls and zone management
        3. Solar panel installation (roof-mounted system)
        4. Energy monitoring and management system
        5. Employee awareness and behavior program
        
        Investment Breakdown:
        - LED lighting retrofit: $150,000
        - HVAC system upgrades: $300,000
        - Solar panel system: $400,000
        - Energy management software: $50,000
        - Installation and commissioning: $100,000
        - Total investment: $1,000,000
        
        Projected Savings:
        - Electricity cost reduction: $300,000 annually
        - Maintenance cost reduction: $75,000 annually
        - Solar energy generation value: $125,000 annually
        - Total annual savings: $500,000
        
        Additional Benefits:
        - Improved employee comfort and productivity
        - Corporate sustainability goals achievement
        - Potential tax incentives and rebates
        - Enhanced company reputation
        
        Payback period: 2 years
        ROI: 50% annually after payback
        
        Department: Facilities Management
        Environmental impact: 30% reduction in carbon footprint
        """
        
        result = await process_capex_auto_fill(files=[], user_context=context)
        
        assert "capex_form" in result
        form = result["capex_form"]
        
        # Should identify as cost reduction project
        project_name = form.get("project_name", "").lower()
        assert any(word in project_name for word in ["energy", "efficiency", "cost", "reduction"])
        
        # Should extract accurate investment
        cost = form.get("estimated_cost", 0)
        assert 900000 <= cost <= 1100000
        
        # Should calculate strong ROI
        roi = form.get("roi_percentage", 0)
        assert roi > 40  # Should show excellent returns
        
        # Should recognize facilities department
        dept = form.get("department", "")
        assert dept in ["Facilities", "Facilities Management", "Operations", "General"]
        
        # Should highlight cost savings benefits
        benefits = form.get("business_benefits", [])
        benefit_text = " ".join(benefits).lower()
        assert any(word in benefit_text for word in ["savings", "cost", "efficiency", "reduction"])