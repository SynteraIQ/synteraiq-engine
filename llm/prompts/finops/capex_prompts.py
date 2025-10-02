"""
CapEx (Capital Expenditure) Prompt Templates

Templates for analyzing, extracting, and processing CapEx proposals.
"""

from typing import Dict, Any, List
from ..templates import PromptTemplate
from ..chains import PromptChain, ChainStep, StepType
from ..examples import FewShotExample, ExampleSet


class CapExTemplates:
    """Collection of CapEx-related prompt templates"""
    
    # System prompts
    CAPEX_ANALYST_SYSTEM = """You are a senior CapEx analyst with expertise in capital expenditure planning, 
    financial analysis, and investment evaluation. You provide thorough, accurate analysis while considering 
    strategic alignment, ROI, risk factors, and compliance requirements. Always structure your responses 
    clearly and provide specific, actionable insights."""
    
    CAPEX_EXTRACTOR_SYSTEM = """You are a data extraction specialist focused on financial documents. 
    Extract only the requested information accurately. If information is not available, explicitly state 
    'NOT_FOUND'. Return data in the exact format requested."""
    
    @staticmethod
    def proposal_analysis() -> PromptTemplate:
        """Template for comprehensive CapEx proposal analysis"""
        return PromptTemplate(
            name="capex_proposal_analysis",
            template="""Analyze the following CapEx proposal in detail:

PROPOSAL INFORMATION:
{proposal_text}

FINANCIAL CONTEXT:
- Total CapEx Budget: ${total_budget}
- Budget Utilized YTD: ${budget_used}
- Strategic Priority Level: {priority_level}
- Department: {department}
- Fiscal Year: {fiscal_year}

ANALYSIS REQUIREMENTS:
1. Financial Assessment
   - Total cost breakdown and validation
   - ROI calculation and payback period
   - NPV at {discount_rate}% discount rate
   - Cost-benefit analysis

2. Strategic Alignment
   - Alignment with organizational goals
   - Impact on operational efficiency
   - Competitive advantage assessment

3. Risk Analysis
   - Technical risks
   - Financial risks
   - Implementation risks
   - Mitigation strategies

4. Compliance & Governance
   - Regulatory compliance check
   - Internal policy alignment
   - Approval requirements

5. Recommendations
   - Clear approve/reject/modify recommendation
   - Conditions or modifications if applicable
   - Alternative suggestions if rejected

Please provide your analysis in a structured format with clear sections and bullet points.""",
            required_variables={
                "proposal_text", "total_budget", "budget_used",
                "priority_level", "department", "fiscal_year", "discount_rate"
            },
            default_values={
                "discount_rate": 10,
                "priority_level": "Medium",
                "fiscal_year": "2024"
            },
            system_prompt=CAPEX_ANALYST_SYSTEM,
            temperature=0.3,
            max_tokens=2000
        )
    
    @staticmethod
    def proposal_extraction() -> PromptTemplate:
        """Template for extracting structured data from CapEx proposals"""
        return PromptTemplate(
            name="capex_proposal_extraction",
            template="""Extract the following information from the CapEx proposal document:

DOCUMENT:
{document_content}

EXTRACT THE FOLLOWING FIELDS:
1. Project Information
   - Project name
   - Project description
   - Project category (IT/Facilities/Equipment/Other)
   - Implementation timeline
   - Department/requestor

2. Financial Details
   - Total cost estimate
   - Cost breakdown by category:
     * Hardware/Equipment
     * Software/Licenses
     * Services/Consulting
     * Training
     * Maintenance
     * Other
   - Payment schedule
   - Funding source

3. Business Justification
   - Business need/problem statement
   - Expected benefits (quantified if possible)
   - ROI estimate
   - Payback period
   - Success metrics/KPIs

4. Risk & Dependencies
   - Key risks identified
   - Dependencies on other projects
   - Required resources

Return the extracted information in the following JSON format:
```json
{{
    "project_info": {{
        "name": "",
        "description": "",
        "category": "",
        "timeline": "",
        "department": ""
    }},
    "financial": {{
        "total_cost": 0,
        "cost_breakdown": {{}},
        "payment_schedule": "",
        "funding_source": ""
    }},
    "justification": {{
        "business_need": "",
        "benefits": [],
        "roi_estimate": "",
        "payback_period": "",
        "success_metrics": []
    }},
    "risks_dependencies": {{
        "risks": [],
        "dependencies": [],
        "required_resources": []
    }}
}}
```

If any field cannot be found, use "NOT_FOUND" for strings, -1 for numbers, and empty arrays for lists.""",
            required_variables={"document_content"},
            system_prompt=CapExTemplates.CAPEX_EXTRACTOR_SYSTEM,
            output_format="json",
            temperature=0.1,
            max_tokens=1500
        )
    
    @staticmethod
    def approval_recommendation() -> PromptTemplate:
        """Template for generating approval recommendations"""
        return PromptTemplate(
            name="capex_approval_recommendation",
            template="""Based on the following analysis, provide a clear approval recommendation:

PROPOSAL SUMMARY:
{proposal_summary}

FINANCIAL ANALYSIS:
{financial_analysis}

RISK ASSESSMENT:
{risk_assessment}

STRATEGIC ALIGNMENT SCORE: {alignment_score}/10

DECISION CRITERIA:
- Minimum ROI Threshold: {min_roi}%
- Maximum Payback Period: {max_payback} years
- Budget Available: ${available_budget}
- Risk Tolerance: {risk_tolerance}

Generate a recommendation that includes:

1. DECISION: [APPROVE / APPROVE WITH CONDITIONS / DEFER / REJECT]

2. RATIONALE:
   - Key factors supporting the decision
   - Critical considerations

3. CONDITIONS (if applicable):
   - Specific conditions that must be met
   - Modifications required

4. NEXT STEPS:
   - Immediate actions required
   - Timeline for implementation/resubmission

5. EXECUTIVE SUMMARY:
   - One paragraph summary for executive review

Format your response clearly with headers and bullet points.""",
            required_variables={
                "proposal_summary", "financial_analysis", "risk_assessment",
                "alignment_score", "min_roi", "max_payback",
                "available_budget", "risk_tolerance"
            },
            default_values={
                "min_roi": 15,
                "max_payback": 3,
                "risk_tolerance": "Medium"
            },
            system_prompt=CAPEX_ANALYST_SYSTEM,
            temperature=0.2,
            max_tokens=1000
        )
    
    @staticmethod
    def budget_impact_analysis() -> PromptTemplate:
        """Template for analyzing budget impact"""
        return PromptTemplate(
            name="capex_budget_impact",
            template="""Analyze the budget impact of this CapEx request:

CURRENT BUDGET STATUS:
- Total Annual Budget: ${annual_budget}
- Allocated to Date: ${allocated_amount}
- Committed but Unspent: ${committed_amount}
- Available Balance: ${available_balance}

PROPOSED EXPENDITURE:
- Request Amount: ${request_amount}
- Project: {project_name}
- Category: {category}
- Priority: {priority}

OTHER PENDING REQUESTS:
{pending_requests}

HISTORICAL CONTEXT:
- Previous Year Spend: ${previous_year_spend}
- Previous Year Utilization: {previous_utilization}%
- Current Year Target Utilization: {target_utilization}%

Provide analysis covering:

1. IMMEDIATE IMPACT:
   - Effect on available budget
   - Percentage of remaining budget
   - Impact on budget utilization rate

2. PORTFOLIO IMPACT:
   - Effect on other planned projects
   - Trade-offs required
   - Reallocation recommendations

3. TIMING CONSIDERATIONS:
   - Optimal timing for approval
   - Cash flow implications
   - Fiscal year considerations

4. RECOMMENDATIONS:
   - Approval/deferral recommendation
   - Alternative funding options
   - Budget optimization strategies""",
            required_variables={
                "annual_budget", "allocated_amount", "committed_amount",
                "available_balance", "request_amount", "project_name",
                "category", "priority", "pending_requests",
                "previous_year_spend", "previous_utilization", "target_utilization"
            },
            system_prompt=CAPEX_ANALYST_SYSTEM,
            temperature=0.3,
            max_tokens=1200
        )


