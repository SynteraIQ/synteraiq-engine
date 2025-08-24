"""
Improved CapEx Proposal contracts with comprehensive validation.

Example of production-ready contract design for TypeScript generation.
"""

from __future__ import annotations
from decimal import Decimal
from datetime import date, datetime
from typing import Literal, Optional, List, Dict, Any
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator
from pydantic import ConfigDict

from api_gateway.contracts.v1.base import BaseRequest, BaseResponse, PaginatedResponse


# Enums as string literals for TypeScript compatibility
ProposalStatus = Literal["draft", "pending_approval", "approved", "rejected", "on_hold", "cancelled"]
ProposalPriority = Literal["low", "medium", "high", "critical"]
ProposalCategory = Literal["IT", "FACILITIES", "EQUIPMENT", "INFRASTRUCTURE", "SOFTWARE", "OTHER"]
ApprovalAction = Literal["approve", "reject", "request_info", "escalate"]


class MoneyAmount(BaseModel):
    """Money amount with currency."""
    amount: Decimal = Field(..., gt=0, decimal_places=2, description="Amount value")
    currency: str = Field("INR", pattern="^[A-Z]{3}$", description="ISO 4217 currency code")
    
    @field_validator('amount')
    @classmethod
    def validate_decimal_places(cls, v: Decimal) -> Decimal:
        """Ensure max 2 decimal places."""
        if v.as_tuple().exponent < -2:
            raise ValueError("Amount can have maximum 2 decimal places")
        return v


class CostBreakdown(BaseModel):
    """Detailed cost breakdown."""
    category: str = Field(..., min_length=1, max_length=50)
    description: str = Field(..., min_length=1, max_length=255)
    amount: MoneyAmount
    notes: Optional[str] = Field(None, max_length=500)


class ProposalCreateRequest(BaseRequest):
    """Create a new CapEx proposal with comprehensive validation."""
    
    # Basic Information
    name: str = Field(
        ...,
        min_length=3,
        max_length=255,
        description="Proposal name/title",
        examples=["New Server Infrastructure", "Office Renovation Phase 2"]
    )
    
    description: str = Field(
        ...,
        min_length=10,
        max_length=2000,
        description="Detailed description of the proposal"
    )
    
    justification: str = Field(
        ...,
        min_length=20,
        max_length=5000,
        description="Business justification for the expenditure"
    )
    
    # Financial Information
    amount: Decimal = Field(
        ...,
        gt=0,
        le=Decimal("999999999.99"),
        decimal_places=2,
        description="Total requested amount in base currency"
    )
    
    cost_breakdown: Optional[List[CostBreakdown]] = Field(
        None,
        max_length=20,
        description="Detailed breakdown of costs"
    )
    
    payback_period_months: Optional[int] = Field(
        None,
        ge=0,
        le=120,
        description="Expected payback period in months"
    )
    
    roi_percentage: Optional[Decimal] = Field(
        None,
        ge=Decimal("-100"),
        le=Decimal("1000"),
        decimal_places=2,
        description="Expected ROI percentage"
    )
    
    # Categorization
    priority: ProposalPriority = Field(
        "medium",
        description="Priority level of the proposal"
    )
    
    category: ProposalCategory = Field(
        ...,
        description="Proposal category for classification"
    )
    
    department_id: Optional[UUID] = Field(
        None,
        description="Department making the request"
    )
    
    # Planning
    expected_start_date: Optional[date] = Field(
        None,
        description="Expected project start date"
    )
    
    expected_completion_date: Optional[date] = Field(
        None,
        description="Expected project completion date"
    )
    
    # Additional Information
    vendor_name: Optional[str] = Field(
        None,
        max_length=255,
        description="Preferred vendor if applicable"
    )
    
    attachments: Optional[List[str]] = Field(
        None,
        max_length=10,
        description="List of attachment URLs/references"
    )
    
    tags: Optional[List[str]] = Field(
        None,
        max_length=10,
        description="Tags for categorization and search"
    )
    
    notes_for_approvers: Optional[str] = Field(
        None,
        max_length=2000,
        description="Additional notes for approvers"
    )
    
    # Validation
    @field_validator('name')
    @classmethod
    def validate_name(cls, v: str) -> str:
        """Validate proposal name."""
        if v and v.strip() != v:
            raise ValueError("Name should not have leading/trailing spaces")
        if "test" in v.lower() and len(v) < 10:
            raise ValueError("Test proposals must have descriptive names")
        return v
    
    @field_validator('tags')
    @classmethod
    def validate_tags(cls, v: Optional[List[str]]) -> Optional[List[str]]:
        """Validate and clean tags."""
        if v:
            # Remove duplicates and clean
            cleaned = list(set(tag.strip().lower() for tag in v if tag.strip()))
            if len(cleaned) > 10:
                raise ValueError("Maximum 10 unique tags allowed")
            return cleaned
        return v
    
    @model_validator(mode='after')
    def validate_dates(self):
        """Validate date relationships."""
        if self.expected_start_date and self.expected_completion_date:
            if self.expected_start_date > self.expected_completion_date:
                raise ValueError("Start date must be before completion date")
            
            # Check reasonable duration
            duration_days = (self.expected_completion_date - self.expected_start_date).days
            if duration_days > 1095:  # 3 years
                raise ValueError("Project duration cannot exceed 3 years")
        
        return self
    
    @model_validator(mode='after')
    def validate_cost_breakdown(self):
        """Validate cost breakdown if provided."""
        if self.cost_breakdown:
            total = sum(item.amount.amount for item in self.cost_breakdown)
            tolerance = Decimal("0.01")  # Allow 1 cent difference for rounding
            
            if abs(total - self.amount) > tolerance:
                raise ValueError(
                    f"Cost breakdown total ({total}) must match total amount ({self.amount})"
                )
        
        return self
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "name": "Data Center Expansion",
                "description": "Expand our primary data center capacity to handle projected growth",
                "justification": "Current utilization at 85%, need additional capacity for Q3 product launch",
                "amount": "250000.00",
                "priority": "high",
                "category": "INFRASTRUCTURE",
                "expected_start_date": "2024-04-01",
                "expected_completion_date": "2024-09-30",
                "roi_percentage": "35.5",
                "payback_period_months": 18
            }
        }
    )


