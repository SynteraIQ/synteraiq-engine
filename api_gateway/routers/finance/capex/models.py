"""
Pydantic models for CapEx workflow API.
"""
from typing import Optional, Dict, Any, List
from datetime import datetime
from decimal import Decimal
from uuid import UUID
from pydantic import BaseModel, Field, validator
from enum import Enum


class Department(str, Enum):
    """Department enumeration."""
    IT = "IT"
    FINANCE = "Finance"
    OPERATIONS = "Operations"
    HR = "HR"
    MARKETING = "Marketing"
    ENGINEERING = "Engineering"
    SALES = "Sales"


class Priority(str, Enum):
    """Priority levels for proposals."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class CapExProposalRequest(BaseModel):
    """Request model for creating a CapEx proposal workflow."""
    proposal_id: str = Field(..., description="Unique identifier for the CapEx proposal")
    user_id: str = Field(..., description="ID of the user creating the proposal")
    title: str = Field(..., min_length=1, max_length=200, description="Title of the proposal")
    description: str = Field(..., min_length=1, description="Detailed description")
    amount: Decimal = Field(..., gt=0, description="Total amount requested")
    currency: str = Field(default="USD", description="Currency code")
    department: Department = Field(..., description="Department making the request")
    priority: Priority = Field(default=Priority.MEDIUM, description="Priority level")
    
    # Optional fields
    budget_code: Optional[str] = Field(None, description="Budget code for allocation")
    vendor: Optional[str] = Field(None, description="Vendor name if applicable")
    justification: Optional[str] = Field(None, description="Business justification")
    expected_roi: Optional[Decimal] = Field(None, description="Expected ROI percentage")
    attachments: Optional[List[str]] = Field(default_factory=list, description="List of attachment URLs")
    metadata: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Additional metadata")
    
    @validator('amount')
    def validate_amount(cls, v):
        """Ensure amount is reasonable."""
        if v > Decimal('100000000'):  # 100M limit
            raise ValueError("Amount exceeds maximum limit of 100M")
        return v
    
    class Config:
        json_encoders = {
            Decimal: str,
            datetime: lambda v: v.isoformat()
        }


class WorkflowRunResponse(BaseModel):
    """Response model for workflow creation."""
    workflow_run_id: str = Field(..., description="Unique identifier for the workflow run")
    proposal_id: str = Field(..., description="Associated proposal ID")
    status: str = Field(..., description="Current workflow status")
    created_at: datetime = Field(..., description="Workflow creation timestamp")
    
    # Workflow details
    total_steps: int = Field(..., description="Total number of steps in workflow")
    current_step: Optional[str] = Field(None, description="Current step being executed")
    
    # Approval requirements
    approval_required: bool = Field(..., description="Whether approval is required")
    approvers: List[str] = Field(default_factory=list, description="List of approvers")
    estimated_completion: Optional[datetime] = Field(None, description="Estimated completion time")
    
    # Temporal details
    temporal_workflow_id: Optional[str] = Field(None, description="Temporal workflow ID")
    temporal_run_id: Optional[str] = Field(None, description="Temporal run ID")
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


class WorkflowStatusResponse(BaseModel):
    """Response model for workflow status check."""
    workflow_run_id: str
    proposal_id: str
    status: str
    progress_percentage: int = Field(..., ge=0, le=100)
    
    # Step details
    completed_steps: int
    total_steps: int
    current_step: Optional[str]
    
    # Timing
    started_at: datetime
    updated_at: datetime
    completed_at: Optional[datetime]
    
    # Results
    is_approved: Optional[bool] = None
    rejection_reason: Optional[str] = None
    approved_by: Optional[List[str]] = None
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }