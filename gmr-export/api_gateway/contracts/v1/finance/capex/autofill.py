# api_gateway/contracts/finance/capex/autofill.py
"""
AutoFill Contracts for CapEx API
"""

from datetime import datetime
from pydantic import Field, validator
from typing import Optional, List, Dict, Any

from api_gateway.contracts.v1.base import BaseRequest, BaseResponse
from api_gateway.contracts.v1.enums import ProposalType, ProposalCategory, Priority


class AutoFillRequest(BaseRequest):
    """Auto-fill request data from frontend"""

    # Required fields
    proposal_type: ProposalType = Field(
        ...,
        description="Type of proposal: budgeted or unbudgeted"
    )

    # Optional fields
    aop_id: Optional[str] = Field(
        None,
        description="AOP project ID (required if proposal_type is budgeted)",
        example="AOP-2025-IT-003"
    )

    category: Optional[ProposalCategory] = Field(
        None,
        description="Project category"
    )

    priority: Priority = Field(
        Priority.MEDIUM,
        description="Project priority level"
    )

    additional_context: Optional[str] = Field(
        None,
        max_length=1000,
        description="Optional additional context or special instructions"
    )

    field: Optional[str] = Field(
        None,
        description="Specific field to autofill (if provided, only this field will be extracted)",
        example="estimated_cost"
    )

    @validator('aop_id')
    def validate_aop_id_required(cls, v, values):
        """Validate AOP ID is provided for budgeted proposals"""
        proposal_type = values.get('proposal_type')
        if proposal_type == ProposalType.BUDGETED and not v:
            raise ValueError('aop_id is required for budgeted proposals')
        return v

    class Config:
        title = "AutoFill Request Contract"
        description = "Data contract for auto-fill API requests"
        json_schema_extra = {
            "examples": [
                {
                    "proposal_type": "budgeted",
                    "aop_id": "AOP-2025-IT-003",
                    "category": "infrastructure",
                    "priority": "high"
                },
                {
                    "proposal_type": "unbudgeted",
                    "category": "software",
                    "priority": "medium",
                    "additional_context": "Urgent security requirement"
                }
            ]
        }

class AutoFillResponse(BaseResponse):
    """Flattened auto-fill response for MVP"""
    
    # Core extracted data (flat fields)
    proposal_number: Optional[str] = Field(
        None, 
        description="Generated proposal number",
        example="CAPEX-2025-001"
    )
    
    project_name: Optional[str] = Field(
        None, 
        description="Extracted or suggested project name",
        example="Data Center Expansion"
    )
    
    description: Optional[str] = Field(
        None, 
        description="Project description",
        example="Expand primary data center capacity by 50%"
    )
    
    justification: Optional[str] = Field(
        None, 
        description="Business justification"
    )
    
    estimated_cost: Optional[float] = Field(
        None, 
        description="Total estimated cost",
        example=500000.00
    )
    
    currency: str = Field(
        "USD", 
        description="Currency code"
    )
    
    timeline: Optional[str] = Field(
        None, 
        description="Implementation timeline",
        example="Q2 2025 - Q4 2025"
    )
    
    vendor: Optional[str] = Field(
        None, 
        description="Primary vendor name",
        example="Dell Technologies"
    )
    
    # Confidence scores as JSON dict
    confidence_scores: Dict[str, float] = Field(
        default_factory=dict,
        description="Field-level confidence scores (0-1)",
        example={
            "proposal_number": 0.95,
            "project_name": 0.92,
            "estimated_cost": 0.87,
            "timeline": 0.72,
            "justification": 0.85
        }
    )
    
    # Cost breakdown as optional JSON dict
    cost_breakdown: Optional[Dict[str, float]] = Field(
        None,
        description="Detailed cost breakdown",
        example={
            "hardware": 300000,
            "software": 150000,
            "services": 50000,
            "total": 500000
        }
    )
    
    # Simple ROI field
    payback_roi: Optional[str] = Field(
        None,
        description="ROI/Payback information",
        example="15.5% ROI in 18 months"
    )
    
    # Risk factors as optional list
    risks: Optional[List[str]] = Field(
        None, 
        description="Identified risks",
        example=["Supply chain delays", "Technical complexity"]
    )
    
    # Simple metadata
    overall_confidence: float = Field(
        ..., 
        ge=0, 
        le=100, 
        description="Overall extraction confidence percentage (0-100)",
        example=85.0
    )
    
    extraction_method: str = Field(
        "ai_enhanced", 
        description="Method used for extraction"
    )
    
    processing_time_ms: Optional[int] = Field(
        None, 
        description="Processing time in milliseconds",
        example=1250
    )
    
    status: str = Field(
        "success",
        description="Processing status"
    )
    
    class Config:
        title = "AutoFill Response"
        description = "Flattened data contract for auto-fill API responses"
        json_schema_extra = {
            "example": {
                "proposal_number": "CAPEX-2025-001",
                "project_name": "Data Center Expansion",
                "description": "Expand primary data center capacity",
                "estimated_cost": 500000.00,
                "currency": "USD",
                "timeline": "Q2 2025 - Q4 2025",
                "confidence_scores": {
                    "project_name": 0.92,
                    "estimated_cost": 0.87
                },
                "cost_breakdown": {
                    "hardware": 300000,
                    "software": 150000,
                    "services": 50000
                },
                "roi_analysis": {
                    "percentage": 15.5,
                    "payback_months": 18
                },
                "overall_confidence": 0.85,
                "extraction_method": "ai_enhanced",
                "processing_time_ms": 1250,
                "status": "success"
            }
        }


