"""
CapEx Proposal Schemas

Pydantic schemas for CapEx Proposal CRUD operations with multi-currency support.
All monetary computations and totals are returned in account's base currency.
"""

from typing import Optional, Dict, Any, List
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict, field_validator, model_validator

from core_platform.entities.finance import ProposalCategory, ProposalStatus, AttachmentType
from core_platform.schemas.utils.validators import normalize_enum_validator


# ============================================================================
# Create Schemas
# ============================================================================

class CapExProposalCreate(BaseModel):
    """
    Schema for creating a new CapEx proposal.
    
    Multi-Currency Behavior:
    - Currency defaults to account base currency if not specified
    - Exchange rate REQUIRED if currency is not base currency
    - Amount in base currency auto-computed if not provided
    - All validations ensure accurate currency conversion
    """
    
    # Basic Information
    proposal_no: Optional[str] = Field(
        None, 
        max_length=50,
        description="Unique proposal number (auto-generated if not provided). Format: CPX-YYYY-MM-XXXXX",
        example="CPX-2024-01-AB123"
    )
    name: str = Field(..., min_length=1, max_length=255, description="Proposal name")
    description: Optional[str] = Field(None, description="Detailed description")
    justification: Optional[str] = Field(None, description="Business justification")
    payback_roi: Optional[str] = Field(None, description="Payback period and ROI details")
    
    # Workspace and Category
    workspace_id: Optional[UUID] = Field(
        None,
        description="Workspace ID where this proposal belongs (auto-determined if not provided)"
    )
    category: ProposalCategory = Field(
        ProposalCategory.BUDGETED,
        description="Budgeted (linked to AOP) or Unbudgeted"
    )
    aop_project_id: Optional[UUID] = Field(
        None,
        description="Reference to AOP project if budgeted"
    )
    
    # Multi-Currency Budget Fields
    currency: Optional[str] = Field(
        None,
        max_length=3,
        description="Currency code (defaults to account base currency)"
    )
    budget_requested: Decimal = Field(
        ...,
        gt=0,
        description="Budget amount in specified currency"
    )
    exchange_rate: Optional[Decimal] = Field(
        None,
        gt=0,
        description="Exchange rate to base currency (REQUIRED for foreign currency)"
    )
    budget_base: Optional[Decimal] = Field(
        None,
        description="Amount in base currency (auto-computed if not provided)"
    )
    
    # Cost Breakdown (in base currency)
    cost_breakdown: Optional[Dict[str, Dict[str, float]]] = Field(
        default=None,  # Make it optional for MVP
        description='Cost breakdown by type and year IN BASE CURRENCY, e.g. {"capex": {"FY26": 50000}}'
    )
    
    # Additional fields
    priority: str = Field("medium", description="Priority: low, medium, high, critical")
    expected_completion_date: Optional[datetime] = Field(None)
    vendor_details: Dict[str, Any] = Field(default_factory=dict)
    
    # Add validators for enum fields
    _normalize_category = field_validator('category', mode='before')(
        lambda cls, v: v.lower() if isinstance(v, str) else v
    )
    _normalize_priority = field_validator('priority', mode='before')(
        lambda cls, v: v.lower() if isinstance(v, str) else v
    )
    
    @field_validator('proposal_no')
    @classmethod
    def validate_proposal_no(cls, v: Optional[str]) -> Optional[str]:
        """Validate proposal number format if provided."""
        if v is not None and v.strip():  # Only validate if not empty
            import re
            # More flexible pattern: allows various formats
            # Examples: CPX-2024-01-001, CAPEX-2025-XXX, etc
            pattern = r'^[A-Z0-9\-]+$'
            if not re.match(pattern, v):
                raise ValueError(
                    "Invalid proposal number format. Use uppercase letters, numbers, and hyphens only."
                )
        return v if v and v.strip() else None  # Return None for empty strings
    
    @model_validator(mode='after')
    def validate_currency_and_aop(self):
        """
        Validate:
        1. AOP linking requirements
        2. Foreign currency MUST have exchange rate
        3. Auto-compute amount_in_base if not provided
        """
        # Validate AOP linking
        if self.category == ProposalCategory.BUDGETED and not self.aop_project_id:
            raise ValueError("AOP project ID is required for budgeted proposals")
        
        if self.category == ProposalCategory.UNBUDGETED and self.aop_project_id:
            raise ValueError("AOP project ID should not be set for unbudgeted proposals")
        
        # Currency validation - handled by service since it needs base currency info
        # Service will:
        # 1. Default to base currency if not specified
        # 2. Validate exchange rate for foreign currencies
        # 3. Auto-compute amount_in_base
        
        # Basic validation here
        if self.budget_requested and self.exchange_rate:
            computed_base = self.budget_requested * self.exchange_rate
            
            if self.budget_base is None:
                self.budget_base = computed_base
            else:
                # Validate accuracy
                tolerance = Decimal("0.01")
                if abs(computed_base - self.budget_base) > tolerance:
                    raise ValueError(
                        f"Currency conversion error: "
                        f"{self.budget_requested} * {self.exchange_rate} = {computed_base}, "
                        f"but budget_base is {self.budget_base}"
                    )
        
        return self


