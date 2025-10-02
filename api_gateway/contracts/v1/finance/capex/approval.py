"""
Approval Contracts - API request/response models

Defines Pydantic models for approval-related API operations.
"""

from typing import Optional, Dict, Any, List
from uuid import UUID
from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, Field, validator
from enum import Enum


class ApprovalDecision(str, Enum):
    """Approval decision types"""
    APPROVED = "approved"
    REJECTED = "rejected"
    RETURNED = "returned"
    HOLD = "hold"


class ApprovalStatus(str, Enum):
    """Approval status types"""
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class ApprovalType(str, Enum):
    """Approval workflow types"""
    SEQUENTIAL = "sequential"
    PARALLEL = "parallel"
    CONDITIONAL = "conditional"


class ApproveProposalRequest(BaseModel):
    """Request model for approving a proposal"""
    comments: Optional[str] = Field(None, max_length=1000, description="Approval comments")
    conditions: Optional[List[str]] = Field(default_factory=list, description="Approval conditions")
    metadata: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Additional metadata")


class RejectProposalRequest(BaseModel):
    """Request model for rejecting a proposal"""
    reason: Optional[str] = Field(None, min_length=1, max_length=1000, description="Rejection reason", alias="notes")
    return_to_step: Optional[str] = Field(None, description="Step to return to for revision")
    metadata: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Additional metadata")
    
    class Config:
        populate_by_name = True  # Allow both 'reason' and 'notes' field names
    
    @validator('reason')
    def validate_reason(cls, v: Optional[str]) -> Optional[str]:
        """Ensure reason is not empty after stripping if provided"""
        if v and not v.strip():
            raise ValueError("Rejection reason cannot be empty")
        return v.strip() if v else v


class ReturnProposalRequest(BaseModel):
    """Request model for returning a proposal for revision"""
    reason: str = Field(..., min_length=1, max_length=1000, description="Return reason")
    return_to_user_id: Optional[UUID] = Field(None, description="User to return to")
    required_changes: List[str] = Field(default_factory=list, description="Required changes")
    metadata: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Additional metadata")
    
    @validator('reason')
    def validate_reason(cls, v: str) -> str:
        """Ensure reason is not empty after stripping"""
        if not v.strip():
            raise ValueError("Return reason cannot be empty")
        return v.strip()


class DelegateApprovalRequest(BaseModel):
    """Request model for delegating approval"""
    delegate_to_user_id: UUID = Field(..., description="User to delegate to")
    reason: Optional[str] = Field(None, max_length=500, description="Delegation reason")
    expires_at: Optional[datetime] = Field(None, description="Delegation expiry")
    metadata: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Additional metadata")


class EscalateApprovalRequest(BaseModel):
    """Request model for escalating approval"""
    escalate_to_role: str = Field(..., description="Role to escalate to")
    reason: str = Field(..., min_length=1, max_length=1000, description="Escalation reason")
    urgent: bool = Field(default=False, description="Mark as urgent")
    metadata: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Additional metadata")
    
    @validator('escalate_to_role')
    def validate_role(cls, v: str) -> str:
        """Validate escalation role"""
        valid_roles = ['gm', 'vp', 'evp', 'deputy_ceo', 'ceo', 'cfo', 'board']
        if v.lower() not in valid_roles:
            raise ValueError(f"Invalid role. Must be one of: {', '.join(valid_roles)}")
        return v.lower()


class CreateApprovalRuleRequest(BaseModel):
    """Request model for creating approval rule"""
    name: str = Field(..., min_length=1, max_length=100, description="Rule name")
    description: Optional[str] = Field(None, max_length=500, description="Rule description")
    category: str = Field(..., description="Category (budgeted/unbudgeted)")
    min_amount: Decimal = Field(..., ge=0, description="Minimum amount in Lacs")
    max_amount: Optional[Decimal] = Field(None, ge=0, description="Maximum amount in Lacs")
    approver_role: str = Field(..., description="Approver role")
    approver_level: int = Field(..., ge=1, le=10, description="Approval level")
    approval_type: ApprovalType = Field(default=ApprovalType.SEQUENTIAL, description="Approval type")
    conditions: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Rule conditions")
    priority: int = Field(default=0, description="Rule priority")
    is_active: bool = Field(default=True, description="Is rule active")
    
    @validator('category')
    def validate_category(cls, v: str) -> str:
        """Validate category"""
        if v.lower() not in ['budgeted', 'unbudgeted']:
            raise ValueError("Category must be 'budgeted' or 'unbudgeted'")
        return v.lower()
    
    @validator('max_amount')
    def validate_amounts(cls, v: Dict[str, Any], values: Dict[str, Any]) -> Dict[str, Any]:
        """Ensure max_amount is greater than min_amount"""
        if v is not None and 'min_amount' in values and v <= values['min_amount']:
            raise ValueError("Maximum amount must be greater than minimum amount")
        return v


