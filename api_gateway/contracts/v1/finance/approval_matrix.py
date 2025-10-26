"""
Approval Matrix API Contracts

Pydantic models for approval matrix system API requests/responses.
"""

from decimal import Decimal
from typing import Optional, List, Dict, Any
from uuid import UUID
from pydantic import BaseModel, Field, field_validator


# ========== ApprovalLevel Contracts ==========

class ApprovalLevelRequest(BaseModel):
    """Request model for creating/updating an approval level."""

    level_order: int = Field(..., ge=1, le=20, description="Sequential order (1-20)")
    role_code: str = Field(..., min_length=1, max_length=50, description="Business role code")
    role_title: str = Field(..., min_length=1, max_length=100, description="Display title")
    sla_hours: Optional[int] = Field(None, ge=1, description="SLA in hours")
    can_delegate: bool = Field(False, description="Can approver delegate?")
    is_parallel: bool = Field(False, description="Parallel approval at this level?")


class ApprovalLevelResponse(BaseModel):
    """Response model for approval level."""

    id: UUID
    chain_id: UUID
    level_order: int
    role_code: str
    role_title: str
    sla_hours: Optional[int]
    can_delegate: bool
    is_parallel: bool
    created_at: str

    model_config = {"from_attributes": True}


# ========== ApprovalChain Contracts ==========

class ApprovalChainCreateRequest(BaseModel):
    """Request model for creating an approval chain."""

    name: str = Field(..., min_length=1, max_length=100, description="Chain name")
    description: Optional[str] = Field(None, description="Description")
    levels: List[ApprovalLevelRequest] = Field(..., min_items=1, description="Approval levels")

    @field_validator('levels')
    @classmethod
    def validate_levels(cls, v):
        """Ensure level_order is sequential starting from 1."""
        if not v:
            raise ValueError('At least one approval level required')

        orders = sorted([level.level_order for level in v])
        if orders[0] != 1:
            raise ValueError('First level must be order 1')

        # Check for duplicates
        if len(orders) != len(set(orders)):
            raise ValueError('Duplicate level_order values not allowed')

        return v


class ApprovalChainUpdateRequest(BaseModel):
    """Request model for updating an approval chain."""

    name: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = None
    is_active: Optional[bool] = None


class ApprovalChainResponse(BaseModel):
    """Response model for approval chain."""

    id: UUID
    account_id: UUID
    name: str
    description: Optional[str]
    is_active: bool
    levels: List[ApprovalLevelResponse]
    created_at: str
    updated_at: str

    model_config = {"from_attributes": True}


class ApprovalChainListResponse(BaseModel):
    """Response model for list of approval chains."""

    items: List[ApprovalChainResponse]
    total: int


# ========== ApprovalMatrix Contracts ==========

class ApprovalMatrixCreateRequest(BaseModel):
    """Request model for creating an approval matrix."""

    name: str = Field(..., min_length=1, max_length=100, description="Matrix name")
    description: Optional[str] = Field(None, description="Description")
    workspace_id: Optional[UUID] = Field(None, description="Workspace scope (null = account-level)")
    playbook_id: Optional[UUID] = Field(None, description="Playbook scope (null = all)")
    conditions: Dict[str, Any] = Field(..., description="Matching conditions (JSON)")
    approval_chain_id: UUID = Field(..., description="Chain to apply")
    priority: int = Field(50, ge=1, le=100, description="Priority (higher = check first)")
    is_active: bool = Field(True, description="Active status")

    @field_validator('conditions')
    @classmethod
    def validate_conditions(cls, v):
        """Ensure conditions has required fields."""
        if not v:
            raise ValueError('Conditions cannot be empty')

        # amount_min is required
        if 'amount_min' not in v:
            raise ValueError('Condition "amount_min" is required')

        # Validate amount_max if present
        if 'amount_max' in v and v['amount_max'] is not None:
            if v['amount_max'] < v['amount_min']:
                raise ValueError('amount_max must be >= amount_min')

        return v


class ApprovalMatrixUpdateRequest(BaseModel):
    """Request model for updating an approval matrix."""

    name: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = None
    conditions: Optional[Dict[str, Any]] = None
    approval_chain_id: Optional[UUID] = None
    priority: Optional[int] = Field(None, ge=1, le=100)
    is_active: Optional[bool] = None


class ApprovalMatrixResponse(BaseModel):
    """Response model for approval matrix."""

    id: UUID
    account_id: UUID
    workspace_id: Optional[UUID]
    playbook_id: Optional[UUID]
    name: str
    description: Optional[str]
    conditions: Dict[str, Any]
    priority: int
    approval_chain_id: UUID
    chain: ApprovalChainResponse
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

class ResolveApprovalChainRequest(BaseModel):
    """Request to resolve approval chain for a proposal."""

    amount: Decimal = Field(..., ge=0, description="Proposal amount")
    is_budgeted: bool = Field(..., description="Is proposal budgeted in AOP?")
    workspace_id: Optional[UUID] = None
    playbook_id: Optional[UUID] = None
    category: Optional[str] = None
    department_id: Optional[UUID] = None
    urgency: Optional[str] = None


class ResolveApprovalChainResponse(BaseModel):
    """Response with resolved approval chain."""

    chain: Optional[ApprovalChainResponse]
    matched_matrix: Optional[ApprovalMatrixResponse]
    message: str