# ============================================================================
# Update Schemas
# ============================================================================

class CapExProposalUpdate(BaseModel):
    """
    Schema for updating a CapEx proposal.
    
    Multi-Currency Behavior:
    - Exchange rate REQUIRED if changing to foreign currency
    - All amounts recomputed in base currency
    - Only allows updates when status is DRAFT
    """
    
    # Basic Information (all optional for updates)
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    justification: Optional[str] = None
    payback_roi: Optional[str] = None
    
    # Category and linking
    category: Optional[ProposalCategory] = None
    aop_project_id: Optional[UUID] = None
    
    # Department
    
    # Multi-Currency Budget Fields
    currency: Optional[str] = Field(None, max_length=3)
    budget_requested: Optional[Decimal] = Field(None, gt=0)
    exchange_rate: Optional[Decimal] = Field(None, gt=0)
    budget_base: Optional[Decimal] = None
    
    # Cost Breakdown (in base currency)
    cost_breakdown: Optional[Dict[str, Dict[str, float]]] = None
    
    # Additional fields
    priority: Optional[str] = None
    expected_completion_date: Optional[datetime] = None
    vendor_details: Optional[Dict[str, Any]] = None
    
    # Add validators for enum fields
    _normalize_category = field_validator('category', mode='before')(
        lambda cls, v: v.lower() if isinstance(v, str) else v
    )
    _normalize_priority = field_validator('priority', mode='before')(
        lambda cls, v: v.lower() if isinstance(v, str) else v
    )
    
    @model_validator(mode='after')
    def validate_updates(self):
        """Validate currency updates are consistent"""
        if self.budget_requested is not None and self.exchange_rate is not None:
            computed_base = self.budget_requested * self.exchange_rate
            
            if self.budget_base is not None:
                tolerance = Decimal("0.01")
                if abs(computed_base - self.budget_base) > tolerance:
                    raise ValueError(
                        f"Currency conversion error in update: "
                        f"{self.budget_requested} * {self.exchange_rate} = {computed_base}, "
                        f"but budget_base is {self.budget_base}"
                    )
        
        return self


# ============================================================================
# Response Schemas with Nested Data
# ============================================================================