class AutoFillJobKickoffResponse(BaseResponse):
    """Response returned immediately after starting an async autofill job."""

    job_id: str = Field(..., description="Identifier for the autofill job")
    status: str = Field(..., description="Current status of the job (pending/running)")

    class Config:
        json_schema_extra = {
            "example": {
                "job_id": "d7b5e94c-2b8e-4dfc-9f1f-7ddbc7e9c2ab",
                "status": "pending"
            }
        }


class AutoFillJobStatusResponse(BaseResponse):
    """Polled status for an async autofill job."""

    job_id: str = Field(..., description="Identifier for the autofill job")
    status: str = Field(..., description="pending | running | succeeded | failed")
    result: Optional[AutoFillResponse] = Field(
        None,
        description="Result payload when status is succeeded"
    )
    error: Optional[str] = Field(
        None,
        description="Error message when status is failed"
    )
    started_at: datetime = Field(
        ...,
        description="Job start time (UTC)"
    )
    finished_at: Optional[datetime] = Field(
        None,
        description="Job completion time (UTC)"
    )

    class Config:
        json_schema_extra = {
            "example": {
                "job_id": "d7b5e94c-2b8e-4dfc-9f1f-7ddbc7e9c2ab",
                "status": "running",
                "started_at": "2024-06-01T12:00:00Z",
                "finished_at": None
            }
        }
    # Cost breakdown as optional JSON dict
    cost_breakdown: Optional[Dict[str, float]] = Field(
        None,
        description="Detailed cost breakdown",
        example={
            "hardware": 300000,
            "software": 150000,
            "services": 50000,
            "total": 500000
        }
    )
    
    # Simple ROI field
    payback_roi: Optional[str] = Field(
        None,
        description="ROI/Payback information",
        example="15.5% ROI in 18 months"
    )
    
    # Risk factors as optional list
    risks: Optional[List[str]] = Field(
        None, 
        description="Identified risks",
        example=["Supply chain delays", "Technical complexity"]
    )
    
    # Simple metadata
    overall_confidence: float = Field(
        ..., 
        ge=0, 
        le=100, 
        description="Overall extraction confidence percentage (0-100)",
        example=85.0
    )
    
    extraction_method: str = Field(
        "ai_enhanced", 
        description="Method used for extraction"
    )
    
    processing_time_ms: Optional[int] = Field(
        None, 
        description="Processing time in milliseconds",
        example=1250
    )
    
    status: str = Field(
        "success",
        description="Processing status"
    )
    
    class Config:
        title = "AutoFill Response"
        description = "Flattened data contract for auto-fill API responses"
        json_schema_extra = {
            "example": {
                "proposal_number": "CAPEX-2025-001",
                "project_name": "Data Center Expansion",
                "description": "Expand primary data center capacity",
                "estimated_cost": 500000.00,
                "currency": "USD",
                "timeline": "Q2 2025 - Q4 2025",
                "confidence_scores": {
                    "project_name": 0.92,
                    "estimated_cost": 0.87
                },
                "cost_breakdown": {
                    "hardware": 300000,
                    "software": 150000,
                    "services": 50000
                },
                "roi_analysis": {
                    "percentage": 15.5,
                    "payback_months": 18
                },
                "overall_confidence": 0.85,
                "extraction_method": "ai_enhanced",
                "processing_time_ms": 1250,
                "status": "success"
            }
        }