class CapExProposalAnalyzer:
    """Specialized analyzer for CapEx proposals"""
    
    def __init__(self):
        self.templates = CapExTemplates()
        self.examples = self._load_examples()
    
    def _load_examples(self) -> ExampleSet:
        """Load few-shot examples for CapEx analysis"""
        example_set = ExampleSet(
            name="capex_analysis_examples",
            description="Examples of CapEx proposal analysis",
            selection_strategy="quality"
        )
        
        # Example 1: IT Infrastructure
        example_set.add_example(FewShotExample(
            example_id="capex_ex_1",
            input_text="Analyze CapEx proposal: Server infrastructure upgrade, $500,000, expected 30% performance improvement",
            output_text="""FINANCIAL ASSESSMENT:
- Total Cost: $500,000 (validated against market rates)
- ROI: Estimated 25% based on efficiency gains
- Payback Period: 2.4 years
- NPV (10%): $187,000

RECOMMENDATION: APPROVE WITH CONDITIONS
- Condition: Phased implementation to minimize disruption
- Monitor performance metrics quarterly""",
            explanation="Standard IT infrastructure analysis with clear metrics",
            category="IT",
            quality_score=0.95
        ))
        
        # Example 2: Facilities
        example_set.add_example(FewShotExample(
            example_id="capex_ex_2",
            input_text="Analyze CapEx proposal: Office renovation, $200,000, improve employee satisfaction",
            output_text="""FINANCIAL ASSESSMENT:
- Total Cost: $200,000
- ROI: Indirect (employee retention, productivity)
- Payback Period: Not directly quantifiable
- Qualitative benefits: Employee satisfaction, brand image

RECOMMENDATION: DEFER
- Current budget constraints
- Suggest partial renovation of critical areas only""",
            explanation="Facilities project with qualitative benefits",
            category="Facilities",
            quality_score=0.90
        ))
        
        return example_set
    
    def analyze_proposal(self, proposal_data: Dict[str, Any]) -> PromptTemplate:
        """Get configured template for proposal analysis"""
        template = self.templates.proposal_analysis()
        
        # Add examples if available
        if self.examples.examples:
            selected = self.examples.select_examples(count=2)
            for ex in selected:
                template.add_example(ex.input_text, ex.output_text, ex.explanation)
        
        return template