class CapExProposalResponse(BaseModel):
    """
    Full response schema for CapEx proposal with nested attachments.
    
    All monetary values are in account's base currency unless specified.
    Includes computed fields and full relationship data.
    """
    model_config = ConfigDict(from_attributes=True)
    
    # Core fields
    id: UUID
    account_id: UUID
    proposal_no: str
    
    # Basic Information
    name: str
    description: Optional[str]
    justification: Optional[str]
    payback_roi: Optional[str]
    
    # Category and linking
    category: ProposalCategory
    aop_project_id: Optional[UUID]
    aop_project_name: Optional[str] = Field(None, description="Name of linked AOP project")
    
    # Department
    department_name: Optional[str] = Field(None, description="Department/workspace name")
    
    # Status
    status: ProposalStatus
    submitted_by: Optional[UUID]
    
    # Add validators for enum fields
    _normalize_category = field_validator('category', mode='before')(
        lambda cls, v: v.lower() if isinstance(v, str) else v
    )
    _normalize_status = field_validator('status', mode='before')(
        lambda cls, v: v.lower() if isinstance(v, str) else v
    )
    _normalize_priority = field_validator('priority', mode='before')(
        lambda cls, v: v.lower() if isinstance(v, str) else v
    )
    submitter_name: Optional[str] = Field(None, description="Name of submitter")
    submitted_at: Optional[datetime]
    
    # Multi-Currency Budget Fields
    currency: str = Field(..., description="Original request currency")
    budget_requested: Decimal = Field(..., description="Amount in original currency")
    exchange_rate: Decimal = Field(..., description="Exchange rate to base currency")
    budget_base: Decimal = Field(..., description="Amount in BASE CURRENCY")
    base_currency: str = Field(..., description="Account's base currency")
    currency_note: str = Field(
        "All computed totals are in base currency",
        description="Currency computation note"
    )
    
    # Cost Breakdown (ALL IN BASE CURRENCY)
    cost_breakdown: Dict[str, Dict[str, float]] = Field(
        ...,
        description="Cost breakdown by type and year in BASE CURRENCY"
    )
    total_capex: Decimal = Field(..., description="Total CapEx in BASE CURRENCY")
    total_opex: Decimal = Field(..., description="Total OpEx in BASE CURRENCY")
    total_cost: Decimal = Field(..., description="Total cost (CapEx + OpEx) in BASE CURRENCY")
    
    # Approval Details
    approved_by: Optional[UUID]
    approver_name: Optional[str] = Field(None, description="Name of approver")
    approved_at: Optional[datetime]
    approval_notes: Optional[str]
    rejection_reason: Optional[str]
    
    # Additional fields
    priority: str
    expected_completion_date: Optional[datetime]
    vendor_details: Dict[str, Any]
    
    # Attachments (MVP: transient in workflow only, not persisted)
    attachment_count: int = Field(0, description="Number of file attachments")
    has_attachments: bool = Field(False, description="Whether proposal has attachments")
    
    # Workflow
    workflow_template_id: Optional[UUID] = Field(None, description="Workflow template ID")
    workflow_definition_id: Optional[UUID] = Field(None, description="Workflow definition ID (specific version)")
    workflow_instance_id: Optional[str] = Field(None, description="Workflow run instance ID")
    workflow_state: Dict[str, Any]
    
    # Computed properties
    is_budgeted: bool = Field(..., description="Whether proposal is linked to AOP")
    is_approved: bool = Field(..., description="Whether proposal is approved")
    is_editable: bool = Field(..., description="Whether proposal can be edited")
    
    # Timestamps
    created_at: datetime
    updated_at: datetime
    deleted_at: Optional[datetime]
    
    @classmethod
    def from_entity(cls, entity, base_currency: str):
        """
        Create response from entity with additional context.
        
        Args:
            entity: CapExProposal entity with loaded relationships
            base_currency: Account's base currency
        """
        data = {
            'id': entity.id,
            'account_id': entity.account_id,
            'proposal_no': entity.proposal_no,
            'name': entity.name,
            'description': entity.description,
            'justification': entity.justification,
            'payback_roi': entity.payback_roi,
            'category': entity.category,
            'aop_project_id': entity.aop_project_id,
                        'status': entity.status,
            'submitted_by': entity.submitted_by,
            'submitted_at': entity.submitted_at,
            'currency': entity.currency,
            'budget_requested': entity.budget_requested,
            'exchange_rate': entity.exchange_rate,
            'budget_base': entity.budget_base,
            'base_currency': base_currency,
            'currency_note': f"All computed totals are in {base_currency}",
            'cost_breakdown': entity.cost_breakdown,
            'total_capex': entity.total_capex,
            'total_opex': entity.total_opex,
            'total_cost': entity.total_cost,
            'approved_by': entity.approved_by,
            'approved_at': entity.approved_at,
            'approval_notes': entity.approval_notes,
            'rejection_reason': entity.rejection_reason,
            'priority': entity.priority,
            'expected_completion_date': entity.expected_completion_date,
            'vendor_details': entity.vendor_details,
            'workflow_template_id': entity.workflow_template_id,
            'workflow_definition_id': entity.workflow_definition_id,
            'workflow_instance_id': entity.workflow_instance_id,
            'workflow_state': entity.workflow_state,
            'is_budgeted': entity.is_budgeted,
            'is_approved': entity.is_approved,
            'is_editable': entity.is_editable,
            'created_at': entity.created_at,
            'updated_at': entity.updated_at,
            'deleted_at': entity.deleted_at
        }
        
        # Add relationship data
        if hasattr(entity, 'aop_project') and entity.aop_project:
            data['aop_project_name'] = entity.aop_project.name
        
        if hasattr(entity, 'department') and entity.department:
            data['department_name'] = entity.department.name
        
        if hasattr(entity, 'submitter') and entity.submitter:
            data['submitter_name'] = entity.submitter.display_name or f"{entity.submitter.first_name} {entity.submitter.last_name}"
        
        if hasattr(entity, 'approver') and entity.approver:
            data['approver_name'] = entity.approver.display_name or f"{entity.approver.first_name} {entity.approver.last_name}"
        
        # Attachments are handled separately in workflow
        # Not stored directly on the entity
        data['attachments'] = []
        data['attachment_count'] = 0
        data['has_attachments'] = False
        
        return cls(**data)


