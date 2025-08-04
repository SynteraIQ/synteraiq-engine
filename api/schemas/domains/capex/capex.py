from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field, validator

from api.entities.core.enums import ProjectType
from api.entities.assistants.capex import (
    AOPStatus,
    ApprovalStatus,
    ProjectStatus,
    ProposalStatus,
    RiskLevel,
    WBSStatus,
)


# ============================================================================
# BASE SCHEMAS  # ============================================================================
class CapExBase(BaseModel):
    """Base schema for CapEx entities"""

    account_id: UUID
    organization_id: UUID


# ============================================================================
# AOP PLANS SCHEMAS  # ============================================================================
class AOPPlanBase(BaseModel):
    """Base schema for AOP Plan"""

    plan_name: str = Field(..., min_length=1, max_length=255)
    plan_description: Optional[str] = None
    fiscal_year: int = Field(..., ge=2020, le=2030)
    planning_period: str = Field(..., min_length=1, max_length=50)
    total_budget: Decimal = Field(..., ge=0)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    budget_allocation: Optional[Dict[str, Any]] = None
    strategic_objectives: Optional[List[str]] = None
    key_priorities: Optional[List[str]] = None
    planning_start_date: Optional[date] = None
    planning_end_date: Optional[date] = None

    @validator("planning_end_date")
    def validate_planning_dates(cls, v, values):
        if v and "planning_start_date" in values and values["planning_start_date"]:
            if v < values["planning_start_date"]:
                raise ValueError("Planning end date must be after start date")
        return v


class AOPPlanCreate(AOPPlanBase, CapExBase):
    """Schema for creating AOP Plan"""

    pass


class AOPPlanUpdate(BaseModel):
    """Schema for updating AOP Plan"""

    plan_name: Optional[str] = Field(None, min_length=1, max_length=255)
    plan_description: Optional[str] = None
    fiscal_year: Optional[int] = Field(None, ge=2020, le=2030)
    planning_period: Optional[str] = Field(None, min_length=1, max_length=50)
    total_budget: Optional[Decimal] = Field(None, ge=0)
    currency: Optional[str] = Field(None, min_length=3, max_length=3)
    budget_allocation: Optional[Dict[str, Any]] = None
    strategic_objectives: Optional[List[str]] = None
    key_priorities: Optional[List[str]] = None
    planning_start_date: Optional[date] = None
    planning_end_date: Optional[date] = None
    status: Optional[AOPStatus] = None
    approval_date: Optional[date] = None


class AOPPlanResponse(AOPPlanBase):
    """Schema for AOP Plan response"""

    id: UUID
    status: AOPStatus
    approval_date: Optional[date] = None
    created_at: datetime
    updated_at: datetime
    created_by: Optional[UUID] = None

    class Config:
        from_attributes = True


class AOPItemBase(BaseModel):
    """Base schema for AOP Item"""

    project_no: Optional[str] = None
    department: Optional[str] = None
    item_name: str
    item_description: Optional[str] = None
    project_type: Optional[str] = None
    nature_of_project: Optional[str] = None
    priority_level: int = 1
    io_wbs_issued: Optional[bool] = None
    wbs_number: Optional[str] = None
    project_cost: Optional[Decimal] = None
    category: ProjectType
    budgeted_amount: Decimal
    planned_start_date: Optional[date] = None
    planned_end_date: Optional[date] = None
    status: str = "planned"
    metadata: Optional[Dict[str, Any]] = None

    @validator("planned_end_date")
    def validate_planned_dates(cls, v, values):
        if v and "planned_start_date" in values and values["planned_start_date"]:
            if v < values["planned_start_date"]:
                raise ValueError("Planned end date must be after start date")
        return v


class AOPItemCreate(AOPItemBase, CapExBase):
    """Schema for creating AOP Item"""

    aop_plan_id: UUID