class ProposalUpdateRequest(BaseRequest):
    """Update an existing proposal (partial update supported)."""
    
    name: Optional[str] = Field(None, min_length=3, max_length=255)
    description: Optional[str] = Field(None, min_length=10, max_length=2000)
    justification: Optional[str] = Field(None, min_length=20, max_length=5000)
    amount: Optional[Decimal] = Field(None, gt=0, le=Decimal("999999999.99"))
    priority: Optional[ProposalPriority] = None
    category: Optional[ProposalCategory] = None
    
    # Dates can be updated
    expected_start_date: Optional[date] = None
    expected_completion_date: Optional[date] = None
    
    # Additional fields
    notes_for_approvers: Optional[str] = Field(None, max_length=2000)
    
    @model_validator(mode='after')
    def validate_update(self):
        """Ensure at least one field is being updated."""
        if not any(v is not None for v in self.model_dump().values()):
            raise ValueError("At least one field must be provided for update")
        return self


class ApprovalRequest(BaseRequest):
    """Request for approval action."""
    
    action: ApprovalAction = Field(..., description="Approval action to take")
    
    comments: str = Field(
        ...,
        min_length=10,
        max_length=2000,
        description="Comments for the action"
    )
    
    conditions: Optional[List[str]] = Field(
        None,
        max_length=10,
        description="Conditions for approval if applicable"
    )
    
    escalate_to: Optional[UUID] = Field(
        None,
        description="User to escalate to if action is 'escalate'"
    )
    
    @model_validator(mode='after')
    def validate_escalation(self):
        """Validate escalation fields."""
        if self.action == "escalate" and not self.escalate_to:
            raise ValueError("escalate_to is required when action is 'escalate'")
        if self.action != "escalate" and self.escalate_to:
            raise ValueError("escalate_to should only be provided for 'escalate' action")
        return self