# ============================================================================
# List View Schema (Optimized)
# ============================================================================

class CapExProposalListItem(BaseModel):
    """
    Lightweight schema for list views.
    
    All monetary values are in account's base currency.
    Excludes heavy fields like descriptions and attachments.
    """
    model_config = ConfigDict(from_attributes=True)
    
    # Core fields
    id: UUID
    proposal_no: str
    name: str
    
    # Category and status
    category: ProposalCategory
    status: ProposalStatus
    priority: str
    
    # Add validators for enum fields
    _normalize_category = field_validator('category', mode='before')(
        lambda cls, v: v.lower() if isinstance(v, str) else v
    )
    _normalize_status = field_validator('status', mode='before')(
        lambda cls, v: v.lower() if isinstance(v, str) else v
    )
    _normalize_priority = field_validator('priority', mode='before')(
        lambda cls, v: v.lower() if isinstance(v, str) else v
    )
    
    # Department
    department_name: Optional[str] = None
    
    # AOP Link
    aop_project_id: Optional[UUID]
    aop_project_name: Optional[str] = None
    is_budgeted: bool
    
    # Budget (ALL IN BASE CURRENCY)
    budget_base: Decimal = Field(..., description="Budget in BASE CURRENCY")
    base_currency: str = Field(..., description="Account's base currency")
    original_currency: str = Field(..., description="Original request currency")
    
    # Totals (ALL IN BASE CURRENCY)
    total_capex: Decimal = Field(..., description="Total CapEx in BASE CURRENCY")
    total_opex: Decimal = Field(..., description="Total OpEx in BASE CURRENCY")
    total_cost: Decimal = Field(..., description="Total cost in BASE CURRENCY")
    
    # Submission info
    submitted_by: Optional[UUID]
    submitter_name: Optional[str] = None
    submitted_at: Optional[datetime]
    
    # Approval info
    is_approved: bool
    approved_at: Optional[datetime]
    
    # Attachments summary
    attachment_count: int = 0
    has_sow: bool = False
    has_estimate: bool = False
    
    # Timestamps
    created_at: datetime
    updated_at: datetime
    
    # Workflow fields (populated when proposal is submitted)
    workflow_template_id: Optional[UUID] = Field(None, description="Workflow template ID")
    workflow_definition_id: Optional[UUID] = Field(None, description="Workflow definition ID (specific version)") 
    workflow_instance_id: Optional[str] = Field(None, description="Workflow run instance ID")
    
    @classmethod
    def from_entity(cls, entity, base_currency: str):
        """Create list item from entity"""
        data = {
            'id': entity.id,
            'proposal_no': entity.proposal_no,
            'name': entity.name,
            'category': entity.category,
            'status': entity.status,
            'priority': entity.priority,
                        'aop_project_id': entity.aop_project_id,
            'is_budgeted': entity.is_budgeted,
            'budget_base': entity.budget_base,
            'base_currency': base_currency,
            'original_currency': entity.currency,
            'total_capex': entity.total_capex,
            'total_opex': entity.total_opex,
            'total_cost': entity.total_cost,
            'submitted_by': entity.submitted_by,
            'submitted_at': entity.submitted_at,
            'is_approved': entity.is_approved,
            'approved_at': entity.approved_at,
            'created_at': entity.created_at,
            'updated_at': entity.updated_at,
            'workflow_template_id': getattr(entity, 'workflow_template_id', None),
            'workflow_definition_id': getattr(entity, 'workflow_definition_id', None),
            'workflow_instance_id': getattr(entity, 'workflow_instance_id', None)
        }
        
        # Add relationship names if loaded
        if hasattr(entity, 'department') and entity.department:
            data['department_name'] = entity.department.name
        
        if hasattr(entity, 'aop_project') and entity.aop_project:
            data['aop_project_name'] = entity.aop_project.name
        
        if hasattr(entity, 'submitter') and entity.submitter:
            data['submitter_name'] = entity.submitter.display_name or f"{entity.submitter.first_name} {entity.submitter.last_name}"
        
        # Attachments handled separately
        data['attachment_count'] = 0
        data['has_sow'] = False
        data['has_estimate'] = False
        
        return cls(**data)