class AOPItemUpdate(BaseModel):
    """Schema for updating AOP Item"""

    project_no: Optional[str] = None
    department: Optional[str] = None
    item_name: Optional[str] = None
    item_description: Optional[str] = None
    project_type: Optional[str] = None
    nature_of_project: Optional[str] = None
    priority_level: Optional[int] = None
    io_wbs_issued: Optional[bool] = None
    wbs_number: Optional[str] = None
    project_cost: Optional[Decimal] = None
    category: Optional[ProjectType] = None
    budgeted_amount: Optional[Decimal] = None
    planned_start_date: Optional[date] = None
    planned_end_date: Optional[date] = None
    status: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


class AOPItemResponse(AOPItemBase):
    """Schema for AOP Item response"""

    id: UUID
    aop_plan_id: UUID
    created_at: datetime
    updated_at: datetime
    created_by: Optional[UUID] = None

    class Config:
        from_attributes = True


# ============================================================================
# PROPOSALS SCHEMAS  # ============================================================================
class CapExProposalBase(BaseModel):
    """Base schema for CapEx Proposal"""

    proposal_title: str = Field(..., min_length=1, max_length=255)
    proposal_description: Optional[str] = None
    proposal_category: ProjectType
    business_case: Optional[str] = None
    problem_statement: Optional[str] = None
    proposed_solution: Optional[str] = None
    expected_benefits: Optional[str] = None
    estimated_cost: Decimal = Field(..., ge=0)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    expected_roi: Optional[Decimal] = Field(None, ge=0, le=1000)
    payback_period_months: Optional[int] = Field(None, ge=0)
    proposed_start_date: Optional[date] = None
    proposed_end_date: Optional[date] = None
    timeline_months: Optional[int] = Field(None, ge=0)
    risk_level: Optional[RiskLevel] = None
    risk_assessment: Optional[str] = None
    mitigation_strategy: Optional[str] = None
    attachments: Optional[Dict[str, Any]] = None
    metadata: Optional[Dict[str, Any]] = None

    @validator("proposed_end_date")
    def validate_proposed_dates(cls, v, values):
        if v and "proposed_start_date" in values and values["proposed_start_date"]:
            if v < values["proposed_start_date"]:
                raise ValueError("Proposed end date must be after start date")
        return v


class CapExProposalCreate(CapExProposalBase, CapExBase):
    """Schema for creating CapEx Proposal"""

    pass


class CapExProposalUpdate(BaseModel):
    """Schema for updating CapEx Proposal"""

    proposal_title: Optional[str] = Field(None, min_length=1, max_length=255)
    proposal_description: Optional[str] = None
    proposal_category: Optional[ProjectType] = None
    business_case: Optional[str] = None
    problem_statement: Optional[str] = None
    proposed_solution: Optional[str] = None
    expected_benefits: Optional[str] = None
    estimated_cost: Optional[Decimal] = Field(None, ge=0)
    currency: Optional[str] = Field(None, min_length=3, max_length=3)
    expected_roi: Optional[Decimal] = Field(None, ge=0, le=1000)
    payback_period_months: Optional[int] = Field(None, ge=0)
    proposed_start_date: Optional[date] = None
    proposed_end_date: Optional[date] = None
    timeline_months: Optional[int] = Field(None, ge=0)
    risk_level: Optional[RiskLevel] = None
    risk_assessment: Optional[str] = None
    mitigation_strategy: Optional[str] = None
    status: Optional[ProposalStatus] = None
    attachments: Optional[Dict[str, Any]] = None
    metadata: Optional[Dict[str, Any]] = None


class CapExProposalResponse(CapExProposalBase):
    """Schema for CapEx Proposal response"""

    id: UUID
    status: ProposalStatus
    created_at: datetime
    updated_at: datetime
    created_by: Optional[UUID] = None

    class Config:
        from_attributes = True


# ============================================================================
# APPROVALS SCHEMAS  # ============================================================================
class CapExApprovalBase(BaseModel):
    """Base schema for CapEx Approval"""

    approval_title: str = Field(..., min_length=1, max_length=255)
    approval_description: Optional[str] = None
    proposal_id: Optional[UUID] = None
    project_id: Optional[UUID] = None
    approval_type: str = Field(..., min_length=1, max_length=100)
    approval_level: int = Field(default=1, ge=1)
    required_approvers: List[Dict[str, Any]] = Field(..., min_items=1)
    amount: Decimal = Field(..., ge=0)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    expires_at: Optional[datetime] = None
    approval_decisions: Optional[List[Dict[str, Any]]] = None

    @validator("proposal_id", "project_id")
    def validate_related_entity(cls, v, values):
        if "proposal_id" in values and "project_id" in values:
            if values["proposal_id"] is None and values["project_id"] is None:
                raise ValueError("Either proposal_id or project_id must be provided")
        return v


