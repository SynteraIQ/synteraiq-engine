"""
Approval Matrix API Contracts (Simplified)

Pydantic models for simplified JSON-based approval matrix system.
"""

from decimal import Decimal
from typing import Optional, List, Dict, Any
from uuid import UUID
from pydantic import BaseModel, Field, field_validator


# ========== ApprovalLevel (JSON) ==========

class ApprovalLevelData(BaseModel):
    """JSON data for a single approval level (embedded in matrix)."""

    level: int = Field(..., ge=1, le=20, description="Sequential order (1-20)")
    business_role_code: str = Field(..., min_length=1, max_length=50, description="Business role code (e.g., 'GM', 'VP')")
    resolver: Optional[str] = Field(None, description="Resolver type: 'requesting_department', 'donor_departments', 'account'")
    sla_hours: Optional[int] = Field(None, ge=1, description="SLA in hours")
    can_delegate: bool = Field(False, description="Can approver delegate?")
    is_parallel: bool = Field(False, description="Parallel approval at this level?")
    name: Optional[str] = Field(None, description="Human-readable step name (e.g., 'Source HOD Approval')")
    can_edit_allocations: Optional[bool] = Field(None, description="Allow editing project allocations (cross-util only)")

    @field_validator('resolver')
    @classmethod
    def validate_resolver(cls, v):
        """Validate resolver type if provided."""
        if v is not None:
            valid_resolvers = ['requesting_department', 'donor_departments', 'account']
            if v not in valid_resolvers:
                raise ValueError(f"Resolver must be one of: {', '.join(valid_resolvers)}")
        return v


# ========== ApprovalMatrix Contracts ==========

class ApprovalMatrixCreateRequest(BaseModel):
    """Request model for creating an approval matrix with JSON levels."""

    name: str = Field(..., min_length=1, max_length=100, description="Matrix name (e.g., '5-10L Budgeted')")
    description: Optional[str] = Field(None, description="Description")
    workspace_id: Optional[UUID] = Field(None, description="Workspace scope (null = account-level)")
    playbook_id: Optional[UUID] = Field(None, description="Playbook scope (null = all)")
    conditions: Dict[str, Any] = Field(..., description="Matching conditions (JSON)")
    approval_levels: List[ApprovalLevelData] = Field(..., min_items=1, description="Approval sequence as JSON array")
    priority: int = Field(50, ge=1, le=100, description="Priority (higher = check first)")
    is_active: bool = Field(True, description="Active status")

    @field_validator('conditions')
    @classmethod
    def validate_conditions(cls, v):
        """Ensure conditions has required fields."""
        if not v:
            raise ValueError('Conditions cannot be empty')

        # Check if this is a cross-util matrix
        workflow_type = v.get('workflow_type')

        if workflow_type == 'cross_utilization':
            # For cross-util matrices, amount fields are NOT required
            # A single cross-util matrix applies to all cross-util requests regardless of amount
            pass
        else:
            # For regular proposal matrices, amount_min is required
            if 'amount_min' not in v:
                raise ValueError('Condition "amount_min" is required for non-cross-util matrices')

            # Validate amount_max if present
            if 'amount_max' in v and v['amount_max'] is not None:
                if v['amount_max'] < v['amount_min']:
                    raise ValueError('amount_max must be >= amount_min')

        return v

    @field_validator('approval_levels')
    @classmethod
    def validate_levels(cls, v):
        """Ensure level ordering is sequential starting from 1."""
        if not v:
            raise ValueError('At least one approval level required')

        orders = sorted([level.level for level in v])
        if orders[0] != 1:
            raise ValueError('First level must be order 1')

        # Check for duplicates
        if len(orders) != len(set(orders)):
            raise ValueError('Duplicate level values not allowed')

        return v


class ApprovalMatrixUpdateRequest(BaseModel):
    """Request model for updating an approval matrix."""

    name: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = None
    conditions: Optional[Dict[str, Any]] = None
    approval_levels: Optional[List[ApprovalLevelData]] = None
    priority: Optional[int] = Field(None, ge=1, le=100)
    is_active: Optional[bool] = None


class ApprovalMatrixResponse(BaseModel):
    """Response model for approval matrix with JSON levels."""

    id: UUID
    account_id: UUID
    workspace_id: Optional[UUID]
    playbook_id: Optional[UUID]
    name: str
    description: Optional[str]
    conditions: Dict[str, Any]
    approval_levels: List[Dict[str, Any]]  # JSON array of levels
    priority: int
    is_active: bool
    created_at: str
    updated_at: str

    model_config = {"from_attributes": True}


class ApprovalMatrixListResponse(BaseModel):
    """Response model for list of approval matrices."""

    items: List[ApprovalMatrixResponse]
    total: int
    page: int
    page_size: int


class ApprovalMatrixFilters(BaseModel):
    """Query filters for approval matrices."""

    workspace_id: Optional[UUID] = None
    playbook_id: Optional[UUID] = None
    is_active: Optional[bool] = None
    page: int = Field(1, ge=1)
    page_size: int = Field(100, ge=1, le=1000)


# ========== Resolution Contracts ==========

class ResolveApprovalMatrixRequest(BaseModel):
    """Request to resolve approval matrix for a proposal."""

    amount: Decimal = Field(..., ge=0, description="Proposal amount")
    is_budgeted: bool = Field(..., description="Is proposal budgeted in AOP?")
    workspace_id: Optional[UUID] = None
    playbook_id: Optional[UUID] = None
    category: Optional[str] = None
    department_id: Optional[UUID] = None
    urgency: Optional[str] = None


class ResolveApprovalMatrixResponse(BaseModel):
    """Response with resolved approval matrix."""

    matrix: Optional[ApprovalMatrixResponse]
    message: str
