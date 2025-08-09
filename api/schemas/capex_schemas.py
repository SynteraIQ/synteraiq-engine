# api/schemas/capex_schemas.py
"""
Pydantic schemas for CapEx API requests and responses.
"""

from typing import Optional, List
from datetime import datetime
from decimal import Decimal
from uuid import UUID
from pydantic import BaseModel, Field, field_validator
from enum import Enum


class ProposalPriority(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ProposalCategory(str, Enum):
    IT = "IT"
    EQUIPMENT = "Equipment"
    FACILITIES = "Facilities"
    INFRASTRUCTURE = "Infrastructure"
    OTHER = "Other"


class CreateProposalRequest(BaseModel):
    """Request to create a new CapEx proposal."""
    title: str = Field(..., min_length=1, max_length=255)
    description: str = Field(..., min_length=10)
    amount: Decimal = Field(..., gt=0, le=Decimal("999999999.99"))
    currency: str = Field(default="USD", pattern="^[A-Z]{3}$")
    department: str = Field(..., min_length=1, max_length=100)
    
    # Optional fields
    cost_center: Optional[str] = None
    project_code: Optional[str] = None
    budget_year: Optional[str] = Field(None, pattern="^\\d{4}$")
    category: Optional[ProposalCategory] = ProposalCategory.OTHER
    priority: Optional[ProposalPriority] = ProposalPriority.MEDIUM
    roi_months: Optional[int] = Field(None, ge=1, le=120)
    recurring_cost: Optional[Decimal] = Field(None, ge=0)
    sponsor_id: Optional[UUID] = None
    
    # For idempotency
    idempotency_key: Optional[str] = None
    
    class Config:
        json_encoders = {
            Decimal: lambda v: float(v)
        }


class CreateProposalResponse(BaseModel):
    """Response after creating a proposal."""
    proposal_id: UUID
    workflow_run_id: Optional[UUID]
    status: str
    message: str
    submitted_at: datetime
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


class StepDecisionRequest(BaseModel):
    """Request to make a decision on a workflow step."""
    action: str = Field(..., pattern="^(approve|reject|hold|request_info)$")
    comment: Optional[str] = Field(None, max_length=1000)
    delegate_to: Optional[str] = None  # Email or user ID to delegate to
    
    @field_validator('action')
    def validate_action(cls, v):
        if v not in ['approve', 'reject', 'hold', 'request_info']:
            raise ValueError('Invalid action')
        return v


class StepInfo(BaseModel):
    """Information about a workflow step."""
    step_run_id: UUID
    step_id: str
    name: str
    status: str
    assigned_to: List[str]
    approvals_received: List[str]
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    outputs: Optional[dict]
    error_message: Optional[str]
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat() if v else None
        }


class ProposalSummary(BaseModel):
    """Summary of a CapEx proposal."""
    proposal_id: UUID
    title: str
    amount: Decimal
    currency: str
    department: str
    status: str
    requested_by: UUID
    created_at: datetime
    
    class Config:
        json_encoders = {
            Decimal: lambda v: float(v),
            datetime: lambda v: v.isoformat()
        }


class WorkflowRunResponse(BaseModel):
    """Response with workflow run details."""
    workflow_run_id: UUID
    status: str
    target_entity_type: str
    target_entity_id: UUID
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    steps: List[StepInfo]
    proposal: Optional[ProposalSummary]
    context: dict
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat() if v else None
        }