class CapExApprovalCreate(CapExApprovalBase, CapExBase):
    """Schema for creating CapEx Approval"""

    pass


class CapExApprovalUpdate(BaseModel):
    """Schema for updating CapEx Approval"""

    approval_title: Optional[str] = Field(None, min_length=1, max_length=255)
    approval_description: Optional[str] = None
    approval_type: Optional[str] = Field(None, min_length=1, max_length=100)
    approval_level: Optional[int] = Field(None, ge=1)
    required_approvers: Optional[List[Dict[str, Any]]] = None
    amount: Optional[Decimal] = Field(None, ge=0)
    currency: Optional[str] = Field(None, min_length=3, max_length=3)
    status: Optional[ApprovalStatus] = None
    submitted_at: Optional[datetime] = None
    approved_at: Optional[datetime] = None
    rejected_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    approval_decisions: Optional[List[Dict[str, Any]]] = None


class CapExApprovalResponse(CapExApprovalBase):
    """Schema for CapEx Approval response"""

    id: UUID
    status: ApprovalStatus
    submitted_at: Optional[datetime] = None
    approved_at: Optional[datetime] = None
    rejected_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    created_by: Optional[UUID] = None

    class Config:
        from_attributes = True


# ============================================================================
# APPROVED PROJECTS SCHEMAS  # ============================================================================
class ApprovedProjectBase(BaseModel):
    """Base schema for Approved Project"""

    project_name: str = Field(..., min_length=1, max_length=255)
    project_description: Optional[str] = None
    project_category: ProjectType
    approval_id: Optional[UUID] = None
    approved_amount: Decimal = Field(..., ge=0)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    approval_date: date
    project_manager: Optional[UUID] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    timeline_months: Optional[int] = Field(None, ge=0)
    budget_allocated: Decimal = Field(..., ge=0)
    budget_spent: Decimal = Field(default=0, ge=0)
    budget_remaining: Decimal = Field(..., ge=0)
    execution_status: str = Field(default="ready", min_length=1, max_length=50)
    metadata: Optional[Dict[str, Any]] = None

    @validator("end_date")
    def validate_project_dates(cls, v, values):
        if v and "start_date" in values and values["start_date"]:
            if v < values["start_date"]:
                raise ValueError("End date must be after start date")
        return v

    @validator("budget_remaining")
    def validate_budget(cls, v, values):
        if "budget_allocated" in values and "budget_spent" in values:
            expected_remaining = values["budget_allocated"] - values["budget_spent"]
            if v != expected_remaining:
                raise ValueError("Budget remaining must equal allocated minus spent")
        return v


class ApprovedProjectCreate(ApprovedProjectBase, CapExBase):
    """Schema for creating Approved Project"""

    pass


class ApprovedProjectUpdate(BaseModel):
    """Schema for updating Approved Project"""

    project_name: Optional[str] = Field(None, min_length=1, max_length=255)
    project_description: Optional[str] = None
    project_category: Optional[ProjectType] = None
    project_manager: Optional[UUID] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    timeline_months: Optional[int] = Field(None, ge=0)
    budget_spent: Optional[Decimal] = Field(None, ge=0)
    budget_remaining: Optional[Decimal] = Field(None, ge=0)
    execution_status: Optional[str] = Field(None, min_length=1, max_length=50)
    metadata: Optional[Dict[str, Any]] = None


class ApprovedProjectResponse(ApprovedProjectBase):
    """Schema for Approved Project response"""

    id: UUID
    created_at: datetime
    updated_at: datetime
    created_by: Optional[UUID] = None

    class Config:
        from_attributes = True


