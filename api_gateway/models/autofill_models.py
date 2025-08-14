"""
Pydantic Models for Autofill API Responses

Models that provide detailed confidence scores and metadata for autofilled fields.
"""

from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field
from datetime import datetime
from enum import Enum


class ConfidenceLevel(str, Enum):
    """Confidence level categories"""
    HIGH = "high"       # 80-100% confidence
    MEDIUM = "medium"   # 50-79% confidence
    LOW = "low"         # 20-49% confidence
    NONE = "none"       # Below 20% confidence


class FieldAlternative(BaseModel):
    """Alternative value for a field"""
    value: Any = Field(..., description="Alternative value")
    confidence: float = Field(..., ge=0, le=1, description="Confidence score for this alternative")
    source: str = Field(..., description="Source of this alternative")


class AutofilledField(BaseModel):
    """Model for an autofilled field with confidence metadata"""
    value: Any = Field(..., description="The extracted/autofilled value")
    confidence: float = Field(..., ge=0, le=1, description="Confidence score (0-1)")
    confidence_level: ConfidenceLevel = Field(..., description="Confidence level category")
    source: str = Field(..., description="Source document or method")
    reasoning: str = Field(..., description="Explanation for the confidence level")
    requires_review: bool = Field(default=False, description="Whether manual review is recommended")
    alternatives: Optional[List[FieldAlternative]] = Field(None, description="Alternative values considered")
    
    class Config:
        schema_extra = {
            "example": {
                "value": "Digital Transformation Project",
                "confidence": 0.92,
                "confidence_level": "high",
                "source": "proposal_doc.pdf",
                "reasoning": "Direct field match in document | From document title",
                "requires_review": False,
                "alternatives": []
            }
        }


class AutofillSuggestion(BaseModel):
    """Suggestion for improving or completing the form"""
    type: str = Field(..., description="Type of suggestion: missing_field, review_required, business_rule")
    field: Optional[str] = Field(None, description="Related field name")
    message: str = Field(..., description="Suggestion message")
    action: Optional[str] = Field(None, description="Recommended action")
    priority: str = Field(default="medium", description="Priority: low, medium, high")
    current_value: Optional[Any] = Field(None, description="Current value if applicable")
    suggested_value: Optional[Any] = Field(None, description="Suggested value if applicable")


class AutofillMetadata(BaseModel):
    """Metadata about the autofill process"""
    overall_confidence: float = Field(..., ge=0, le=1, description="Overall confidence score")
    confidence_level: ConfidenceLevel = Field(..., description="Overall confidence level")
    fields_requiring_review: List[str] = Field(default_factory=list, description="Fields that need manual review")
    high_confidence_fields: List[str] = Field(default_factory=list, description="Fields with high confidence")
    low_confidence_fields: List[str] = Field(default_factory=list, description="Fields with low confidence")
    extraction_timestamp: datetime = Field(..., description="When extraction was performed")
    documents_processed: int = Field(..., ge=0, description="Number of documents processed")
    source_documents: List[str] = Field(default_factory=list, description="List of processed documents")
    processing_time_ms: Optional[int] = Field(None, description="Processing time in milliseconds")
    
    class Config:
        schema_extra = {
            "example": {
                "overall_confidence": 0.78,
                "confidence_level": "medium",
                "fields_requiring_review": ["payback_roi", "timeline"],
                "high_confidence_fields": ["name", "budget_requested", "vendor_name"],
                "low_confidence_fields": ["expected_completion_date"],
                "extraction_timestamp": "2024-01-20T10:30:00Z",
                "documents_processed": 2,
                "source_documents": ["invoice.pdf", "proposal.docx"],
                "processing_time_ms": 1500
            }
        }


class EnhancedAutofillResponse(BaseModel):
    """Enhanced response model with field-level confidence scores"""
    success: bool = Field(..., description="Whether autofill was successful")
    fields: Dict[str, AutofilledField] = Field(
        default_factory=dict,
        description="Extracted fields with confidence scores"
    )
    metadata: AutofillMetadata = Field(..., description="Extraction metadata")
    suggestions: List[AutofillSuggestion] = Field(
        default_factory=list,
        description="Suggestions for improving the form"
    )
    error: Optional[str] = Field(None, description="Error message if unsuccessful")
    
    class Config:
        schema_extra = {
            "example": {
                "success": True,
                "fields": {
                    "name": {
                        "value": "Cloud Infrastructure Upgrade",
                        "confidence": 0.95,
                        "confidence_level": "high",
                        "source": "proposal.pdf",
                        "reasoning": "Direct field match in document",
                        "requires_review": False
                    },
                    "budget_requested": {
                        "value": 500000,
                        "confidence": 0.88,
                        "confidence_level": "high",
                        "source": "invoice.pdf",
                        "reasoning": "LLM-based extraction | Currency explicit | Is total amount",
                        "requires_review": False
                    },
                    "vendor_name": {
                        "value": "CloudTech Systems Inc.",
                        "confidence": 0.82,
                        "confidence_level": "high",
                        "source": "invoice.pdf",
                        "reasoning": "LLM-based extraction | Has company suffix | In header",
                        "requires_review": False
                    },
                    "payback_roi": {
                        "value": "2.5 years",
                        "confidence": 0.65,
                        "confidence_level": "medium",
                        "source": "proposal.pdf",
                        "reasoning": "Inferred from context",
                        "requires_review": True,
                        "alternatives": [
                            {
                                "value": "30% annual return",
                                "confidence": 0.55,
                                "source": "requirements.docx"
                            }
                        ]
                    }
                },
                "metadata": {
                    "overall_confidence": 0.82,
                    "confidence_level": "high",
                    "fields_requiring_review": ["payback_roi"],
                    "high_confidence_fields": ["name", "budget_requested", "vendor_name"],
                    "low_confidence_fields": [],
                    "extraction_timestamp": "2024-01-20T10:30:00Z",
                    "documents_processed": 3,
                    "source_documents": ["proposal.pdf", "invoice.pdf", "requirements.docx"],
                    "processing_time_ms": 2300
                },
                "suggestions": [
                    {
                        "type": "review_required",
                        "field": "payback_roi",
                        "message": "Please verify payback_roi: Inferred from context",
                        "current_value": "2.5 years",
                        "priority": "medium"
                    },
                    {
                        "type": "business_rule",
                        "field": "approval_level",
                        "message": "Budget exceeds $500K - executive approval required",
                        "action": "Ensure executive sponsor is identified",
                        "priority": "high"
                    }
                ]
            }
        }


class ValidationResult(BaseModel):
    """Result of field validation"""
    field: str = Field(..., description="Field name")
    valid: bool = Field(..., description="Whether field is valid")
    confidence: float = Field(..., ge=0, le=1, description="Validation confidence")
    issues: List[str] = Field(default_factory=list, description="Validation issues found")
    suggestions: List[str] = Field(default_factory=list, description="Suggestions for fixing issues")


class BatchAutofillRequest(BaseModel):
    """Request for batch autofill of multiple fields"""
    documents: List[Dict[str, Any]] = Field(..., description="Documents to process")
    target_fields: List[str] = Field(..., description="Fields to extract")
    existing_data: Optional[Dict[str, Any]] = Field(None, description="Existing form data")
    options: Optional[Dict[str, Any]] = Field(None, description="Processing options")


class FieldComparisonResult(BaseModel):
    """Result of comparing extracted values across documents"""
    field: str = Field(..., description="Field name")
    values_found: List[Dict[str, Any]] = Field(..., description="All values found for this field")
    selected_value: Any = Field(..., description="The value selected as most reliable")
    selection_reasoning: str = Field(..., description="Why this value was selected")
    consensus_level: str = Field(..., description="Level of agreement across sources: full, partial, none")