class UpdateApprovalRuleRequest(BaseModel):
    """Request model for updating approval rule"""
    name: Optional[str] = Field(None, min_length=1, max_length=100, description="Rule name")
    description: Optional[str] = Field(None, max_length=500, description="Rule description")
    min_amount: Optional[Decimal] = Field(None, ge=0, description="Minimum amount in Lacs")
    max_amount: Optional[Decimal] = Field(None, ge=0, description="Maximum amount in Lacs")
    approver_role: Optional[str] = Field(None, description="Approver role")
    approver_level: Optional[int] = Field(None, ge=1, le=10, description="Approval level")
    approval_type: Optional[ApprovalType] = Field(None, description="Approval type")
    conditions: Optional[Dict[str, Any]] = Field(None, description="Rule conditions")
    priority: Optional[int] = Field(None, description="Rule priority")
    is_active: Optional[bool] = Field(None, description="Is rule active")


# ============================================================================
# Response Contracts
# ============================================================================

class ApprovalMetadataResponse(BaseModel):
    """Response contract for approval metadata and filter options"""
    
    success: bool = Field(default=True, description="Operation success status")
    message: str = Field(default="Approval metadata retrieved successfully", description="Response message")
    timestamp: datetime = Field(default_factory=datetime.now, description="Response timestamp")
    
    # Filter options
    statuses: List[Dict[str, Any]] = Field(..., description="Approval status options with counts")
    categories: List[Dict[str, Any]] = Field(..., description="Proposal category options with counts")
    priorities: List[Dict[str, Any]] = Field(..., description="Proposal priority options with counts")
    departments: List[str] = Field(..., description="List of unique department names")
    approvers: List[Dict[str, Any]] = Field(..., description="Approver information with roles")
    
    # Amount ranges
    amount_range: Dict[str, float] = Field(
        ..., 
        description="Min and max proposal amounts"
    )
    
    # Time ranges
    fiscal_years: List[int] = Field(..., description="Available fiscal years")
    time_ranges: List[Dict[str, str]] = Field(
        default_factory=list,
        description="Predefined time range filters"
    )
    
    # Workflow information  
    approval_levels: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Available approval levels"
    )
    
    workflow_statuses: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Workflow execution statuses"
    )
    
    # Summary statistics
    summary: Dict[str, Any] = Field(
        ...,
        description="Summary statistics for approvals"
    )
    
    class Config:
        title = "Approval Metadata Response"
        description = "Metadata for filtering and displaying approvals"
        json_schema_extra = {
            "example": {
                "success": True,
                "message": "Approval metadata retrieved successfully",
                "statuses": [
                    {"value": "pending", "label": "Pending", "count": 25},
                    {"value": "approved", "label": "Approved", "count": 150},
                    {"value": "rejected", "label": "Rejected", "count": 5}
                ],
                "categories": [
                    {"value": "budgeted", "label": "Budgeted", "count": 100},
                    {"value": "unbudgeted", "label": "Unbudgeted", "count": 80}
                ],
                "priorities": [
                    {"value": "high", "label": "High", "count": 20},
                    {"value": "medium", "label": "Medium", "count": 120},
                    {"value": "low", "label": "Low", "count": 40}
                ],
                "departments": ["Engineering", "Operations", "Finance", "HR"],
                "approvers": [
                    {"id": "123", "name": "John Smith", "role": "Manager", "level": 1},
                    {"id": "456", "name": "Jane Doe", "role": "Director", "level": 2}
                ],
                "amount_range": {"min": 1000, "max": 5000000},
                "fiscal_years": [2024, 2025, 2026],
                "approval_levels": [
                    {"level": 1, "label": "Manager Approval", "role": "manager"},
                    {"level": 2, "label": "Director Approval", "role": "director"}
                ],
                "workflow_statuses": [
                    {"value": "running", "label": "Running", "count": 30},
                    {"value": "completed", "label": "Completed", "count": 145}
                ],
                "summary": {
                    "total_approvals": 180,
                    "pending_approvals": 25,
                    "avg_approval_time_hours": 48,
                    "approval_rate": 96.7
                }
            }
        }