# ============================================================================
# Dashboard Metrics Schema
# ============================================================================

class CapExProposalDashboardMetrics(BaseModel):
    """
    Dashboard metrics for CapEx proposals.
    
    All monetary values are computed in account's base currency.
    Provides counts and totals by various dimensions.
    """
    
    # Currency Information
    base_currency: str = Field(..., description="Account's base currency")
    currency_note: str = Field(
        ...,
        description="Note that all monetary values are in base currency"
    )
    
    # Overall Counts
    total_proposals: int = Field(..., description="Total number of proposals")
    
    # Counts by Status
    by_status: Dict[str, int] = Field(
        ...,
        description="Count of proposals by status"
    )
    draft_count: int = 0
    submitted_count: int = 0
    pending_approval_count: int = 0
    approved_count: int = 0
    rejected_count: int = 0
    on_hold_count: int = 0
    cancelled_count: int = 0
    
    # Counts by Category
    by_category: Dict[str, int] = Field(
        ...,
        description="Count by category (budgeted/unbudgeted)"
    )
    budgeted_count: int = 0
    unbudgeted_count: int = 0
    
    # Budget Totals (ALL IN BASE CURRENCY)
    total_budget_requested: Decimal = Field(
        ...,
        description="Sum of all budget requests in BASE CURRENCY"
    )
    total_budget_approved: Decimal = Field(
        Decimal("0"),
        description="Sum of approved budgets in BASE CURRENCY"
    )
    total_budget_pending: Decimal = Field(
        Decimal("0"),
        description="Sum of pending budgets in BASE CURRENCY"
    )
    
    # Budget by Status (ALL IN BASE CURRENCY)
    budget_by_status: Dict[str, Decimal] = Field(
        default_factory=dict,
        description="Total budget by status in BASE CURRENCY"
    )
    
    # Budget by Category (ALL IN BASE CURRENCY)
    budget_by_category: Dict[str, Decimal] = Field(
        default_factory=dict,
        description="Total budget by category in BASE CURRENCY"
    )
    
    # CapEx vs OpEx Breakdown (ALL IN BASE CURRENCY)
    total_capex: Decimal = Field(
        Decimal("0"),
        description="Total CapEx across all proposals in BASE CURRENCY"
    )
    total_opex: Decimal = Field(
        Decimal("0"),
        description="Total OpEx across all proposals in BASE CURRENCY"
    )
    
    # By Department
    by_department: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Metrics by department"
    )
    
    # By Priority
    by_priority: Dict[str, int] = Field(
        default_factory=dict,
        description="Count by priority"
    )
    
    # Time-based Metrics
    submitted_this_month: int = 0
    approved_this_month: int = 0
    average_approval_days: Optional[float] = None
    
    # Currency Distribution
    by_original_currency: Dict[str, Dict[str, Any]] = Field(
        default_factory=dict,
        description="Distribution by original request currency"
    )
    
    @property
    def approval_rate(self) -> float:
        """Calculate approval rate percentage"""
        if self.total_proposals == 0:
            return 0.0
        return (self.approved_count / self.total_proposals) * 100
    
    @property
    def average_budget_per_proposal(self) -> Decimal:
        """Calculate average budget per proposal in base currency"""
        if self.total_proposals == 0:
            return Decimal("0")
        return self.total_budget_requested / self.total_proposals
    
    @property
    def capex_percentage(self) -> float:
        """Calculate CapEx percentage of total"""
        total = self.total_capex + self.total_opex
        if total == 0:
            return 0.0
        return float((self.total_capex / total) * 100)