class ProposalResponse(BaseResponse):
    """Response for a single proposal."""
    
    id: UUID = Field(..., description="Proposal unique identifier")
    proposal_no: str = Field(..., description="Human-readable proposal number")
    
    # Basic Information
    name: str
    description: str
    justification: str
    
    # Financial
    amount: MoneyAmount
    cost_breakdown: Optional[List[CostBreakdown]] = None
    roi_percentage: Optional[Decimal] = None
    payback_period_months: Optional[int] = None
    
    # Status
    status: ProposalStatus
    priority: ProposalPriority
    category: ProposalCategory
    
    # Dates
    created_at: datetime
    updated_at: Optional[datetime] = None
    submitted_at: Optional[datetime] = None
    approved_at: Optional[datetime] = None
    
    expected_start_date: Optional[date] = None
    expected_completion_date: Optional[date] = None
    
    # People
    created_by: UUID
    created_by_name: str
    department_id: Optional[UUID] = None
    department_name: Optional[str] = None
    
    # Approval
    current_approver_id: Optional[UUID] = None
    current_approver_name: Optional[str] = None
    approval_level: int = Field(0, description="Current approval level")
    total_approval_levels: int = Field(0, description="Total levels required")
    
    # Additional
    tags: List[str] = Field(default_factory=list)
    attachments: List[str] = Field(default_factory=list)
    
    # Computed fields
    is_editable: bool = Field(..., description="Whether proposal can be edited")
    is_deletable: bool = Field(..., description="Whether proposal can be deleted")
    available_actions: List[str] = Field(
        default_factory=list,
        description="Available actions for current user"
    )
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "id": "123e4567-e89b-12d3-a456-426614174000",
                "proposal_no": "CAP-2024-001",
                "name": "Data Center Expansion",
                "status": "pending_approval",
                "amount": {"amount": "250000.00", "currency": "INR"},
                "priority": "high",
                "created_at": "2024-01-15T10:30:00Z",
                "is_editable": False,
                "available_actions": ["view", "approve", "reject"]
            }
        }
    )


class ProposalListResponse(PaginatedResponse[ProposalResponse]):
    """Paginated list of proposals."""
    
    # Summary statistics
    summary: Optional[Dict[str, Any]] = Field(
        None,
        description="Summary statistics for the filtered results"
    )
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "items": [],
                "total": 50,
                "page": 1,
                "page_size": 20,
                "total_pages": 3,
                "has_next": True,
                "has_previous": False,
                "summary": {
                    "total_amount": "5000000.00",
                    "by_status": {
                        "draft": 10,
                        "pending_approval": 15,
                        "approved": 20,
                        "rejected": 5
                    }
                }
            }
        }
    )


class BulkActionRequest(BaseRequest):
    """Request for bulk operations on proposals."""
    
    proposal_ids: List[UUID] = Field(
        ...,
        min_length=1,
        max_length=100,
        description="List of proposal IDs to operate on"
    )
    
    action: Literal["approve", "reject", "delete", "archive", "export"] = Field(
        ...,
        description="Action to perform"
    )
    
    comments: Optional[str] = Field(
        None,
        max_length=2000,
        description="Comments for the action"
    )
    
    @field_validator('proposal_ids')
    @classmethod
    def validate_unique_ids(cls, v: List[UUID]) -> List[UUID]:
        """Ensure all IDs are unique."""
        if len(v) != len(set(v)):
            raise ValueError("Duplicate proposal IDs not allowed")
        return v


class BulkActionResponse(BaseResponse):
    """Response for bulk operations."""
    
    total: int = Field(..., description="Total proposals processed")
    succeeded: int = Field(..., description="Number of successful operations")
    failed: int = Field(..., description="Number of failed operations")
    
    results: List[Dict[str, Any]] = Field(
        ...,
        description="Individual results for each proposal"
    )
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": True,
                "message": "Bulk operation completed",
                "total": 5,
                "succeeded": 4,
                "failed": 1,
                "results": [
                    {"id": "uuid1", "success": True},
                    {"id": "uuid2", "success": True},
                    {"id": "uuid3", "success": False, "error": "Already approved"}
                ]
            }
        }
    )