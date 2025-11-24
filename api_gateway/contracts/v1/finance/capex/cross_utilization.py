"""
Cross-Utilization Contracts - API request/response models

Defines Pydantic models for cross-utilization budget reallocation operations.
"""

from typing import Optional, List, Dict
from uuid import UUID
from decimal import Decimal
from datetime import datetime
from pydantic import BaseModel, Field, field_validator


# =====================================================
# REQUEST MODELS
# =====================================================

class CrossUtilizationRequestCreate(BaseModel):
    """Request model for creating a cross-utilization request"""

    playbook_id: UUID = Field(..., description="Playbook ID (for configuration)")
    triggering_entity_type: str = Field(..., description="What initiated this (e.g., 'CapExProposal')")
    triggering_entity_id: UUID = Field(..., description="ID of triggering entity")
    requesting_entity_type: str = Field(..., description="Who needs budget (e.g., 'Department', 'Workspace')")
    requesting_entity_id: UUID = Field(..., description="ID of requesting entity")
    type: str = Field(..., description="'internal' or 'external'")
    requested_amount: Decimal = Field(..., gt=0, description="Amount requested")
    justification: str = Field(..., min_length=10, description="Why budget is needed")

    @field_validator('type')
    @classmethod
    def validate_type(cls, v: str) -> str:
        """Validate request type."""
        if v not in ['internal', 'external']:
            raise ValueError("Type must be 'internal' or 'external'")
        return v

    @field_validator('triggering_entity_type', 'requesting_entity_type')
    @classmethod
    def validate_entity_type(cls, v: str) -> str:
        """Validate entity type format."""
        valid_types = [
            'CapExProposal', 'HiringRequest', 'PurchaseOrder',
            'Department', 'Workspace', 'User', 'Project', 'Account'
        ]
        if v not in valid_types:
            raise ValueError(f"Invalid entity type. Must be one of: {', '.join(valid_types)}")
        return v


class BudgetAllocationInput(BaseModel):
    """Input model for budget allocation"""

    donor_budget_id: UUID = Field(..., description="BudgetAllocation ID to use as source")
    allocated_amount: Decimal = Field(..., gt=0, description="Amount to allocate from this source")


class CrossUtilizationAllocateRequest(BaseModel):
    """Request model for allocating budgets to a request"""

    allocations: List[BudgetAllocationInput] = Field(..., min_length=1, description="List of budget allocations")

    @field_validator('allocations')
    @classmethod
    def validate_allocations(cls, v: List[BudgetAllocationInput]) -> List[BudgetAllocationInput]:
        """Validate allocations list."""
        if not v:
            raise ValueError("At least one allocation is required")

        # Check for duplicate donor budgets
        donor_ids = [alloc.donor_budget_id for alloc in v]
        if len(donor_ids) != len(set(donor_ids)):
            raise ValueError("Duplicate donor budgets not allowed")

        return v


class CrossUtilizationUpdateRequest(BaseModel):
    """Request model for updating a cross-utilization request"""

    justification: Optional[str] = Field(None, min_length=10, description="Updated justification")
    status: Optional[str] = Field(None, description="Updated status")

    @field_validator('status')
    @classmethod
    def validate_status(cls, v: Optional[str]) -> Optional[str]:
        """Validate status."""
        if v is not None:
            valid_statuses = ['draft', 'submitted', 'allocated', 'approved', 'rejected', 'transferred']
            if v not in valid_statuses:
                raise ValueError(f"Invalid status. Must be one of: {', '.join(valid_statuses)}")
        return v


class CrossUtilizationFilters(BaseModel):
    """Request model for filtering cross-utilization requests"""

    page: int = Field(1, ge=1, description="Page number (1-based)")
    page_size: int = Field(20, ge=1, le=100, description="Items per page")
    status: Optional[str] = Field(None, description="Filter by status")
    type: Optional[str] = Field(None, description="Filter by type ('internal' or 'external')")
    playbook_id: Optional[UUID] = Field(None, description="Filter by playbook")
    workspace_id: Optional[UUID] = Field(None, description="Filter by workspace")
    triggering_entity_type: Optional[str] = Field(None, description="Filter by triggering entity type")
    requesting_entity_type: Optional[str] = Field(None, description="Filter by requesting entity type")


# =====================================================
# RESPONSE MODELS
# =====================================================

class AllocationResponse(BaseModel):
    """Response model for a budget allocation"""

    id: UUID
    donor_budget_id: UUID
    allocated_amount: Decimal
    allocated_amount_display: Optional[str] = None  # Formatted: "₹1,234,567.89"
    allocated_amount_abs: Optional[Decimal] = Field(
        None,
        description="Allocated amount converted to absolute rupees"
    )
    allocated_amount_display_value: Optional[Decimal] = Field(
        None,
        description="Allocated amount in display units (e.g., Lacs)"
    )
    allocated_amount_currency_unit: Optional[str] = Field(
        None,
        description="Display unit for allocated amount"
    )
    status: str
    allocated_by: UUID
    donor_name: Optional[str] = None
    donor_code: Optional[str] = None
    donor_available_budget: Optional[Decimal] = None
    donor_available_budget_display: Optional[str] = None  # Formatted: "₹1,234,567.89"
    donor_available_budget_abs: Optional[Decimal] = Field(
        None,
        description="Donor available budget converted to absolute rupees"
    )
    donor_available_budget_display_value: Optional[Decimal] = Field(
        None,
        description="Donor available budget in display units"
    )
    donor_available_budget_currency_unit: Optional[str] = Field(
        None,
        description="Display unit for donor available budget"
    )
    created_at: datetime

    class Config:
        from_attributes = True