class CapExExtractor:
    """Specialized extractor for CapEx documents"""
    
    def __init__(self):
        self.extraction_template = CapExTemplates.proposal_extraction()
        self.validation_rules = self._setup_validation()
    
    def _setup_validation(self) -> Dict[str, Any]:
        """Setup validation rules for extracted data"""
        return {
            "required_fields": [
                "project_info.name",
                "financial.total_cost",
                "justification.business_need"
            ],
            "value_ranges": {
                "financial.total_cost": (0, 100000000),  # 0 to 100M
                "justification.roi_estimate": (-100, 1000),  # -100% to 1000%
            },
            "valid_categories": [
                "IT", "Facilities", "Equipment", "Infrastructure", "Other"
            ]
        }
    
    def validate_extraction(self, extracted_data: Dict[str, Any]) -> List[str]:
        """Validate extracted data against rules"""
        issues = []
        
        # Check required fields
        for field_path in self.validation_rules["required_fields"]:
            value = self._get_nested_value(extracted_data, field_path)
            if value in [None, "NOT_FOUND", "", -1]:
                issues.append(f"Missing required field: {field_path}")
        
        # Check value ranges
        for field_path, (min_val, max_val) in self.validation_rules["value_ranges"].items():
            value = self._get_nested_value(extracted_data, field_path)
            if isinstance(value, (int, float)) and not (min_val <= value <= max_val):
                issues.append(f"Value out of range for {field_path}: {value}")
        
        return issues
    
    def _get_nested_value(self, data: Dict, path: str) -> Any:
        """Get value from nested dictionary using dot notation"""
        keys = path.split(".")
        value = data
        for key in keys:
            if isinstance(value, dict):
                value = value.get(key)
            else:
                return None
        return value