# ============================================================================
# WBS TRACKER SCHEMAS  # ============================================================================
class WBSItemBase(BaseModel):
    """Base schema for WBS Item"""

    wbs_code: str = Field(..., min_length=1, max_length=50)
    item_name: str = Field(..., min_length=1, max_length=255)
    item_description: Optional[str] = None
    parent_wbs_id: Optional[UUID] = None
    level: int = Field(default=1, ge=1)
    budgeted_amount: Decimal = Field(..., ge=0)
    actual_amount: Decimal = Field(default=0, ge=0)
    committed_amount: Decimal = Field(default=0, ge=0)
    planned_start_date: Optional[date] = None
    planned_end_date: Optional[date] = None
    actual_start_date: Optional[date] = None
    actual_end_date: Optional[date] = None
    progress_percentage: Decimal = Field(default=0, ge=0, le=100)
    status: WBSStatus = Field(default=WBSStatus.PLANNED)
    assigned_to: Optional[UUID] = None
    resource_hours: Optional[Decimal] = Field(None, ge=0)
    metadata: Optional[Dict[str, Any]] = None

    @validator("planned_end_date")
    def validate_planned_dates(cls, v, values):
        if v and "planned_start_date" in values and values["planned_start_date"]:
            if v < values["planned_start_date"]:
                raise ValueError("Planned end date must be after start date")
        return v

    @validator("actual_end_date")
    def validate_actual_dates(cls, v, values):
        if v and "actual_start_date" in values and values["actual_start_date"]:
            if v < values["actual_start_date"]:
                raise ValueError("Actual end date must be after start date")
        return v


class WBSItemCreate(WBSItemBase, CapExBase):
    """Schema for creating WBS Item"""

    approved_project_id: UUID


class WBSItemUpdate(BaseModel):
    """Schema for updating WBS Item"""

    wbs_code: Optional[str] = Field(None, min_length=1, max_length=50)
    item_name: Optional[str] = Field(None, min_length=1, max_length=255)
    item_description: Optional[str] = None
    parent_wbs_id: Optional[UUID] = None
    level: Optional[int] = Field(None, ge=1)
    budgeted_amount: Optional[Decimal] = Field(None, ge=0)
    actual_amount: Optional[Decimal] = Field(None, ge=0)
    committed_amount: Optional[Decimal] = Field(None, ge=0)
    planned_start_date: Optional[date] = None
    planned_end_date: Optional[date] = None
    actual_start_date: Optional[date] = None
    actual_end_date: Optional[date] = None
    progress_percentage: Optional[Decimal] = Field(None, ge=0, le=100)
    status: Optional[WBSStatus] = None
    assigned_to: Optional[UUID] = None
    resource_hours: Optional[Decimal] = Field(None, ge=0)
    metadata: Optional[Dict[str, Any]] = None


class WBSItemResponse(WBSItemBase):
    """Schema for WBS Item response"""

    id: UUID
    approved_project_id: UUID
    created_at: datetime
    updated_at: datetime
    created_by: Optional[UUID] = None

    class Config:
        from_attributes = True


# ============================================================================
# INVESTMENT ORDERS SCHEMAS  # ============================================================================
class InvestmentOrderBase(BaseModel):
    """Base schema for Investment Order"""

    io_number: str = Field(..., min_length=1, max_length=50)
    io_title: str = Field(..., min_length=1, max_length=255)
    io_description: Optional[str] = None
    approved_project_id: Optional[UUID] = None
    wbs_item_id: Optional[UUID] = None
    order_amount: Decimal = Field(..., ge=0)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    committed_amount: Decimal = Field(default=0, ge=0)
    spent_amount: Decimal = Field(default=0, ge=0)
    vendor_name: Optional[str] = Field(None, max_length=255)
    vendor_id: Optional[str] = Field(None, max_length=100)
    purchase_order_number: Optional[str] = Field(None, max_length=100)
    order_date: date
    expected_delivery_date: Optional[date] = None
    actual_delivery_date: Optional[date] = None
    status: str = Field(default="draft", min_length=1, max_length=50)
    metadata: Optional[Dict[str, Any]] = None

    @validator("expected_delivery_date", "actual_delivery_date")
    def validate_delivery_dates(cls, v, values):
        if v and "order_date" in values and values["order_date"]:
            if v < values["order_date"]:
                raise ValueError("Delivery date must be after order date")
        return v