class CrossUtilizationRequestResponse(BaseModel):
    """Response model for a cross-utilization request"""

    id: UUID
    account_id: UUID
    workspace_id: Optional[UUID] = None  # None for account-level (external) cross-utilization
    playbook_id: UUID
    triggering_entity_type: str
    triggering_entity_id: UUID
    requesting_entity_type: str
    requesting_entity_id: UUID
    type: str
    requested_amount: Decimal
    requested_amount_display: Optional[str] = None  # Formatted: "₹1,234,567.89"
    requested_amount_abs: Optional[Decimal] = Field(
        None,
        description="Requested amount converted to absolute rupees"
    )
    requested_amount_display_value: Optional[Decimal] = Field(
        None,
        description="Requested amount in display units"
    )
    requested_amount_currency_unit: Optional[str] = Field(
        None,
        description="Display unit for requested amount"
    )
    total_allocated: Decimal
    total_allocated_display: Optional[str] = None  # Formatted: "₹1,234,567.89"
    total_allocated_abs: Optional[Decimal] = Field(
        None,
        description="Total allocated amount converted to absolute rupees"
    )
    total_allocated_display_value: Optional[Decimal] = Field(
        None,
        description="Total allocated amount in display units"
    )
    total_allocated_currency_unit: Optional[str] = Field(
        None,
        description="Display unit for total allocated amount"
    )
    justification: Optional[str] = None
    status: str
    initiated_by: UUID
    created_at: datetime
    updated_at: datetime
    allocations: List[AllocationResponse] = []

    class Config:
        from_attributes = True


class CrossUtilizationRequestListResponse(BaseModel):
    """Response model for list of cross-utilization requests"""

    items: List[CrossUtilizationRequestResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


# =====================================================
# BUSINESS ROLE & ROLE MAP CONTRACTS
# =====================================================

class BusinessRoleCreateRequest(BaseModel):
    """Request model for creating a business role"""

    playbook_id: Optional[UUID] = Field(None, description="Optional playbook (None = global)")
    code: str = Field(..., min_length=1, max_length=50, description="Role code (e.g., 'HOD', 'SPG')")
    name: str = Field(..., min_length=1, max_length=100, description="Role name")
    category: Optional[str] = Field(None, max_length=50, description="Category (e.g., 'finance', 'operations')")
    scope: str = Field("account", description="'account', 'workspace', 'department', 'project'")
    description: Optional[str] = Field(None, description="Detailed description")

    @field_validator('scope')
    @classmethod
    def validate_scope(cls, v: str) -> str:
        """Validate scope."""
        valid_scopes = ['account', 'workspace', 'department', 'project']
        if v not in valid_scopes:
            raise ValueError(f"Invalid scope. Must be one of: {', '.join(valid_scopes)}")
        return v


class BusinessRoleUpdateRequest(BaseModel):
    """Request model for updating a business role"""

    name: Optional[str] = Field(None, min_length=1, max_length=100)
    category: Optional[str] = Field(None, max_length=50)
    description: Optional[str] = None


class BusinessRoleResponse(BaseModel):
    """Response model for a business role"""

    id: UUID
    account_id: UUID
    playbook_id: Optional[UUID] = None
    code: str
    name: str
    category: Optional[str] = None
    scope: str
    description: Optional[str] = None
    user_count: Optional[int] = None
    created_at: datetime

    class Config:
        from_attributes = True


class RoleMapCreateRequest(BaseModel):
    """Request model for creating a role mapping"""

    business_role_id: UUID = Field(..., description="BusinessRole ID")
    user_id: UUID = Field(..., description="User ID to assign")
    workspace_id: Optional[UUID] = Field(None, description="Optional workspace scope")
    department_id: Optional[UUID] = Field(None, description="Optional department scope")
    playbook_id: Optional[UUID] = Field(None, description="Optional playbook scope")
    valid_from: Optional[datetime] = Field(None, description="When assignment becomes effective")
    valid_to: Optional[datetime] = Field(None, description="When assignment expires")
    is_primary: bool = Field(True, description="Primary assignment")
    notes: Optional[str] = Field(None, max_length=500, description="Assignment notes")


class RoleMapUpdateRequest(BaseModel):
    """Request model for updating a role mapping"""

    valid_from: Optional[datetime] = None
    valid_to: Optional[datetime] = None
    is_primary: Optional[bool] = None
    notes: Optional[str] = Field(None, max_length=500)


class RoleMapResponse(BaseModel):
    """Response model for a role mapping"""

    id: UUID
    account_id: UUID
    workspace_id: Optional[UUID] = None
    department_id: Optional[UUID] = None
    playbook_id: Optional[UUID] = None
    business_role_id: UUID
    user_id: UUID
    valid_from: Optional[datetime] = None
    valid_to: Optional[datetime] = None
    is_primary: bool
    notes: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class RoleResolveRequest(BaseModel):
    """Request model for resolving a role"""

    role_code: str = Field(..., description="Role code to resolve (e.g., 'HOD', 'SPG')")
    workspace_id: Optional[UUID] = None
    department_id: Optional[UUID] = None
    playbook_id: Optional[UUID] = None


class RoleResolveResponse(BaseModel):
    """Response model for role resolution"""

    role_code: str
    user_id: UUID
    user_name: str
    user_email: str
    context: Dict[str, Optional[UUID]] = Field(default_factory=dict)

