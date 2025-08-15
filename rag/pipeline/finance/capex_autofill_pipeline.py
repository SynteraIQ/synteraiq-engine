# rag/pipeline/finance/capex_autofill_pipeline.py
"""
CapEx Autofill Pipeline - Specialized pipeline for CapEx form autofilling.

This is a SPECIFIC implementation of the autofill pipeline for CapEx documents.
It knows about CapEx-specific fields, agents, and business logic.
"""

import logging
from typing import Dict, List, Optional
from dataclasses import dataclass

from ..autofill_pipeline import AutofillPipeline, AutofillResult
from ...ingestion.chunkers.base_chunker import Chunk

from orchestrator.plan import Plan, Step, NodeKind, ExecutionMode, RetryPolicy

logger = logging.getLogger(__name__)


@dataclass 
class CapExFormFields:
    """CapEx form field definitions"""
    PROPOSAL_NUMBER = "proposal_number"
    PROJECT_NAME = "project_name"
    DESCRIPTION = "description"
    JUSTIFICATION = "justification"
    ESTIMATED_COST = "estimated_cost"
    ROI_PERCENTAGE = "roi_percentage"
    PAYBACK_PERIOD = "payback_period"
    DEPARTMENT = "department"
    PRIORITY = "priority"
    VENDOR = "vendor"
    TIMELINE = "timeline"
    RISKS = "risks"


class CapExFieldAnalyzer:
    """Analyzes chunks to determine which CapEx fields can be extracted"""
    
    @staticmethod
    def analyze(chunks: List[Chunk]) -> Dict[str, bool]:
        """
        Analyze chunks to determine field availability.
        
        Args:
            chunks: Document chunks
            
        Returns:
            Map of field_name → is_extractable
        """
        # Combine all text for analysis
        full_text = " ".join(c.text.lower() for c in chunks)
        
        # Check for financial content
        has_financial = any(c.metadata.is_financial for c in chunks)
        has_tables = any(c.metadata.contains_table for c in chunks)
        
        # Keywords for different fields
        cost_keywords = ["cost", "budget", "expense", "price", "investment"]
        roi_keywords = ["roi", "return", "payback", "benefit", "savings"]
        timeline_keywords = ["timeline", "schedule", "deadline", "milestone", "phase"]
        risk_keywords = ["risk", "challenge", "mitigation", "contingency"]
        
        return {
            CapExFormFields.PROPOSAL_NUMBER: True,  # Always generate
            CapExFormFields.PROJECT_NAME: "project" in full_text or "proposal" in full_text,
            CapExFormFields.DESCRIPTION: True,  # Always attempt
            CapExFormFields.JUSTIFICATION: "justif" in full_text or "reason" in full_text,
            CapExFormFields.ESTIMATED_COST: has_financial or any(k in full_text for k in cost_keywords),
            CapExFormFields.ROI_PERCENTAGE: any(k in full_text for k in roi_keywords),
            CapExFormFields.PAYBACK_PERIOD: "payback" in full_text or "recover" in full_text,
            CapExFormFields.DEPARTMENT: "department" in full_text or "dept" in full_text,
            CapExFormFields.PRIORITY: "priority" in full_text or "urgent" in full_text,
            CapExFormFields.VENDOR: "vendor" in full_text or "supplier" in full_text,
            CapExFormFields.TIMELINE: any(k in full_text for k in timeline_keywords),
            CapExFormFields.RISKS: any(k in full_text for k in risk_keywords)
        }


class CapExAutofillPipeline(AutofillPipeline):
    """
    CapEx-specific autofill pipeline.
    
    Specializes the generic autofill pipeline for CapEx forms with:
    - CapEx-specific field extraction
    - Financial calculations (ROI, payback)
    - Vendor and timeline extraction
    - Risk assessment
    """
    
    def __init__(self, *args, **kwargs):
        """Initialize CapEx autofill pipeline"""
        super().__init__(*args, **kwargs)
        self.field_analyzer = CapExFieldAnalyzer()
        
    def _build_extraction_plan(self, 
                               chunks: List[Chunk],
                               form_type: str) -> Plan:
        """
        Build CapEx-specific extraction plan.
        
        Creates orchestration steps for:
        1. Proposal number generation
        2. Cost extraction
        3. ROI calculation
        4. Description generation
        5. Justification writing
        6. Timeline extraction
        7. Risk identification
        
        Args:
            chunks: Document chunks
            form_type: Should be "capex"
            
        Returns:
            CapEx extraction plan
        """
        if form_type != "capex":
            raise ValueError(f"Expected form_type='capex', got '{form_type}'")
        
        # Analyze what fields can be extracted
        extractable = self.field_analyzer.analyze(chunks)
        
        steps = []
        
        # Step 1: Always generate proposal number
        steps.append(Step(
            id="capex_proposal_number",
            name="Generate CapEx Proposal Number",
            kind=NodeKind.AGENT,
            params={
                "agent": "proposal_number_generator",
                "field": CapExFormFields.PROPOSAL_NUMBER
            },
            retry_policy=RetryPolicy(max_attempts=2)
        ))
        
        # Step 2: Extract costs if financial content exists
        if extractable[CapExFormFields.ESTIMATED_COST]:
            steps.append(Step(
                id="capex_cost_extraction",
                name="Extract CapEx Costs",
                kind=NodeKind.AGENT,
                params={
                    "agent": "cost_estimator",
                    "field": CapExFormFields.ESTIMATED_COST,
                    "chunks": [c.to_dict() for c in chunks if c.metadata.is_financial][:5]
                },
                dependencies=["capex_proposal_number"],
                retry_policy=RetryPolicy(max_attempts=3),
                timeout=30.0
            ))
            
            # Step 3: Calculate ROI if costs exist
            if extractable[CapExFormFields.ROI_PERCENTAGE]:
                steps.append(Step(
                    id="capex_roi_calculation",
                    name="Calculate ROI",
                    kind=NodeKind.AGENT,
                    params={
                        "agent": "roi_calculator",
                        "fields": [CapExFormFields.ROI_PERCENTAGE, CapExFormFields.PAYBACK_PERIOD],
                        "chunks": [c.to_dict() for c in chunks if c.metadata.is_financial][:5]
                    },
                    dependencies=["capex_cost_extraction"],
                    retry_policy=RetryPolicy(max_attempts=2),
                    timeout=30.0
                ))
        
        # Step 4: Generate description
        steps.append(Step(
            id="capex_description",
            name="Generate CapEx Description",
            kind=NodeKind.AGENT,
            params={
                "agent": "description_generator",
                "field": CapExFormFields.DESCRIPTION,
                "chunks": [c.to_dict() for c in chunks[:3]]  # First few chunks
            },
            dependencies=["capex_proposal_number"],
            retry_policy=RetryPolicy(max_attempts=2),
            timeout=30.0
        ))
        
        # Step 5: Extract timeline if present
        if extractable[CapExFormFields.TIMELINE]:
            steps.append(Step(
                id="capex_timeline",
                name="Extract Timeline",
                kind=NodeKind.RAG,
                params={
                    "query": "project timeline schedule milestones phases",
                    "field": CapExFormFields.TIMELINE,
                    "chunks": chunks
                },
                dependencies=["capex_description"]
            ))
        
        # Step 6: Identify risks if discussed
        if extractable[CapExFormFields.RISKS]:
            steps.append(Step(
                id="capex_risks",
                name="Identify Risks",
                kind=NodeKind.RAG,
                params={
                    "query": "risks challenges mitigation contingency",
                    "field": CapExFormFields.RISKS,
                    "chunks": chunks
                },
                dependencies=["capex_description"]
            ))
        
        # Step 7: Generate justification (depends on all info)
        dependencies = ["capex_description"]
        if extractable[CapExFormFields.ESTIMATED_COST]:
            dependencies.append("capex_cost_extraction")
        if extractable[CapExFormFields.ROI_PERCENTAGE]:
            dependencies.append("capex_roi_calculation")
            
        steps.append(Step(
            id="capex_justification",
            name="Generate CapEx Justification",
            kind=NodeKind.AGENT,
            params={
                "agent": "justification_writer",
                "field": CapExFormFields.JUSTIFICATION,
                "chunks": [c.to_dict() for c in chunks[:5]]
            },
            dependencies=dependencies,
            retry_policy=RetryPolicy(max_attempts=2),
            timeout=30.0
        ))
        
        # Step 8: Final form assembly
        steps.append(Step(
            id="capex_form_assembly",
            name="Assemble CapEx Form",
            kind=NodeKind.TOOL,
            params={
                "tool": "form_assembler",
                "form_type": "capex",
                "validate": True
            },
            dependencies=[s.id for s in steps[:-1]],  # Depends on all previous
            retry_policy=RetryPolicy(max_attempts=1)
        ))
        
        return Plan(
            id=f"capex_extraction_{int(time.time())}",
            name="CapEx Form Extraction",
            steps=steps,
            execution_mode=ExecutionMode.ADAPTIVE  # Smart parallelization
        )
    
    async def process_capex_document(self,
                                    file_path: str,
                                    metadata: Optional[Dict] = None) -> AutofillResult:
        """
        Convenience method specifically for CapEx documents.
        
        Args:
            file_path: Path to CapEx document
            metadata: Optional metadata (user_id, account_id, etc.)
            
        Returns:
            AutofillResult with CapEx form data
        """
        return await self.process(
            file_path=file_path,
            form_type="capex",
            metadata=metadata
        )
    
    async def suggest_missing_fields(self,
                                    partial_form: Dict[str, Any]) -> Dict[str, Any]:
        """
        Use RAG to suggest values for missing CapEx fields.
        
        Args:
            partial_form: Partially filled CapEx form
            
        Returns:
            Suggested values for missing fields
        """
        suggestions = {}
        
        # Identify missing required fields
        required_fields = [
            CapExFormFields.PROPOSAL_NUMBER,
            CapExFormFields.DESCRIPTION,
            CapExFormFields.ESTIMATED_COST,
            CapExFormFields.JUSTIFICATION
        ]
        
        missing = [f for f in required_fields if not partial_form.get(f)]
        
        for field in missing:
            # Search for similar CapEx proposals
            query = f"CapEx {field} similar to {partial_form}"
            results = await self.search(
                query=query,
                top_k=5,
                filters={"form_type": "capex", "field": field}
            )
            
            if results:
                # Use most common value from similar proposals
                values = [r.get("metadata", {}).get(field) for r in results]
                values = [v for v in values if v]  # Filter None
                
                if values:
                    # For numeric fields, use average
                    if field in [CapExFormFields.ESTIMATED_COST, 
                                CapExFormFields.ROI_PERCENTAGE]:
                        suggestions[field] = sum(values) / len(values)
                    else:
                        # For text fields, use most recent
                        suggestions[field] = values[0]
        
        return suggestions
    
    def validate_capex_form(self, form_data: Dict[str, Any]) -> tuple[bool, List[str]]:
        """
        Validate CapEx form data.
        
        Args:
            form_data: CapEx form data
            
        Returns:
            Tuple of (is_valid, list_of_errors)
        """
        errors = []
        
        # Check required fields
        required = [
            CapExFormFields.PROPOSAL_NUMBER,
            CapExFormFields.DESCRIPTION,
            CapExFormFields.ESTIMATED_COST,
            CapExFormFields.JUSTIFICATION
        ]
        
        for field in required:
            if not form_data.get(field):
                errors.append(f"Missing required field: {field}")
        
        # Validate cost is positive
        cost = form_data.get(CapExFormFields.ESTIMATED_COST)
        if cost is not None and cost <= 0:
            errors.append("Estimated cost must be positive")
        
        # Validate ROI is percentage
        roi = form_data.get(CapExFormFields.ROI_PERCENTAGE)
        if roi is not None and not (0 <= roi <= 1000):
            errors.append("ROI percentage must be between 0 and 1000")
        
        # Validate payback period is positive
        payback = form_data.get(CapExFormFields.PAYBACK_PERIOD)
        if payback is not None and payback <= 0:
            errors.append("Payback period must be positive")
        
        return len(errors) == 0, errors


# Convenience function
async def autofill_capex_form(file_path: str,
                             pipeline: CapExAutofillPipeline,
                             metadata: Optional[Dict] = None) -> Dict[str, Any]:
    """
    Convenience function to autofill a CapEx form from a document.
    
    Args:
        file_path: Path to CapEx document
        pipeline: CapEx autofill pipeline instance
        metadata: Optional metadata
        
    Returns:
        Autofilled CapEx form data
    """
    result = await pipeline.process_capex_document(file_path, metadata)
    
    if result.success:
        # Validate the form
        is_valid, errors = pipeline.validate_capex_form(result.form_data)
        
        if not is_valid:
            logger.warning(f"CapEx form validation errors: {errors}")
            
            # Try to fill missing fields with RAG
            suggestions = await pipeline.suggest_missing_fields(result.form_data)
            result.form_data.update(suggestions)
    
    return result.form_data