class InvestmentOrderCreate(InvestmentOrderBase, CapExBase):
    """Schema for creating Investment Order"""

    pass


class InvestmentOrderUpdate(BaseModel):
    """Schema for updating Investment Order"""

    io_title: Optional[str] = Field(None, min_length=1, max_length=255)
    io_description: Optional[str] = None
    order_amount: Optional[Decimal] = Field(None, ge=0)
    currency: Optional[str] = Field(None, min_length=3, max_length=3)
    committed_amount: Optional[Decimal] = Field(None, ge=0)
    spent_amount: Optional[Decimal] = Field(None, ge=0)
    vendor_name: Optional[str] = Field(None, max_length=255)
    vendor_id: Optional[str] = Field(None, max_length=100)
    purchase_order_number: Optional[str] = Field(None, max_length=100)
    expected_delivery_date: Optional[date] = None
    actual_delivery_date: Optional[date] = None
    status: Optional[str] = Field(None, min_length=1, max_length=50)
    metadata: Optional[Dict[str, Any]] = None


class InvestmentOrderResponse(InvestmentOrderBase):
    """Schema for Investment Order response"""

    id: UUID
    created_at: datetime
    updated_at: datetime
    created_by: Optional[UUID] = None

    class Config:
        from_attributes = True


# ============================================================================
# EXISTING CAPEX SCHEMAS (for reference)  # ============================================================================
class CapExProjectBase(BaseModel):
    """Base schema for CapEx Project"""

    project_name: str = Field(..., min_length=1, max_length=255)
    project_description: Optional[str] = None
    project_category: ProjectType
    business_case: Optional[str] = None
    total_cost: Decimal = Field(..., ge=0)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    expected_roi: Optional[Decimal] = Field(None, ge=0, le=1000)
    payback_period_months: Optional[int] = Field(None, ge=0)
    annual_savings: Optional[Decimal] = Field(None, ge=0)
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    timeline_months: Optional[int] = Field(None, ge=0)
    risk_level: Optional[RiskLevel] = None
    risk_assessment: Optional[str] = None
    mitigation_strategy: Optional[str] = None
    attachments: Optional[Dict[str, Any]] = None
    metadata: Optional[Dict[str, Any]] = None


class CapExProjectCreate(CapExProjectBase, CapExBase):
    """Schema for creating CapEx Project"""

    pass


class CapExProjectUpdate(BaseModel):
    """Schema for updating CapEx Project"""

    project_name: Optional[str] = Field(None, min_length=1, max_length=255)
    project_description: Optional[str] = None
    project_category: Optional[ProjectType] = None
    business_case: Optional[str] = None
    total_cost: Optional[Decimal] = Field(None, ge=0)
    currency: Optional[str] = Field(None, min_length=3, max_length=3)
    expected_roi: Optional[Decimal] = Field(None, ge=0, le=1000)
    payback_period_months: Optional[int] = Field(None, ge=0)
    annual_savings: Optional[Decimal] = Field(None, ge=0)
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    timeline_months: Optional[int] = Field(None, ge=0)
    risk_level: Optional[RiskLevel] = None
    risk_assessment: Optional[str] = None
    mitigation_strategy: Optional[str] = None
    status: Optional[ProjectStatus] = None
    attachments: Optional[Dict[str, Any]] = None
    metadata: Optional[Dict[str, Any]] = None


class CapExProjectResponse(CapExProjectBase):
    """Schema for CapEx Project response"""

    id: UUID
    workflow_request_id: UUID
    status: ProjectStatus
    npv: Optional[Decimal] = None
    irr: Optional[Decimal] = None
    payback_period: Optional[Decimal] = None
    created_at: datetime
    updated_at: datetime
    created_by: Optional[UUID] = None

    class Config:
        from_attributes = True


