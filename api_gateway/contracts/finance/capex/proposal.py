# api_gateway/contracts/finance/capex/proposal.py
"""
CapEx Proposal Contracts
"""

from pydantic import Field, validator
from typing import Optional, List
from datetime import datetime
from uuid import UUID

from api_gateway.contracts.base import BaseContract
from api_gateway.contracts.enums import Status, Priority, ApprovalAction, Currency


class CreateProposalRequest(BaseContract):
    """Creating a new CapEx proposal"""
    
    project_name: str = Field(
        ..., 
        min_length=3, 
        max_length=200,
        description="Name of the project",
        example="Data Center Expansion Phase 2"
    )
    
    description: str = Field(
        ..., 
        min_length=10, 
        max_length=2000,
        description="Detailed project description"
    )
    
    justification: str = Field(
        ..., 
        min_length=20, 
        max_length=5000,
        description="Business justification for the investment"
    )
    
    estimated_cost: float = Field(
        ..., 
        gt=0,
        description="Total estimated cost",
        example=500000.00
    )
    
    currency: Currency = Field(
        Currency.USD,
        description="Currency for the proposal"
    )
    
    department: str = Field(
        ...,
        description="Department submitting the proposal",
        example="Information Technology"
    )
    
    priority: Priority = Field(
        Priority.MEDIUM,
        description="Proposal priority"
    )
    
    aop_id: Optional[UUID] = Field(
        None,
        description="Linked AOP project ID for budgeted proposals"
    )
    
    @validator('estimated_cost')
    def validate_cost_limit(cls, v):
        """Validate cost is within acceptable limits"""
        if v > 10000000:  # $10M limit
            raise ValueError('Estimated cost exceeds maximum limit of $10M')
        return v
    
    class Config:
        title = "Create Proposal Request Contract"
        description = "Contract for creating new CapEx proposals"


class UpdateProposalRequest(BaseContract):
    """Updating an existing proposal"""
    
    project_name: Optional[str] = Field(
        None, 
        min_length=3, 
        max_length=200,
        description="Updated project name"
    )
    
    description: Optional[str] = Field(
        None, 
        min_length=10, 
        max_length=2000,
        description="Updated description"
    )
    
    justification: Optional[str] = Field(
        None, 
        min_length=20, 
        max_length=5000,
        description="Updated justification"
    )
    
    estimated_cost: Optional[float] = Field(
        None, 
        gt=0,
        description="Updated cost estimate"
    )
    
    status: Optional[Status] = Field(
        None,
        description="Updated status"
    )
    
    priority: Optional[Priority] = Field(
        None,
        description="Updated priority"
    )
    
    class Config:
        title = "Update Proposal Request Contract"
        description = "Contract for updating existing proposals"


class ProposalApprovalRequest(BaseContract):
    """Approval actions on proposals"""
    
    proposal_id: UUID = Field(
        ...,
        description="ID of the proposal to act on"
    )
    
    action: ApprovalAction = Field(
        ...,
        description="Approval action to take"
    )
    
    comments: str = Field(
        ..., 
        min_length=10, 
        max_length=1000,
        description="Comments for the approval action"
    )
    
    conditions: Optional[List[str]] = Field(
        None,
        description="Optional conditions for approval"
    )
    
    class Config:
        title = "Proposal Approval Request Contract"
        description = "Contract for approval actions"


class ProposalResponse(BaseContract):
    """Proposal response data"""
    
    id: UUID = Field(
        ...,
        description="Unique proposal identifier"
    )
    
    proposal_number: str = Field(
        ...,
        description="Human-readable proposal number",
        example="CAPEX-2025-001"
    )
    
    project_name: str = Field(
        ...,
        description="Project name"
    )
    
    description: str = Field(
        ...,
        description="Project description"
    )
    
    justification: str = Field(
        ...,
        description="Business justification"
    )
    
    estimated_cost: float = Field(
        ...,
        description="Total estimated cost"
    )
    
    currency: str = Field(
        ...,
        description="Currency code"
    )
    
    roi_percentage: Optional[float] = Field(
        None,
        description="Expected ROI percentage"
    )
    
    payback_months: Optional[int] = Field(
        None,
        description="Payback period in months"
    )
    
    department: str = Field(
        ...,
        description="Department"
    )
    
    status: Status = Field(
        ...,
        description="Current proposal status"
    )
    
    priority: Priority = Field(
        ...,
        description="Proposal priority"
    )
    
    # Metadata
    created_at: datetime = Field(
        ...,
        description="Creation timestamp"
    )
    
    updated_at: datetime = Field(
        ...,
        description="Last update timestamp"
    )
    
    created_by: str = Field(
        ...,
        description="Creator's name or ID"
    )
    
    # Approval chain
    current_approver: Optional[str] = Field(
        None,
        description="Current approver in the chain"
    )
    
    approval_level: int = Field(
        0,
        description="Current approval level"
    )
    
    total_levels: int = Field(
        0,
        description="Total approval levels required"
    )
    
    class Config:
        title = "Proposal Response Contract"
        description = "Contract for proposal response data"


class ProposalListResponse(BaseContract):
    """Paginated proposal list"""
    
    proposals: List[ProposalResponse] = Field(
        ...,
        description="List of proposals"
    )
    
    total: int = Field(
        ...,
        description="Total number of proposals"
    )
    
    page: int = Field(
        1,
        description="Current page number"
    )
    
    page_size: int = Field(
        20,
        description="Items per page"
    )
    
    has_next: bool = Field(
        ...,
        description="Whether there's a next page"
    )
    
    has_prev: bool = Field(
        ...,
        description="Whether there's a previous page"
    )
    
    class Config:
        title = "Proposal List Response Contract"
        description = "Contract for paginated proposal lists"