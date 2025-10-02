"""
Proposal templates and prompts for LLM interactions
"""

from typing import Dict, Any


class ProposalTemplates:
    """Prompt templates for proposal operations"""
    
    # Extraction prompts
    EXTRACT_PROPOSAL_FIELDS = """
    Analyze the following document and extract key proposal information:
    
    Document: {document_text}
    
    Extract the following fields:
    - Project Name
    - Budget Amount
    - Estimated Cost
    - Timeline (in months)
    - Description
    - Justification/Business Case
    - Key Risks
    - Expected ROI
    
    Return as structured JSON with confidence scores for each field.
    """
    
    # Generation prompts
    GENERATE_DESCRIPTION = """
    Generate a professional project description for:
    
    Project Name: {project_name}
    Budget: {budget}
    Category: {category}
    
    Create a 2-3 sentence description that:
    1. Clearly states the project objective
    2. Highlights key benefits
    3. Mentions expected outcomes
    
    Keep it concise and business-focused.
    """
    
    GENERATE_JUSTIFICATION = """
    Create a compelling business justification for:
    
    Project: {project_name}
    Description: {description}
    Budget: {budget}
    ROI: {roi}%
    
    Include:
    1. Business need/problem being solved
    2. Strategic alignment
    3. Expected benefits (quantified where possible)
    4. Risk of not proceeding
    
    Maximum 200 words.
    """
    
    GENERATE_ALTERNATIVES = """
    Generate {count} alternative {field_type} for:
    
    Current Value: {current_value}
    Context: {context}
    
    For each alternative provide:
    - The alternative value
    - Confidence score (0-1)
    - Brief reasoning
    
    Alternatives should be realistic and varied.
    """
    
    # Analysis prompts
    ANALYZE_RISKS = """
    Analyze potential risks for the following proposal:
    
    Project: {project_name}
    Budget: {budget}
    Timeline: {timeline_months} months
    Description: {description}
    
    Identify top 5 risks with:
    - Risk type (technical, financial, operational, compliance)
    - Description
    - Probability (High/Medium/Low)
    - Impact (High/Medium/Low)
    - Mitigation strategy
    
    Focus on realistic, actionable risks.
    """
    
    COMPARE_PROPOSALS = """
    Compare the following proposals:
    
    Proposal A:
    {proposal_a}
    
    Proposal B:
    {proposal_b}
    
    Provide analysis on:
    1. Cost efficiency
    2. ROI comparison
    3. Risk assessment
    4. Timeline feasibility
    5. Strategic alignment
    
    Recommend which proposal to prioritize and why.
    """
    
    # Validation prompts
    VALIDATE_BUDGET = """
    Validate the budget allocation for:
    
    Project: {project_name}
    Total Budget: {budget}
    Breakdown: {budget_breakdown}
    
    Check for:
    1. Reasonable allocation percentages
    2. Missing cost categories
    3. Potential cost overruns
    4. Contingency adequacy
    
    Provide specific recommendations for optimization.
    """
    
    VALIDATE_ROI = """
    Validate ROI calculations:
    
    Investment: {investment}
    Expected Returns: {returns}
    Timeline: {timeline_months} months
    Calculated ROI: {calculated_roi}%
    
    Verify:
    1. Calculation accuracy
    2. Assumption reasonableness
    3. Hidden costs consideration
    4. Risk adjustment
    
    Suggest adjustments if needed.
    """
    
    # Quick creation templates
    QUICK_PROPOSAL_TEMPLATES = {
        "it_infrastructure": {
            "name": "IT Infrastructure Upgrade",
            "description": "Modernization of IT infrastructure to improve performance, security, and scalability",
            "justification": "Critical for maintaining competitive advantage and ensuring business continuity",
            "typical_budget_range": (50000, 500000),
            "typical_timeline_months": (6, 18),
            "common_risks": [
                "Integration complexity",
                "System downtime",
                "User adoption",
                "Vendor dependencies"
            ]
        },
        "equipment_purchase": {
            "name": "Equipment Acquisition",
            "description": "Purchase of new equipment to expand production capacity or replace aging assets",
            "justification": "Required to meet growing demand and maintain operational efficiency",
            "typical_budget_range": (25000, 250000),
            "typical_timeline_months": (2, 6),
            "common_risks": [
                "Supplier delays",
                "Installation challenges",
                "Training requirements",
                "Maintenance costs"
            ]
        },
        "software_implementation": {
            "name": "Software Implementation",
            "description": "Implementation of new software solution to streamline operations and improve productivity",
            "justification": "Enable digital transformation and process automation for cost savings",
            "typical_budget_range": (30000, 300000),
            "typical_timeline_months": (3, 12),
            "common_risks": [
                "Data migration",
                "Integration issues",
                "User resistance",
                "Licensing complexity"
            ]
        },
        "facility_expansion": {
            "name": "Facility Expansion",
            "description": "Expansion of physical facilities to accommodate growth or new capabilities",
            "justification": "Support business growth and improve operational capacity",
            "typical_budget_range": (100000, 1000000),
            "typical_timeline_months": (12, 24),
            "common_risks": [
                "Construction delays",
                "Permit issues",
                "Cost overruns",
                "Environmental compliance"
            ]
        },
        "research_development": {
            "name": "R&D Initiative",
            "description": "Research and development project for new products or process improvements",
            "justification": "Drive innovation and maintain market leadership position",
            "typical_budget_range": (50000, 500000),
            "typical_timeline_months": (6, 24),
            "common_risks": [
                "Technical uncertainty",
                "Market acceptance",
                "IP protection",
                "Resource availability"
            ]
        }
    }
    
    @classmethod
    def get_template(cls, template_type: str) -> Dict[str, Any]:
        """Get a quick creation template by type"""
        return cls.QUICK_PROPOSAL_TEMPLATES.get(
            template_type,
            cls.QUICK_PROPOSAL_TEMPLATES["it_infrastructure"]
        )
    
    @classmethod
    def format_prompt(cls, template: str, **kwargs) -> str:
        """Format a prompt template with provided values"""
        return template.format(**kwargs)