class CapExBudgetAllocationBase(BaseModel):
    """Base schema for CapEx Budget Allocation"""

    budget_category: str = Field(..., min_length=1, max_length=100)
    allocated_amount: Decimal = Field(..., ge=0)
    description: Optional[str] = None


class CapExBudgetAllocationCreate(CapExBudgetAllocationBase, CapExBase):
    """Schema for creating CapEx Budget Allocation"""

    project_id: UUID


class CapExBudgetAllocationUpdate(BaseModel):
    """Schema for updating CapEx Budget Allocation"""

    budget_category: Optional[str] = Field(None, min_length=1, max_length=100)
    allocated_amount: Optional[Decimal] = Field(None, ge=0)
    description: Optional[str] = None


class CapExBudgetAllocationResponse(CapExBudgetAllocationBase):
    """Schema for CapEx Budget Allocation response"""

    id: UUID
    project_id: UUID
    created_at: datetime
    updated_at: datetime
    created_by: Optional[UUID] = None

    class Config:
        from_attributes = True


class CapExApprovalThresholdBase(BaseModel):
    """Base schema for CapEx Approval Threshold"""

    min_amount: Decimal = Field(..., ge=0)
    max_amount: Optional[Decimal] = Field(None, ge=0)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    required_approvals: List[Dict[str, Any]] = Field(..., min_items=1)
    auto_approve: bool = False
    requires_financial_analysis: bool = True
    requires_risk_assessment: bool = True
    requires_business_case: bool = True


class CapExApprovalThresholdCreate(CapExApprovalThresholdBase, CapExBase):
    """Schema for creating CapEx Approval Threshold"""

    pass


class CapExApprovalThresholdUpdate(BaseModel):
    """Schema for updating CapEx Approval Threshold"""

    min_amount: Optional[Decimal] = Field(None, ge=0)
    max_amount: Optional[Decimal] = Field(None, ge=0)
    currency: Optional[str] = Field(None, min_length=3, max_length=3)
    required_approvals: Optional[List[Dict[str, Any]]] = None
    auto_approve: Optional[bool] = None
    requires_financial_analysis: Optional[bool] = None
    requires_risk_assessment: Optional[bool] = None
    requires_business_case: Optional[bool] = None


class CapExApprovalThresholdResponse(CapExApprovalThresholdBase):
    """Schema for CapEx Approval Threshold response"""

    id: UUID
    created_at: datetime
    updated_at: datetime
    created_by: Optional[UUID] = None

    class Config:
        from_attributes = True


class CapExFinancialModelBase(BaseModel):
    """Base schema for CapEx Financial Model"""

    model_name: str = Field(..., min_length=1, max_length=255)
    discount_rate: Decimal = Field(..., ge=0, le=100)
    tax_rate: Optional[Decimal] = Field(None, ge=0, le=100)
    inflation_rate: Optional[Decimal] = Field(None, ge=0, le=100)
    cash_flow_years: int = Field(default=5, ge=1, le=20)
    salvage_value_percentage: Optional[Decimal] = Field(None, ge=0, le=100)
    risk_premium: Optional[Decimal] = Field(None, ge=0, le=100)


class CapExFinancialModelCreate(CapExFinancialModelBase, CapExBase):
    """Schema for creating CapEx Financial Model"""

    pass


class CapExFinancialModelUpdate(BaseModel):
    """Schema for updating CapEx Financial Model"""

    model_name: Optional[str] = Field(None, min_length=1, max_length=255)
    discount_rate: Optional[Decimal] = Field(None, ge=0, le=100)
    tax_rate: Optional[Decimal] = Field(None, ge=0, le=100)
    inflation_rate: Optional[Decimal] = Field(None, ge=0, le=100)
    cash_flow_years: Optional[int] = Field(None, ge=1, le=20)
    salvage_value_percentage: Optional[Decimal] = Field(None, ge=0, le=100)
    risk_premium: Optional[Decimal] = Field(None, ge=0, le=100)


class CapExFinancialModelResponse(CapExFinancialModelBase):
    """Schema for CapEx Financial Model response"""

    id: UUID
    created_at: datetime
    updated_at: datetime
    created_by: Optional[UUID] = None

    class Config:
        from_attributes = True
