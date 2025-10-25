"""
Approval Threshold API Contracts

Pydantic models for approval threshold API requests/responses.
"""

from decimal import Decimal
from typing import Optional
from uuid import UUID
from pydantic import BaseModel, Field, field_validator


class ApprovalThresholdCreateRequest(BaseModel):
    """Request model for creating an approval threshold."""

    workspace_id: UUID = Field(..., description="Workspace ID")
    playbook_id: Optional[UUID] = Field(None, description="Optional playbook ID")
    min_amount: Decimal = Field(..., ge=0, description="Minimum amount (inclusive)")
    max_amount: Optional[Decimal] = Field(None, ge=0, description="Maximum amount (inclusive), null = unlimited")
    approval_role: str = Field(..., min_length=1, max_length=50, description="Role code for approval (e.g., 'HOD', 'CFO')")
    approval_level: int = Field(..., ge=1, le=10, description="Approval sequence order (1-10)")
    approval_title: str = Field(..., min_length=1, max_length=100, description="Display title for approval step")
    description: Optional[str] = Field(None, max_length=500, description="Description of this threshold")
    auto_approve_below: Optional[Decimal] = Field(None, ge=0, description="Auto-approve if amount below this")
    skip_if_budgeted: bool = Field(False, description="Skip approval if proposal is budgeted")
    skip_if_recurring: bool = Field(False, description="Skip if similar proposal approved recently")
    is_active: bool = Field(True, description="Whether threshold is active")

    @field_validator('max_amount')
    @classmethod
    def validate_max_amount(cls, v, info):
        """Ensure max_amount >= min_amount"""
        if v is not None and 'min_amount' in info.data:
            min_amount = info.data['min_amount']
            if v < min_amount:
                raise ValueError('max_amount must be >= min_amount')
        return v


class ApprovalThresholdUpdateRequest(BaseModel):
    """Request model for updating an approval threshold."""

    min_amount: Optional[Decimal] = Field(None, ge=0)
    max_amount: Optional[Decimal] = Field(None, ge=0)
    approval_role: Optional[str] = Field(None, min_length=1, max_length=50)
    approval_level: Optional[int] = Field(None, ge=1, le=10)
    approval_title: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = Field(None, max_length=500)
    auto_approve_below: Optional[Decimal] = Field(None, ge=0)
    skip_if_budgeted: Optional[bool] = None
    skip_if_recurring: Optional[bool] = None
    is_active: Optional[bool] = None


class ApprovalThresholdResponse(BaseModel):
    """Response model for approval threshold."""

    id: UUID
    account_id: UUID
    workspace_id: UUID
    playbook_id: Optional[UUID]
    min_amount: Decimal
    max_amount: Optional[Decimal]
    approval_role: str
    approval_level: int
    approval_title: str
    description: Optional[str]
    auto_approve_below: Optional[Decimal]
    skip_if_budgeted: bool
    skip_if_recurring: bool
    is_active: bool
    created_at: str
    updated_at: str

    # Computed fields
    amount_range_display: Optional[str] = None

    model_config = {"from_attributes": True}


class ApprovalThresholdListResponse(BaseModel):
    """Response model for list of approval thresholds."""

    items: list[ApprovalThresholdResponse]
    total: int
    page: int
    page_size: int


class ApprovalThresholdFilters(BaseModel):
    """Query filters for approval thresholds."""

    workspace_id: Optional[UUID] = None
    playbook_id: Optional[UUID] = None
    is_active: Optional[bool] = None
    page: int = Field(1, ge=1)
    page_size: int = Field(100, ge=1, le=1000)