class CapExApprovalChain:
    """Multi-step approval chain for CapEx proposals"""
    
    @staticmethod
    def create_approval_chain() -> PromptChain:
        """Create a complete CapEx approval chain"""
        chain = PromptChain(
            name="capex_approval_chain",
            description="Complete CapEx proposal evaluation and approval chain"
        )
        
        # Step 1: Extract proposal data
        chain.add_step(ChainStep(
            step_id="extract",
            name="Extract Proposal Data",
            step_type=StepType.EXTRACTION,
            prompt_template=CapExTemplates.proposal_extraction().template,
            system_prompt=CapExTemplates.CAPEX_EXTRACTOR_SYSTEM,
            temperature=0.1,
            output_format="json"
        ))
        
        # Step 2: Financial analysis
        chain.add_step(ChainStep(
            step_id="analyze_financial",
            name="Financial Analysis",
            step_type=StepType.ANALYSIS,
            prompt_template="""Based on the extracted data:
{extract_output}

Perform detailed financial analysis including:
1. Validate cost estimates against benchmarks
2. Calculate ROI, NPV, and payback period
3. Assess financial risks
4. Compare with alternative solutions

Provide structured analysis with specific numbers and calculations.""",
            depends_on=["extract"],
            system_prompt=CapExTemplates.CAPEX_ANALYST_SYSTEM,
            temperature=0.3
        ))
        
        # Step 3: Risk assessment
        chain.add_step(ChainStep(
            step_id="assess_risk",
            name="Risk Assessment",
            step_type=StepType.ANALYSIS,
            prompt_template="""Based on the proposal and financial analysis:
Proposal: {extract_output}
Financial Analysis: {analyze_financial_output}

Conduct comprehensive risk assessment:
1. Technical risks and mitigation
2. Financial risks and contingencies
3. Operational risks
4. Compliance and regulatory risks
5. Overall risk score (1-10)

Provide risk matrix and mitigation strategies.""",
            depends_on=["extract", "analyze_financial"],
            system_prompt=CapExTemplates.CAPEX_ANALYST_SYSTEM,
            temperature=0.3
        ))
        
        # Step 4: Generate recommendation
        chain.add_step(ChainStep(
            step_id="recommend",
            name="Generate Recommendation",
            step_type=StepType.DECISION,
            prompt_template=CapExTemplates.approval_recommendation().template,
            depends_on=["extract", "analyze_financial", "assess_risk"],
            system_prompt=CapExTemplates.CAPEX_ANALYST_SYSTEM,
            temperature=0.2
        ))
        
        # Step 5: Create executive summary
        chain.add_step(ChainStep(
            step_id="summarize",
            name="Executive Summary",
            step_type=StepType.SUMMARY,
            prompt_template="""Create a concise executive summary based on the complete analysis:

Proposal Data: {extract_output}
Financial Analysis: {analyze_financial_output}
Risk Assessment: {assess_risk_output}
Recommendation: {recommend_output}

Create a 1-page executive summary that includes:
1. Proposal overview (2-3 sentences)
2. Key financial metrics (bullet points)
3. Critical risks and mitigations
4. Clear recommendation with rationale
5. Next steps and timeline

Keep it concise and focused on decision-making.""",
            depends_on=["extract", "analyze_financial", "assess_risk", "recommend"],
            temperature=0.3,
            max_tokens=500
        ))
        
        return chain