# ============================================================================
# Workflow Schemas
# ============================================================================

class CapExProposalSubmit(BaseModel):
    """Schema for submitting a proposal for approval"""
    notes: Optional[str] = Field(None, description="Submission notes")


class CapExProposalApprove(BaseModel):
    """Schema for approving a proposal"""
    approval_notes: Optional[str] = Field(None, description="Approval notes")


class CapExProposalReject(BaseModel):
    """Schema for rejecting a proposal"""
    rejection_reason: str = Field(..., min_length=1, description="Reason for rejection")


# ============================================================================
# List/Filter Schemas
# ============================================================================

class CapExProposalFilter(BaseModel):
    """Schema for filtering CapEx proposals"""
    
    status: Optional[ProposalStatus] = None
    category: Optional[ProposalCategory] = None
    
    # Add validators for enum fields
    _normalize_status = field_validator('status', mode='before')(
        lambda cls, v: v.lower() if isinstance(v, str) else v
    )
    _normalize_category = field_validator('category', mode='before')(
        lambda cls, v: v.lower() if isinstance(v, str) else v
    )
    _normalize_priority = field_validator('priority', mode='before')(
        lambda cls, v: v.lower() if isinstance(v, str) else v
    )
    aop_project_id: Optional[UUID] = None
    priority: Optional[str] = None
    submitted_by: Optional[UUID] = None
    min_budget: Optional[Decimal] = Field(None, description="Min budget in BASE CURRENCY")
    max_budget: Optional[Decimal] = Field(None, description="Max budget in BASE CURRENCY")
    from_date: Optional[datetime] = None
    to_date: Optional[datetime] = None
    has_attachments: Optional[bool] = None
    original_currency: Optional[str] = Field(None, description="Filter by original currency")


class CapExProposalListResponse(BaseModel):
    """
    Response for list of CapEx proposals.
    
    All monetary values are in account's base currency.
    """
    
    proposals: List[CapExProposalListItem]
    total: int
    page: int = 1
    page_size: int = 20
    total_pages: int = 1
    
    # Currency Information
    base_currency: str = Field(..., description="Account's base currency")
    currency_note: str = Field(..., description="Note about currency")
    
    # Aggregated metrics (ALL IN BASE CURRENCY)
    total_budget_requested: Decimal = Field(
        ...,
        description="Sum of all budget requests in BASE CURRENCY"
    )
    
    # Summary counts
    by_status: Dict[str, int] = Field(
        default_factory=dict,
        description="Count by status"
    )
    by_category: Dict[str, int] = Field(
        default_factory=dict,
        description="Count by category"
    )
    by_priority: Dict[str, int] = Field(
        default_factory=dict,
        description="Count by priority"
    )